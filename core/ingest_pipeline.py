# -*- coding: utf-8 -*-
"""
ingest_pipeline.py — Quy trình Ingest (Train Kho tri thức) tách rời khỏi việc sinh kịch bản.

Tính năng:
  - Hỗ trợ đọc .txt sạch (từ SRT-to-TXT) và fallback sạch cho .srt (loại timestamp, số cue, watermark OCR).
  - Tích hợp Compilation Splitter (tự tách tổng tập thành các truyện đơn lẻ).
  - Hỗ trợ Map-Reduce cho truyện dài (> 6.500 chữ) để không bỏ sót nút thắt giữa truyện.
  - Idempotent & Resumable theo SHA-256 từng truyện đơn trong `ingested_cache/ingested_manifest.json`.
"""
import datetime
import hashlib
import json
import os
import re
from pathlib import Path

from core.llm_client import LLMClient, render_prompt
from core.library_manager import BUCKETS, LibraryManager
from core.splitter import (
    clean_raw_txt,
    find_split_candidates,
    split_text_by_indices,
)

_SRT_TIME_RE = re.compile(r"^\d{1,2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{1,2}:\d{2}:\d{2}[,.]\d{3}")
_OCR_NOISE_LINE_RE = re.compile(r"^(?:-?\d{1,2}-\d{1,2}|[A-Za-z0-9.\s]{1,24})$")


def read_clean_input_text(path: Path) -> str:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")

    is_srt = path.suffix.lower() == ".srt" or bool(
        re.search(r"^\d+\n\d{1,2}:\d{2}:\d{2}[,.]\d{3}\s*-->", raw, re.MULTILINE)
    )
    if not is_srt:
        return clean_raw_txt(raw)

    blocks = re.split(r"\n\s*\n+", raw.strip())
    out_lines: list[str] = []
    recent_lines: list[str] = []

    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        cue_parts: list[str] = []
        for ln in lines:
            if ln.isdigit():
                continue
            if _SRT_TIME_RE.match(ln):
                continue
            if _OCR_NOISE_LINE_RE.match(ln):
                continue
            cue_parts.append(ln)
        if not cue_parts:
            continue
        joined = "".join(cue_parts)
        if joined in recent_lines[-8:]:
            continue
        out_lines.append(joined)
        recent_lines.append(joined)

    return clean_raw_txt("\n".join(out_lines))


def resolve_input_paths(raw_inputs: list[str]) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for item in raw_inputs:
        p = Path(item)
        if not p.exists():
            raise FileNotFoundError(f"Không tìm thấy đường dẫn: {item}")
        if p.is_dir():
            for child in sorted(p.iterdir(), key=lambda x: x.name):
                if child.is_file() and child.suffix.lower() in {".txt", ".srt"}:
                    rc = child.resolve()
                    if rc not in seen:
                        seen.add(rc)
                        found.append(rc)
        else:
            rc = p.resolve()
            if rc not in seen:
                seen.add(rc)
                found.append(rc)
    if not found:
        raise ValueError("Không tìm thấy file .txt hoặc .srt nào.")
    return found


def split_into_chunks(text: str, max_chunk_chars: int = 5200) -> list[str]:
    """Chia truyện dài theo ranh giới dòng để chạy Map-Reduce mà không cắt giữa câu."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    chunks: list[str] = []
    buf: list[str] = []
    buf_len = 0

    for ln in lines:
        if buf and buf_len + len(ln) > max_chunk_chars:
            chunks.append("\n".join(buf))
            buf = [ln]
            buf_len = len(ln)
        else:
            buf.append(ln)
            buf_len += len(ln)
    if buf:
        chunks.append("\n".join(buf))
    return chunks


def _build_digest_for_unit(
    unit_text: str,
    llm: LLMClient,
    prompts_dir: Path,
    long_threshold: int = 6500,
) -> tuple[str, str, str]:
    """
    Trả về (opening_excerpt, story_digest, ending_excerpt).
    - Nếu <= long_threshold: giữ nguyên toàn văn làm digest.
    - Nếu > long_threshold: chạy Map tóm tắt từng chunk rồi ghép thành digest đầy đủ.
    """
    flat_len = len(unit_text.replace("\n", ""))
    opening = unit_text[:1100].strip()
    ending = unit_text[-1200:].strip()

    if flat_len <= long_threshold:
        return opening, unit_text, ending

    chunks = split_into_chunks(unit_text, max_chunk_chars=5200)
    print(f"  [Ingest Map-Reduce] Truyện dài {flat_len} chữ -> chia {len(chunks)} chunks...")
    chunk_summaries: list[str] = []
    for idx, ch in enumerate(chunks, start=1):
        prompt = render_prompt(prompts_dir, "00_ingest_chunk_summary.md", {
            "CHUNK_INDEX": idx,
            "TOTAL_CHUNKS": len(chunks),
            "CHUNK_TEXT": ch,
        })
        res = llm.call_json("ingest", prompt, temp_key="ingest", max_tokens=1600)
        summary_block = (
            f"[Chunk {idx}/{len(chunks)}]\n"
            f"- Summary: {res.get('summary', '')}\n"
            f"- Details: {', '.join(res.get('legal_or_lifestyle_details', []))}\n"
            f"- Emotional beats: {', '.join(res.get('emotional_beats', []))}"
        )
        chunk_summaries.append(summary_block)

    return opening, "\n\n".join(chunk_summaries), ending


class IngestPipeline:
    def __init__(
        self,
        root_dir: Path,
        llm: LLMClient | None,
        library_mgr: LibraryManager,
    ) -> None:
        self.root_dir = Path(root_dir)
        self.prompts_dir = self.root_dir / "prompts"
        self.cache_dir = self.root_dir / "ingested_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.cache_dir / "ingested_manifest.json"
        self.llm = llm
        self.library = library_mgr

    def _load_manifest(self) -> dict:
        if self.manifest_path.exists():
            return json.loads(self.manifest_path.read_text(encoding="utf-8"))
        return {"units": {}}

    def _save_manifest(self, manifest: dict) -> None:
        tmp = self.manifest_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.manifest_path)

    @staticmethod
    def _unit_hash(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

    def split_file_units(self, file_path: Path, verify_with_llm: bool = True) -> list[dict]:
        cleaned = read_clean_input_text(file_path)
        cands = find_split_candidates(cleaned, min_story_chars=1800)

        split_lines: list[int] = []
        if cands:
            if verify_with_llm and self.llm is not None:
                prompt = render_prompt(self.prompts_dir, "00_split_verify.md", {
                    "CANDIDATES_JSON": json.dumps(cands, ensure_ascii=False, indent=2),
                })
                res = self.llm.call_json("split", prompt, temp_key="qa", max_tokens=1000)
                split_lines = [int(x) for x in res.get("confirmed_split_lines", [])]
            else:
                split_lines = [c["line_index"] for c in cands if c["confidence"] >= 0.85]

        units = split_text_by_indices(cleaned, split_lines)

        stem_dir = self.cache_dir / re.sub(r'[<>:"/\\|?*]+', "_", file_path.stem)[:48]
        units_dir = stem_dir / "units"
        units_dir.mkdir(parents=True, exist_ok=True)
        for u in units:
            (units_dir / f"part_{u['part_index']:02d}.txt").write_text(u["text"], encoding="utf-8")
        return units

    def ingest_files(
        self,
        raw_inputs: list[str],
        dry_split: bool = False,
        force: bool = False,
    ) -> dict:
        paths = resolve_input_paths(raw_inputs)
        manifest = self._load_manifest()
        summary = {"files": len(paths), "units_total": 0, "ingested": 0, "skipped": 0, "bucket_stats": {}}

        for f_idx, path in enumerate(paths, start=1):
            print(f"\n[Ingest {f_idx}/{len(paths)}] {path.name}")
            units = self.split_file_units(path, verify_with_llm=not dry_split)
            summary["units_total"] += len(units)
            print(f"  -> Phát hiện {len(units)} câu chuyện đơn lẻ.")

            if dry_split:
                for u in units:
                    print(f"     - Part {u['part_index']:02d}: {u['char_count']} chars | {u['title_hint']}")
                continue

            if self.llm is None:
                raise RuntimeError("LLMClient chưa được khởi tạo để chạy ingest đầy đủ.")

            stem_dir = self.cache_dir / re.sub(r'[<>:"/\\|?*]+', "_", path.stem)[:48]
            for u in units:
                if u["char_count"] < 800:
                    print(f"  [Skip Short] Part {u['part_index']:02d} ({u['char_count']} chữ < 800): bỏ qua file quá ngắn/thông báo.")
                    summary["skipped"] += 1
                    continue
                u_hash = self._unit_hash(u["text"])
                if not force and u_hash in manifest["units"]:
                    print(f"  [Skip] Part {u['part_index']:02d} (hash={u_hash}) đã có trong kho.")
                    summary["skipped"] += 1
                    continue

                label = f"{path.stem} (Part {u['part_index']:02d}/{len(units)})"
                print(f"  [Learn] Đang bóc tách trừu tượng: {label} ({u['char_count']} chữ)...")
                opening, digest, ending = _build_digest_for_unit(u["text"], self.llm, self.prompts_dir)

                deconstruct_prompt = render_prompt(self.prompts_dir, "00_ingest_deconstruct.md", {
                    "UNIT_LABEL": label,
                    "CHAR_COUNT": u["char_count"],
                    "OPENING_EXCERPT": opening,
                    "STORY_DIGEST": digest,
                    "ENDING_EXCERPT": ending,
                })
                abstract = self.llm.call_json("ingest", deconstruct_prompt, temp_key="ingest", max_tokens=3200)

                (stem_dir / f"part_{u['part_index']:02d}_abstract.json").write_text(
                    json.dumps(abstract, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

                per_unit_stats: dict[str, dict] = {}
                for b in BUCKETS:
                    entries = abstract.get(b) or []
                    if not isinstance(entries, list):
                        continue
                    stat = self.library.add_entries(b, entries)
                    per_unit_stats[b] = stat
                    agg = summary["bucket_stats"].setdefault(b, {"added": 0, "merged": 0, "total": 0})
                    agg["added"] += stat["added"]
                    agg["merged"] += stat["merged"]
                    agg["total"] = stat["total"]

                manifest["units"][u_hash] = {
                    "source_file": path.name,
                    "part_index": u["part_index"],
                    "char_count": u["char_count"],
                    "core_genre": abstract.get("core_genre"),
                    "sub_niche": abstract.get("sub_niche"),
                    "ingested_at": datetime.datetime.now().isoformat(timespec="seconds"),
                    "stats": per_unit_stats,
                }
                self._save_manifest(manifest)
                summary["ingested"] += 1
                print(f"  [Saved] {label} -> {abstract.get('core_genre')}/{abstract.get('sub_niche')}")

        return summary
