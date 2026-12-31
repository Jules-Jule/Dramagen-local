# -*- coding: utf-8 -*-
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from core.casting import VOICE_MODE_MONO, VOICE_MODE_MULTI
from core.length_controller import PRESET_SAME_SCALE
from core.story_pipeline import MODE_CREATE, MODE_EXPAND, StoryPipeline


class FakeStoryLLM:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def call_json(self, role: str, prompt: str, temp_key: str | None = None, **kwargs) -> dict:
        self.calls.append(f"json:{role}")
        if role == "ingest":
            return {
                "core_genre": "sukatto",
                "sub_niche": "divorce_affair",
                "title_summary": "30年目の裏切りと娘の一言",
                "canonical_cast": [
                    {"char_name": "誠司", "role": "protagonist", "gender": "male", "age_cat": "old", "first_person": "俺", "personality_and_speech": "冷静"},
                    {"char_name": "美紀", "role": "antagonist", "gender": "female", "age_cat": "adult", "first_person": "私", "personality_and_speech": "見栄っ張り"},
                    {"char_name": "優花", "role": "ally", "gender": "female", "age_cat": "teen", "first_person": "私", "personality_and_speech": "正義感"},
                ],
                "dramatic_engine": {"inciting": "不倫", "suppression": "証拠収集", "trump_card": "録音", "reversal": "対決", "aftermath": "離婚"},
                "kando_anchor": "娘との絆",
                "foreshadowing_chain": ["古い鍵 -> 金庫の証拠"],
                "pacing_diagnosis": ["証拠集めの場面が短い"],
            }

        if role == "brief":
            return {
                "title": "結婚30年目の静かな制裁",
                "core_genre": "sukatto",
                "sub_niche": "divorce_affair",
                "kando_blend_ratio": 0.3,
                "narrator_first_person": "俺",
                "cold_open_concept": "「お願い…もうやめて…」",
                "dramatic_arc_summary": "起承転結",
                "kando_anchor": "娘からの信頼",
                "foreshadowing_master_list": ["古い鍵"],
                "used_library_keys": ["three_stage_villain_collapse"],
                "characters_spec": [
                    {"char_name": "誠司", "role": "protagonist", "gender": "male", "age_cat": "old", "default_style": "ノーマル", "first_person": "俺", "profile": "58歳"},
                    {"char_name": "美紀", "role": "antagonist", "gender": "female", "age_cat": "adult", "default_style": "ノーマル", "first_person": "私", "profile": "55歳"},
                    {"char_name": "優花", "role": "ally", "gender": "female", "age_cat": "teen", "default_style": "ノーマル", "first_person": "私", "profile": "26歳・娘"},
                ],
            }

        if role == "plan":
            import re
            m_start = re.search(r"Design Acts (\d+) through (\d+)", prompt)
            s, e = int(m_start.group(1)), int(m_start.group(2))
            acts = []
            for idx in range(s, e + 1):
                acts.append({
                    "act_id": f"A{idx:02d}",
                    "act_title": f"第{idx}幕",
                    "scene_bg": "自宅リビング・夜",
                    "bgm_mood": "静かな緊張",
                    "act_goal": "展開を進める",
                    "emotional_debt": "我慢",
                    "micro_payoff": "手がかり",
                    "foreshadowing_plant": ["古い鍵"] if idx == 1 else [],
                    "foreshadowing_payoff": ["古い鍵"] if idx == e else [],
                    "forbidden_reveals": ["離婚届の提出"] if idx == 1 else [],
                    "active_chars": ["誠司", "美紀", "優花"],
                    "ending_hook": "次へ続く",
                })
            return {"acts": acts}

        if role == "qa":
            return {"qa_pass": True, "defects": []}

        if role == "state":
            return {
                "new_timeline_anchor": "翌週の夜",
                "characters_updates": [
                    {"char_name": "誠司", "status": "証拠確保済み", "newly_learned_secrets": ["密会日"], "still_unaware_of": []}
                ],
                "clues_updates": {"古い鍵": "planted"},
                "one_line_act_summary": "誠司は静かに証拠を集めた。",
            }
        raise ValueError(f"Unexpected json role: {role}")

    def call_text(self, role: str, prompt: str, temp_key: str | None = None, **kwargs) -> str:
        self.calls.append(f"text:{role}")
        import re
        m = re.search(r"目標(?:読み上げ)?文字数[^0-9]*(\d+)", prompt)
        target = int(m.group(1)) if m else 750

        if "MONO" in prompt or "モノローグ" in prompt:
            unit = "俺は机の上の古い鍵を見つめながら、娘の言葉を思い出していた。三十年の歳月が一瞬で崩れ落ちたあの日から、俺は静かに準備を進めてきたのだ。"
            body = (unit * ((target // len(unit)) + 1))[:target]
            return f"「お願い…もうやめて…」\n\n{body}"

        unit_n = "俺は机の上の古い鍵を見つめながら、三十年間の記憶を静かに辿っていた。"
        unit_d = "許して、あれは出来心だったのよ。"
        lines = [
            "## A01 幕",
            "@背景 自宅リビング・夜",
            "@BGM 静かな緊張",
            "// 伏線: 古い鍵",
        ]
        cur = 0
        while cur < target:
            lines.append(f"ナレーション: {unit_n}")
            cur += len(unit_n)
            if cur < target:
                lines.append(f"美紀(悲しみ): {unit_d}")
                cur += len(unit_d)
        return "\n".join(lines)


class TestPhase3Pipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_root = Path(tempfile.mkdtemp(prefix="dramagen_p3_"))
        real_prompts = Path(__file__).resolve().parent.parent / "prompts"
        shutil.copytree(real_prompts, self.tmp_root / "prompts")
        self.cfg = {"max_repairs_per_act": 2, "models": {"brief": "x", "write": "y", "qa": "z"}}
        self.llm = FakeStoryLLM()
        self.pipe = StoryPipeline(self.tmp_root, self.cfg, self.llm)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_root, ignore_errors=True)

    def test_direct_idea_multi_kakiniwa_and_resume(self):
        idea = "【離婚】「お願い…もうやめて…」結婚30年目の裏切りに夫の制裁は…娘の一言は私をさらに打ちのめした"
        tasks = self.pipe.prepare_batch_tasks(
            raw_inputs=None,
            direct_ideas=[idea],
            mode=MODE_CREATE,
            scale_preset=PRESET_SAME_SCALE,
            voice_mode=VOICE_MODE_MULTI,
            branches=1,
            idea_target_chars=3600,
        )
        self.assertEqual(len(tasks), 1)
        batch_dir = self.tmp_root / "batches" / "batch_test_idea"
        rep = self.pipe.run_batch(batch_dir, tasks=tasks)
        self.assertEqual(rep["completed"], 1)
        self.assertEqual(rep["failed"], 0)

        out_files = list((batch_dir / "outputs").glob("*_kakiniwa.md"))
        self.assertEqual(len(out_files), 1)
        cast_files = list((batch_dir / "outputs").glob("*_cast.json"))
        self.assertEqual(len(cast_files), 1)

        summary_file = next((batch_dir / "outputs").glob("*_summary.json"))
        summary = json.loads(summary_file.read_text(encoding="utf-8"))
        self.assertTrue(summary["bounds_ok"], summary["bounds_message"])
        self.assertTrue(summary["all_qa_pass"])
        self.assertGreaterEqual(summary["total_spoken_chars"], 3000)

        calls_before = len(self.llm.calls)
        rep2 = self.pipe.run_batch(batch_dir)
        self.assertEqual(rep2["completed"], 1)
        self.assertEqual(len(self.llm.calls), calls_before)

    def test_expand_mode_mono_from_file(self):
        src = self.tmp_root / "seed.txt"
        src.write_text("「お前はクビだ」\n俺の名前は誠司。\n" + ("証拠を集めた。\n" * 260), encoding="utf-8")

        tasks = self.pipe.prepare_batch_tasks(
            raw_inputs=[str(src)],
            direct_ideas=None,
            mode=MODE_EXPAND,
            scale_preset=PRESET_SAME_SCALE,
            voice_mode=VOICE_MODE_MONO,
            branches=1,
        )
        batch_dir = self.tmp_root / "batches" / "batch_test_mono"
        rep = self.pipe.run_batch(batch_dir, tasks=tasks)
        self.assertEqual(rep["completed"], 1)

        mono_files = list((batch_dir / "outputs").glob("*_mono.txt"))
        self.assertEqual(len(mono_files), 1)
        txt = mono_files[0].read_text(encoding="utf-8")
        self.assertNotIn("ナレーション:", txt)
        self.assertNotIn("@背景", txt)


if __name__ == "__main__":
    unittest.main()
