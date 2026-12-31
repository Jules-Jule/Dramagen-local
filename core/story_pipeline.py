# -*- coding: utf-8 -*-
"""
story_pipeline.py — Bộ điều phối sinh kịch bản Kando & Sukatto (Tạo mới & Mở rộng, Batch + Checkpoint từng Hồi).
"""
import datetime
import json
import os
import re
import shutil
from pathlib import Path

from core.casting import (
    KAKINIWA_EXPRESSIONS,
    VOICE_MODE_MONO,
    VOICE_MODE_MULTI,
    assign_drama_cast,
    norm,
)
from core.ingest_pipeline import _build_digest_for_unit, read_clean_input_text, resolve_input_paths
from core.kakiniwa_formatter import (
    build_cast_manifest,
    clean_japanese_spacing,
    count_spoken_chars,
    normalize_kakiniwa_act,
    validate_kakiniwa_act,
)
from core.length_controller import (
    ActBudgetTracker,
    compute_length_plan,
    estimate_minutes,
)
from core.library_manager import LibraryManager
from core.llm_client import LLMClient, render_prompt, strip_think_and_fences
from core.splitter import find_split_candidates, split_text_by_indices

MODE_CREATE = "create_new"
MODE_EXPAND = "expand_deepen"
_CTA_BAN_RE = re.compile(r"(チャンネル登録|高評価|グッドボタン|通知登録|次回のお話も)")


def _safe_filename(text: str, max_len: int = 36) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", text or "").strip(" ._")
    cleaned = re.sub(r"\s+", "_", cleaned)
    return (cleaned[:max_len].rstrip(" ._")) or "untitled"


def _save_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _clean_mono_output(text: str) -> str:
    text = strip_think_and_fences(text)
    text = text.replace("“", "「").replace("”", "」").replace("\u2014", "")
    text = clean_japanese_spacing(text)
    text = _CTA_BAN_RE.sub("", text)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith(("#", "@", "//", ">"))]
    return "\n\n".join(lines).strip()


def _load_recent_memory(memory_file: Path, limit: int = 8) -> str:
    if not memory_file.exists():
        return "None (first run)."
    lines = [ln.strip() for ln in memory_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    recent = [json.loads(ln) for ln in lines[-limit:]]
    return json.dumps(recent, ensure_ascii=False, indent=2)


def _append_memory(memory_file: Path, record: dict) -> None:
    with memory_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


class StoryPipeline:
    def __init__(self, root_dir: Path, cfg: dict, llm: LLMClient) -> None:
        self.root_dir = Path(root_dir)
        self.cfg = cfg
        self.llm = llm
        self.prompts_dir = self.root_dir / "prompts"
        self.runs_dir = self.root_dir / "runs"
        self.batches_dir = self.root_dir / "batches"
        self.memory_file = self.root_dir / "memory.jsonl"
        self.library = LibraryManager(self.root_dir / "library")

    def _deconstruct_source(self, run_dir: Path, label: str, source_text: str) -> dict:
        dec_path = run_dir / "00_deconstruct.json"
        if dec_path.exists():
            print("[Stage 0] Deconstruct loaded from checkpoint.")
            return json.loads(dec_path.read_text(encoding="utf-8"))

        print("[Stage 0] Deconstructing source story...")
        flat_len = len(source_text.replace("\n", ""))
        opening, digest, ending = _build_digest_for_unit(source_text, self.llm, self.prompts_dir)
        prompt = render_prompt(self.prompts_dir, "00_deconstruct_story.md", {
            "UNIT_LABEL": label,
            "CHAR_COUNT": flat_len,
            "OPENING_EXCERPT": opening,
            "STORY_DIGEST": digest,
            "ENDING_EXCERPT": ending,
        })
        dec = self.llm.call_json("ingest", prompt, temp_key="ingest", max_tokens=3200)
        _save_json(dec_path, dec)
        return dec

    def _generate_brief_and_cast(
        self,
        run_dir: Path,
        meta: dict,
        deconstruct: dict | None,
    ) -> tuple[dict, dict]:
        brief_path = run_dir / "01_brief_and_cast.json"
        if brief_path.exists():
            print("[Stage 1] Brief & Cast loaded from checkpoint.")
            data = json.loads(brief_path.read_text(encoding="utf-8"))
            return data["brief"], data["cast"]

        mode = meta["mode"]
        voice_mode = meta["voice_mode"]
        plan_len = meta["length_plan"]

        core_genre = (deconstruct or {}).get("core_genre") or meta.get("core_genre_hint") or "sukatto"
        recent_mem_text = _load_recent_memory(self.memory_file)
        avoid_keys: set[str] = set()
        if self.memory_file.exists():
            for ln in self.memory_file.read_text(encoding="utf-8").splitlines()[-6:]:
                try:
                    avoid_keys.update(json.loads(ln).get("used_library_keys", []))
                except Exception:
                    pass

        sampled_lib = self.library.sample_for_generation(
            core_genre=core_genre,
            avoid_keys=avoid_keys,
            per_bucket=2,
            mark_used=True,
        )

        print(f"[Stage 1] Generating Brief ({mode} | {voice_mode} | target={plan_len['target_chars']} chars, {plan_len['total_acts']} acts)...")

        if mode == MODE_EXPAND:
            assert deconstruct is not None
            prompt = render_prompt(self.prompts_dir, "01_brief_expand.md", {
                "DECONSTRUCT_JSON": json.dumps(deconstruct, ensure_ascii=False, indent=2),
                "SAMPLED_LIBRARY_JSON": json.dumps(sampled_lib, ensure_ascii=False, indent=2),
                "TARGET_CHARS": plan_len["target_chars"],
                "MIN_CHARS": plan_len["min_chars"],
                "MAX_CHARS": plan_len["max_chars"],
                "TOTAL_ACTS": plan_len["total_acts"],
                "VOICE_MODE": voice_mode,
            })
        else:
            src_mode = "FROM_FILE_DECONSTRUCT" if deconstruct is not None else "DIRECT_IDEA"
            inp_summary = (
                json.dumps(deconstruct, ensure_ascii=False, indent=2)
                if deconstruct is not None
                else meta["input_text"]
            )
            prompt = render_prompt(self.prompts_dir, "01_brief_create.md", {
                "SOURCE_MODE": src_mode,
                "BRANCH_INDEX": meta.get("branch_index", 1),
                "NUM_BRANCHES": meta.get("num_branches", 1),
                "INPUT_SUMMARY": inp_summary,
                "SAMPLED_LIBRARY_JSON": json.dumps(sampled_lib, ensure_ascii=False, indent=2),
                "TARGET_CHARS": plan_len["target_chars"],
                "MIN_CHARS": plan_len["min_chars"],
                "MAX_CHARS": plan_len["max_chars"],
                "TOTAL_ACTS": plan_len["total_acts"],
                "VOICE_MODE": voice_mode,
                "MEMORY_SUMMARY": recent_mem_text,
            })

        brief = self.llm.call_json("brief", prompt, temp_key="brief", max_tokens=3200)

        char_specs = brief.get("characters_spec") or []
        if mode == MODE_EXPAND and deconstruct and deconstruct.get("canonical_cast"):
            char_specs = deconstruct["canonical_cast"]
            brief["characters_spec"] = char_specs

        cast = assign_drama_cast(
            char_specs,
            voice_mode=voice_mode,
            narrator_gender_pref=meta.get("narrator_gender", "auto"),
            preferred_narrator_va=meta.get("preferred_narrator_va", ""),
            ymm4_json_path=meta.get("ymm4_json_path"),
            allow_quirk=meta.get("allow_quirk", False),
            allow_mascot=meta.get("allow_mascot", False),
        )

        _save_json(brief_path, {"brief": brief, "cast": cast, "sampled_library": sampled_lib})
        return brief, cast

    def _plan_acts(self, run_dir: Path, brief: dict, cast: dict, total_acts: int, target_per_act: int) -> dict:
        plan_path = run_dir / "02_plan_acts.json"
        if plan_path.exists():
            data = json.loads(plan_path.read_text(encoding="utf-8"))
            if len(data.get("acts", [])) == total_acts:
                print(f"[Stage 2] Acts plan ({total_acts} acts) loaded from checkpoint.")
                return data

        print(f"[Stage 2] Planning {total_acts} Acts (chunked if > 16)...")
        all_acts: list[dict] = []
        batch_size = 14 if total_acts > 16 else total_acts

        for start in range(1, total_acts + 1, batch_size):
            end = min(total_acts, start + batch_size - 1)
            count_batch = end - start + 1
            prev_tail = (
                json.dumps(all_acts[-3:], ensure_ascii=False, indent=2)
                if all_acts
                else "なし（これが最初の幕群です）"
            )
            prompt = render_prompt(self.prompts_dir, "02_plan_acts.md", {
                "ACT_START": start,
                "ACT_END": end,
                "ACT_COUNT_BATCH": count_batch,
                "TOTAL_ACTS": total_acts,
                "TARGET_CHARS_PER_ACT": target_per_act,
                "BRIEF_JSON": json.dumps(brief, ensure_ascii=False, indent=2),
                "CAST_ROSTER_JSON": json.dumps(cast, ensure_ascii=False, indent=2),
                "PREVIOUS_ACTS_TAIL": prev_tail,
            })
            res = self.llm.call_json("plan", prompt, temp_key="plan", max_tokens=4096)
            batch_acts = res.get("acts") or []
            if len(batch_acts) < count_batch:
                raise RuntimeError(f"Plan Acts trả về thiếu hồi ({len(batch_acts)} < {count_batch}).")
            for offset, act in enumerate(batch_acts[:count_batch]):
                idx = start + offset
                act["act_index"] = idx
                act["act_id"] = f"A{idx:02d}"
                all_acts.append(act)

        plan_data = {"total_acts": len(all_acts), "acts": all_acts}
        _save_json(plan_path, plan_data)
        return plan_data

    def _clean_act_text(self, raw: str, voice_mode: str) -> str:
        if voice_mode == VOICE_MODE_MULTI:
            return normalize_kakiniwa_act(_CTA_BAN_RE.sub("", raw))
        return _clean_mono_output(raw)

    def _write_act(
        self,
        act_spec: dict,
        total_acts: int,
        voice_mode: str,
        cast: dict,
        story_state: dict,
        prev_tail_300: str,
        act_target: int,
        act_min: int,
        act_max: int,
    ) -> str:
        tmpl = "03_write_act_multi.md" if voice_mode == VOICE_MODE_MULTI else "03_write_act_mono.md"
        idx = act_spec["act_index"]
        prompt = render_prompt(self.prompts_dir, tmpl, {
            "ACT_ID": act_spec["act_id"],
            "ACT_TITLE": act_spec.get("act_title", ""),
            "ACT_INDEX": idx,
            "TOTAL_ACTS": total_acts,
            "ACT_SPEC_JSON": json.dumps(act_spec, ensure_ascii=False, indent=2),
            "CAST_ROSTER_JSON": json.dumps(cast, ensure_ascii=False, indent=2),
            "STORY_STATE_JSON": json.dumps(story_state, ensure_ascii=False, indent=2),
            "PREV_TAIL_300": prev_tail_300 or "なし（これが第1幕です）",
            "ACT_TARGET_CHARS": act_target,
            "ACT_MIN_CHARS": act_min,
            "ACT_MAX_CHARS": act_max,
            "IS_FIRST_ACT": "YES" if idx == 1 else "NO",
            "IS_FINAL_ACT": "YES" if idx == total_acts else "NO",
        })
        raw = self.llm.call_text("write", prompt, temp_key="write", max_tokens=4096, presence_penalty=0.15)
        cleaned = self._clean_act_text(raw, voice_mode)
        if count_spoken_chars(cleaned, voice_mode) < 120:
            print(f"  [Warning] {act_spec['act_id']} output too short. Retrying with max_tokens=6144...")
            raw2 = self.llm.call_text(
                "write",
                prompt + "\n\n【緊急指示】思考は最小限にとどめ、直ちに台本本文のみを出力してください。",
                temp_key="write",
                max_tokens=6144,
                presence_penalty=0.15,
            )
            cleaned = self._clean_act_text(raw2, voice_mode)
        return cleaned

    def _qa_act(
        self,
        act_spec: dict,
        total_acts: int,
        voice_mode: str,
        cast: dict,
        story_state: dict,
        act_text: str,
        act_min: int,
        act_max: int,
    ) -> list[dict]:
        defects: list[dict] = []
        spoken_chars = count_spoken_chars(act_text, voice_mode)

        if spoken_chars == 0:
            defects.append({
                "dimension": "empty_output",
                "severity": "major",
                "observed": "Empty act output",
                "required_fix": "Write the complete Act text.",
            })
            return defects

        if spoken_chars < int(act_min * 0.85):
            defects.append({
                "dimension": "length",
                "severity": "major",
                "observed": f"本文が短すぎます（現在 {spoken_chars} 文字 / 目標 {act_min}〜{act_max} 文字）。",
                "required_fix": f"場面の描写・会話のやり取りを自然に補い、あと {act_min - spoken_chars + 80} 文字ほど増やしてください。",
            })
        elif spoken_chars > int(act_max * 1.18):
            defects.append({
                "dimension": "length",
                "severity": "major",
                "observed": f"本文が長すぎます（現在 {spoken_chars} 文字 / 目標 {act_min}〜{act_max} 文字）。",
                "required_fix": f"核となる展開を残したまま冗長な繰り返しを削り、{act_max} 文字以内に引き締めてください。",
            })

        if voice_mode == VOICE_MODE_MULTI:
            allowed = {"ナレーション"} | {c["char_name"] for c in cast.get("characters", [])}
            val = validate_kakiniwa_act(act_text, allowed_speakers=allowed, allowed_expressions=set(KAKINIWA_EXPRESSIONS.keys()))
            if not val["valid"]:
                for err in val["errors"]:
                    defects.append({
                        "dimension": "kakiniwa_format_or_cast",
                        "severity": "major",
                        "observed": err,
                        "required_fix": "固定キャスト名のみを使い、ナレーション:/キャラ名(表情): の形式で修正してください。",
                    })

        if _CTA_BAN_RE.search(act_text):
            defects.append({
                "dimension": "safety_violation",
                "severity": "major",
                "observed": "YouTube定型文（チャンネル登録/高評価等）が含まれています。",
                "required_fix": "CTA文を削除してください。",
            })

        qa_prompt = render_prompt(self.prompts_dir, "04_qa_act.md", {
            "ACT_ID": act_spec["act_id"],
            "ACT_INDEX": act_spec["act_index"],
            "VOICE_MODE": voice_mode,
            "ACT_SPEC_JSON": json.dumps(act_spec, ensure_ascii=False, indent=2),
            "STORY_STATE_JSON": json.dumps(story_state, ensure_ascii=False, indent=2),
            "ACT_TEXT": act_text,
        })
        qa_res = self.llm.call_json("qa", qa_prompt, temp_key="qa", max_tokens=2200)
        if not qa_res.get("qa_pass", True):
            defects.extend(qa_res.get("defects", []))

        return defects

    def _revise_act(
        self,
        act_spec: dict,
        voice_mode: str,
        act_text: str,
        defects: list[dict],
        act_target: int,
        act_min: int,
        act_max: int,
    ) -> str:
        cur_chars = count_spoken_chars(act_text, voice_mode)
        prompt = render_prompt(self.prompts_dir, "05_revise_act.md", {
            "ACT_ID": act_spec["act_id"],
            "VOICE_MODE": voice_mode,
            "ACT_SPEC_JSON": json.dumps(act_spec, ensure_ascii=False, indent=2),
            "CURRENT_SPOKEN_CHARS": cur_chars,
            "ACT_TARGET_CHARS": act_target,
            "ACT_MIN_CHARS": act_min,
            "ACT_MAX_CHARS": act_max,
            "ACT_TEXT": act_text,
            "DEFECTS_JSON": json.dumps(defects, ensure_ascii=False, indent=2),
        })
        raw = self.llm.call_text("revise", prompt, temp_key="revise", max_tokens=4096, presence_penalty=0.2)
        cleaned = self._clean_act_text(raw, voice_mode)
        if count_spoken_chars(cleaned, voice_mode) < 120:
            print(f"  [Warning] Revise returned short/empty output. Preserving previous draft of {act_spec['act_id']}.")
            return act_text
        return cleaned

    def _commit_state(
        self,
        act_spec: dict,
        total_acts: int,
        prev_state: dict,
        act_text: str,
        tracker: ActBudgetTracker,
    ) -> dict:
        prompt = render_prompt(self.prompts_dir, "06_commit_state.md", {
            "ACT_ID": act_spec["act_id"],
            "ACT_INDEX": act_spec["act_index"],
            "TOTAL_ACTS": total_acts,
            "PREV_STATE_JSON": json.dumps(prev_state, ensure_ascii=False, indent=2),
            "ACT_TEXT": act_text,
        })
        delta = self.llm.call_json("state", prompt, temp_key="state", max_tokens=1600)

        new_state = json.loads(json.dumps(prev_state, ensure_ascii=False))
        new_state["current_act"] = act_spec["act_index"]
        new_state["chars_written"] = tracker.chars_written
        new_state["remaining_budget"] = tracker.remaining_budget
        if delta.get("new_timeline_anchor"):
            new_state["timeline_anchor"] = delta["new_timeline_anchor"]

        char_map = {norm(c.get("char_name", "")): c for c in new_state.get("characters_state", [])}
        for upd in delta.get("characters_updates", []):
            cname = norm(upd.get("char_name", ""))
            if not cname:
                continue
            cur = char_map.setdefault(cname, {
                "char_name": upd["char_name"],
                "status": "",
                "knows_secrets": [],
                "still_unaware_of": [],
            })
            if upd.get("status"):
                cur["status"] = upd["status"]
            known = set(cur.get("knows_secrets", []))
            known.update(upd.get("newly_learned_secrets", []))
            cur["knows_secrets"] = sorted(known)
            if upd.get("still_unaware_of") is not None:
                cur["still_unaware_of"] = [s for s in upd["still_unaware_of"] if s not in known]

        new_state["characters_state"] = list(char_map.values())

        clues = new_state.get("clues_status", {})
        for k, v in (delta.get("clues_updates") or {}).items():
            clues[k] = v
        new_state["clues_status"] = clues

        if delta.get("one_line_act_summary"):
            new_state.setdefault("act_summaries", []).append(
                f"{act_spec['act_id']}: {delta['one_line_act_summary']}"
            )
            new_state["act_summaries"] = new_state["act_summaries"][-12:]

        flat_text = act_text.replace("\n", " ").strip()
        new_state["last_300_chars"] = flat_text[-300:]
        return new_state

    def run_single(self, run_dir: Path) -> dict:
        meta = json.loads((run_dir / "00_input.json").read_text(encoding="utf-8"))
        mode = meta["mode"]
        voice_mode = meta["voice_mode"]

        deconstruct = None
        if meta.get("has_source_text"):
            deconstruct = self._deconstruct_source(run_dir, meta.get("source_label", run_dir.name), meta["input_text"])
            if mode == MODE_CREATE:
                meta["input_text"] = "[ISOLATED_AFTER_DECONSTRUCT]"
                _save_json(run_dir / "00_input.json", meta)

        brief, cast = self._generate_brief_and_cast(run_dir, meta, deconstruct)
        lp_dict = meta["length_plan"]
        plan_obj = compute_length_plan(
            source_chars=lp_dict["source_chars"],
            source_mode=lp_dict["source_mode"],
            scale_preset=lp_dict["scale_preset"],
        )
        plan_obj.target_chars = lp_dict["target_chars"]
        plan_obj.min_chars = lp_dict["min_chars"]
        plan_obj.max_chars = lp_dict["max_chars"]
        plan_obj.total_acts = lp_dict["total_acts"]

        acts_plan = self._plan_acts(
            run_dir,
            brief,
            cast,
            total_acts=plan_obj.total_acts,
            target_per_act=lp_dict["target_chars_per_act"],
        )

        acts_dir = run_dir / "acts"
        acts_dir.mkdir(parents=True, exist_ok=True)
        tracker = ActBudgetTracker(plan_obj)
        max_repairs = self.cfg.get("max_repairs_per_act", 2)

        story_state = {
            "current_act": 0,
            "chars_written": 0,
            "remaining_budget": plan_obj.target_chars,
            "timeline_anchor": "物語開始時点",
            "characters_state": [
                {
                    "char_name": c["char_name"],
                    "status": "初期状態",
                    "knows_secrets": [],
                    "still_unaware_of": [],
                }
                for c in cast.get("characters", [])
            ],
            "clues_status": {},
            "act_summaries": [],
            "last_300_chars": "",
        }

        completed_acts: list[str] = []
        qa_summary: list[dict] = []
        total_repairs = 0

        for act_spec in acts_plan["acts"]:
            aid = act_spec["act_id"]
            act_file = acts_dir / f"{aid}.txt"
            qa_file = acts_dir / f"{aid}_qa.json"
            state_file = acts_dir / f"{aid}_state.json"

            if act_file.exists() and state_file.exists() and qa_file.exists():
                act_text = act_file.read_text(encoding="utf-8")
                story_state = json.loads(state_file.read_text(encoding="utf-8"))
                q_rec = json.loads(qa_file.read_text(encoding="utf-8"))
                spoken = count_spoken_chars(act_text, voice_mode)
                tracker.record_act(spoken)
                completed_acts.append(act_text)
                qa_summary.append(q_rec)
                total_repairs += q_rec.get("repairs", 0)
                print(f"[Resume] {aid} loaded from checkpoint ({spoken} spoken chars).")
                continue

            act_target, act_min, act_max = tracker.next_act_budget()
            print(f"[Stage 3 Write] {aid}/{plan_obj.total_acts} ({act_spec.get('act_title', '')}) | target={act_target} [{act_min}~{act_max}]...")

            act_text = self._write_act(
                act_spec=act_spec,
                total_acts=plan_obj.total_acts,
                voice_mode=voice_mode,
                cast=cast,
                story_state=story_state,
                prev_tail_300=story_state.get("last_300_chars", ""),
                act_target=act_target,
                act_min=act_min,
                act_max=act_max,
            )

            repairs = 0
            defects: list[dict] = []
            passed = False

            for attempt in range(max_repairs + 1):
                print(f"[Stage 4 QA] Auditing {aid} (pass {attempt + 1})...")
                defects = self._qa_act(
                    act_spec=act_spec,
                    total_acts=plan_obj.total_acts,
                    voice_mode=voice_mode,
                    cast=cast,
                    story_state=story_state,
                    act_text=act_text,
                    act_min=act_min,
                    act_max=act_max,
                )
                if not defects:
                    passed = True
                    break
                if repairs >= max_repairs:
                    print(f"[Stage 5 STOP] {aid} hit {max_repairs}-repair cap. Flagged in summary.")
                    break
                print(f"[Stage 5 Revise] Fixing {aid} ({len(defects)} defects)...")
                act_text = self._revise_act(
                    act_spec=act_spec,
                    voice_mode=voice_mode,
                    act_text=act_text,
                    defects=defects,
                    act_target=act_target,
                    act_min=act_min,
                    act_max=act_max,
                )
                repairs += 1
                total_repairs += 1

            spoken = count_spoken_chars(act_text, voice_mode)
            tracker.record_act(spoken)
            act_file.write_text(act_text, encoding="utf-8")

            q_rec = {
                "act_id": aid,
                "qa_pass": passed,
                "repairs": repairs,
                "spoken_chars": spoken,
                "defects_remaining": [] if passed else defects,
            }
            _save_json(qa_file, q_rec)
            qa_summary.append(q_rec)

            print(f"[Stage 6 State] Committing story_state after {aid} ({spoken} spoken chars)...")
            story_state = self._commit_state(act_spec, plan_obj.total_acts, story_state, act_text, tracker)
            _save_json(state_file, story_state)
            _save_json(run_dir / "story_state.json", story_state)
            completed_acts.append(act_text)

        title = brief.get("title", "無題")
        bounds_ok, bounds_msg = tracker.check_total_bounds()
        all_qa_pass = all(q["qa_pass"] for q in qa_summary)

        if voice_mode == VOICE_MODE_MULTI:
            script_body = f"# {title}\n\n" + "\n\n".join(completed_acts).strip() + "\n"
            out_script = run_dir / "06_final_kakiniwa.md"
            out_script.write_text(script_body, encoding="utf-8")

            cast_manifest = build_cast_manifest(cast, title=title, episode=str(meta.get("branch_index", 1)))
            _save_json(run_dir / "06_cast.json", cast_manifest)
        else:
            script_body = "\n\n".join(completed_acts).strip() + "\n"
            out_script = run_dir / "06_final_mono.txt"
            out_script.write_text(script_body, encoding="utf-8")

        summary_report = {
            "run_id": run_dir.name,
            "mode": mode,
            "voice_mode": voice_mode,
            "title": title,
            "core_genre": brief.get("core_genre"),
            "sub_niche": brief.get("sub_niche"),
            "total_spoken_chars": tracker.chars_written,
            "estimated_minutes_fast_6cps": estimate_minutes(tracker.chars_written),
            "target_range": [plan_obj.min_chars, plan_obj.max_chars],
            "bounds_ok": bounds_ok,
            "bounds_message": bounds_msg,
            "all_qa_pass": all_qa_pass,
            "total_repairs": total_repairs,
            "cast": {
                "narrator": cast["narrator"]["va_name"],
                "characters": [f"{c['char_name']} -> {c['va_name']} ({c['ymm4_name']})" for c in cast.get("characters", [])],
                "overflow_to_narrator": cast.get("overflow_to_narrator", []),
            },
            "used_library_keys": brief.get("used_library_keys", []),
            "acts_qa": qa_summary,
        }
        _save_json(run_dir / "06_summary.json", summary_report)

        _append_memory(self.memory_file, {
            "run_id": run_dir.name,
            "mode": mode,
            "core_genre": brief.get("core_genre"),
            "sub_niche": brief.get("sub_niche"),
            "title": title,
            "used_library_keys": brief.get("used_library_keys", []),
            "spoken_chars": tracker.chars_written,
            "all_qa_pass": all_qa_pass,
        })

        print(f"\n[DONE] {title} | {bounds_msg} | QA_PASS={all_qa_pass} | Output: {out_script}")
        return summary_report

    def prepare_batch_tasks(
        self,
        raw_inputs: list[str] | None,
        direct_ideas: list[str] | None,
        mode: str,
        scale_preset: str,
        voice_mode: str,
        branches: int,
        idea_target_chars: int = 5500,
        extend_multiplier: float = 2.0,
        narrator_gender: str = "auto",
        preferred_narrator_va: str = "",
        ymm4_json_path: str | None = None,
    ) -> list[dict]:
        tasks: list[dict] = []

        if raw_inputs:
            paths = resolve_input_paths(raw_inputs)
            for p_idx, path in enumerate(paths, start=1):
                cleaned = read_clean_input_text(path)
                cands = find_split_candidates(cleaned, min_story_chars=1800)
                split_lines = [c["line_index"] for c in cands if c["confidence"] >= 0.85]
                units = split_text_by_indices(cleaned, split_lines)

                for u in units:
                    if u["char_count"] < 500:
                        continue
                    lp = compute_length_plan(
                        source_chars=u["char_count"],
                        source_mode="FROM_FILE",
                        scale_preset=scale_preset,
                        extend_multiplier=extend_multiplier,
                    )
                    n_branches = branches if mode == MODE_CREATE else 1
                    for b in range(1, n_branches + 1):
                        tasks.append({
                            "task_id": f"f{p_idx:02d}_u{u['part_index']:02d}_b{b:02d}",
                            "source_label": f"{path.stem}_part{u['part_index']:02d}",
                            "has_source_text": True,
                            "input_text": u["text"],
                            "mode": mode,
                            "voice_mode": voice_mode,
                            "branch_index": b,
                            "num_branches": n_branches,
                            "narrator_gender": narrator_gender,
                            "preferred_narrator_va": preferred_narrator_va,
                            "ymm4_json_path": ymm4_json_path,
                            "length_plan": lp.__dict__,
                            "status": "pending",
                            "run_dir": "",
                            "error": None,
                        })

        if direct_ideas:
            for i_idx, idea in enumerate(direct_ideas, start=1):
                idea_clean = idea.strip()
                if not idea_clean:
                    continue
                lp = compute_length_plan(
                    source_chars=len(idea_clean),
                    source_mode="DIRECT_IDEA",
                    scale_preset=scale_preset,
                    idea_target_chars=idea_target_chars,
                    extend_multiplier=extend_multiplier,
                )
                for b in range(1, branches + 1):
                    tasks.append({
                        "task_id": f"idea{i_idx:02d}_b{b:02d}",
                        "source_label": f"idea{i_idx:02d}",
                        "has_source_text": False,
                        "input_text": idea_clean,
                        "mode": MODE_CREATE,
                        "voice_mode": voice_mode,
                        "branch_index": b,
                        "num_branches": branches,
                        "narrator_gender": narrator_gender,
                        "preferred_narrator_va": preferred_narrator_va,
                        "ymm4_json_path": ymm4_json_path,
                        "length_plan": lp.__dict__,
                        "status": "pending",
                        "run_dir": "",
                        "error": None,
                    })

        return tasks

    def run_batch(
        self,
        batch_dir: Path,
        tasks: list[dict] | None = None,
        continue_on_error: bool = True,
    ) -> dict:
        manifest_path = batch_dir / "batch_manifest.json"
        outputs_dir = batch_dir / "outputs"
        outputs_dir.mkdir(parents=True, exist_ok=True)

        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            print(f"[Batch Resume] {batch_dir.name} ({len(manifest['tasks'])} tasks)")
        else:
            assert tasks is not None
            for t in tasks:
                sub = batch_dir / "runs" / f"{t['task_id']}_{_safe_filename(t['source_label'], 24)}"
                t["run_dir"] = str(sub)
            manifest = {
                "batch_id": batch_dir.name,
                "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "tasks": tasks,
            }
            _save_json(manifest_path, manifest)
            print(f"[Batch Start] {batch_dir.name} ({len(tasks)} tasks)")

        done_cnt, fail_cnt = 0, 0
        for idx, task in enumerate(manifest["tasks"], start=1):
            run_sub = Path(task["run_dir"])
            if task["status"] == "completed" and (run_sub / "06_summary.json").exists():
                print(f"[Batch Skip {idx}/{len(manifest['tasks'])}] {task['task_id']} already completed.")
                done_cnt += 1
                continue

            print(f"\n============================================================")
            print(f"[Batch Task {idx}/{len(manifest['tasks'])}] {task['task_id']} | {task['mode']} | {task['voice_mode']}")
            print(f"============================================================")

            run_sub.mkdir(parents=True, exist_ok=True)
            inp_path = run_sub / "00_input.json"
            if not inp_path.exists():
                _save_json(inp_path, task)

            task["status"] = "in_progress"
            task["error"] = None
            _save_json(manifest_path, manifest)

            try:
                rep = self.run_single(run_sub)
                base_name = f"{task['task_id']}_{_safe_filename(rep.get('title', task['source_label']), 28)}"
                if task["voice_mode"] == VOICE_MODE_MULTI:
                    shutil.copy2(run_sub / "06_final_kakiniwa.md", outputs_dir / f"{base_name}_kakiniwa.md")
                    shutil.copy2(run_sub / "06_cast.json", outputs_dir / f"{base_name}_cast.json")
                else:
                    shutil.copy2(run_sub / "06_final_mono.txt", outputs_dir / f"{base_name}_mono.txt")
                shutil.copy2(run_sub / "06_summary.json", outputs_dir / f"{base_name}_summary.json")

                task["status"] = "completed"
                task["summary"] = {
                    "title": rep["title"],
                    "spoken_chars": rep["total_spoken_chars"],
                    "bounds_ok": rep["bounds_ok"],
                    "all_qa_pass": rep["all_qa_pass"],
                }
                done_cnt += 1
                _save_json(manifest_path, manifest)
            except Exception as exc:
                task["status"] = "failed"
                task["error"] = str(exc)
                fail_cnt += 1
                _save_json(manifest_path, manifest)
                print(f"[Batch Error] {task['task_id']} failed: {exc}")
                if not continue_on_error:
                    raise

        final_report = {
            "batch_id": manifest["batch_id"],
            "completed": done_cnt,
            "failed": fail_cnt,
            "total": len(manifest["tasks"]),
            "outputs_dir": str(outputs_dir),
        }
        _save_json(batch_dir / "batch_summary.json", final_report)
        print(f"\n[Batch Finished] {done_cnt}/{len(manifest['tasks'])} completed | Failed={fail_cnt}")
        return final_report
