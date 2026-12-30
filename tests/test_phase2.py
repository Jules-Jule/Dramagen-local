# -*- coding: utf-8 -*-
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from core.ingest_pipeline import IngestPipeline, read_clean_input_text, split_into_chunks
from core.library_manager import BUCKETS, LibraryManager


class FakeLLM:
    def __init__(self, prompts_dir: Path) -> None:
        self.prompts_dir = prompts_dir
        self.calls: list[tuple[str, str]] = []

    def call_json(self, role: str, prompt: str, temp_key: str | None = None, **kwargs) -> dict:
        self.calls.append((role, prompt[:80]))
        if role == "split":
            import re
            idxs = [int(x) for x in re.findall(r'"line_index":\s*(\d+)', prompt)]
            return {"is_compilation": bool(idxs), "confirmed_split_lines": idxs, "reason": "ok"}

        if "CHUNK_TEXT" in prompt or "Summarizing Chunk" in prompt or "summarizing Chunk" in prompt:
            return {
                "chunk_index": 1,
                "summary": "Nhân vật bị ép oan và bí mật thu thập bằng chứng.",
                "legal_or_lifestyle_details": ["内容証明郵便"],
                "emotional_beats": ["nhẫn nhịn chờ thời cơ"],
            }

        return {
            "core_genre": "sukatto",
            "sub_niche": "office_power",
            "hooks_cold_open": [
                {
                    "motif_key": "public_dismissal_hook",
                    "core_genre": "sukatto",
                    "sub_niche": "office_power",
                    "pattern": "Mở đầu bằng lời sa thải công khai trước toàn phòng.",
                    "structural_template": "『今日限りで席はない』→ im lặng → gợi mở sổ ghi chép bí mật.",
                    "artistic_intent": "Tạo bất công tức thì.",
                }
            ],
            "motifs_suppression": [],
            "motifs_trump_cards": [
                {
                    "motif_key": "fake_coma_audit_trap",
                    "core_genre": "sukatto",
                    "sub_niche": "office_power",
                    "pattern": "Lãnh đạo cấp cao giả vờ mất năng lực để đồng phạm lộ giao dịch công ty ma.",
                    "artistic_intent": "Khiến phản diện tự sa bẫy trong phòng họp.",
                }
            ],
            "motifs_kando_anchors": [],
            "motifs_collapse": [],
            "jp_reality_context": [],
            "transitions_atmosphere": [],
        }


class TestPhase2Ingest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_root = Path(tempfile.mkdtemp(prefix="dramagen_p2_"))
        real_prompts = Path(__file__).resolve().parent.parent / "prompts"
        shutil.copytree(real_prompts, self.tmp_root / "prompts")
        self.lib = LibraryManager(self.tmp_root / "library")
        self.llm = FakeLLM(self.tmp_root / "prompts")
        self.pipe = IngestPipeline(self.tmp_root, self.llm, self.lib)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_root, ignore_errors=True)

    def test_srt_fallback_cleaner(self):
        srt_path = self.tmp_root / "sample.srt"
        srt_path.write_text(
            "1\n00:00:00,000 --> 00:00:04,000\n13-35\n今日限りでクビだ。\n\n"
            "2\n00:00:04,000 --> 00:00:08,000\n今日限りでクビだ。\n\n"
            "3\n00:00:08,000 --> 00:00:12,000\nHOTEL\n俺は静かに立ち上がった。\n",
            encoding="utf-8",
        )
        cleaned = read_clean_input_text(srt_path)
        self.assertEqual(cleaned, "今日限りでクビだ。\n俺は静かに立ち上がった。")

    def test_long_story_triggers_map_reduce_and_resume_skips(self):
        long_txt = self.tmp_root / "long_story.txt"
        body = "\n".join([f"第{i}段落。彼は静かに証拠を集め、取引先の矛盾を記録し続けた。" for i in range(420)])
        long_txt.write_text(body, encoding="utf-8")

        chunks = split_into_chunks(body, max_chunk_chars=5200)
        self.assertGreaterEqual(len(chunks), 2)

        res1 = self.pipe.ingest_files([str(long_txt)])
        self.assertEqual(res1["units_total"], 1)
        self.assertEqual(res1["ingested"], 1)
        self.assertEqual(res1["skipped"], 0)
        self.assertGreaterEqual(len(self.llm.calls), len(chunks) + 1)

        cards = self.lib.load_bucket("motifs_trump_cards")
        self.assertTrue(any(c["motif_key"] == "fake_coma_audit_trap" for c in cards))

        calls_before = len(self.llm.calls)
        res2 = self.pipe.ingest_files([str(long_txt)])
        self.assertEqual(res2["skipped"], 1)
        self.assertEqual(res2["ingested"], 0)
        self.assertEqual(len(self.llm.calls), calls_before)

    def test_dry_split_on_compilation(self):
        comp = self.tmp_root / "comp.txt"
        p1 = "「お前はクビだ」\n俺の名前は高橋、43歳だ。\n" + ("工場のシステムを守った。\n" * 170) + "そう確信している。\n"
        p2 = "「バカな部下だ」\n俺の名前は加藤、40歳だ。\n" + ("必ず見返してやると誓った。\n" * 170) + "よし、今日も頑張るぞ。\n"
        comp.write_text(p1 + "\n" + p2, encoding="utf-8")

        res = self.pipe.ingest_files([str(comp)], dry_split=True)
        self.assertEqual(res["units_total"], 2)
        self.assertEqual(len(self.llm.calls), 0)


if __name__ == "__main__":
    unittest.main()
