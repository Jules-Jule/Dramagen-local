# -*- coding: utf-8 -*-
import shutil
import tempfile
import unittest
from pathlib import Path

from core.casting import (
    MAX_CHARACTER_VAS,
    VOICE_MODE_MONO,
    VOICE_MODE_MULTI,
    assign_drama_cast,
    norm,
)
from core.kakiniwa_formatter import (
    build_cast_manifest,
    count_spoken_chars,
    kakiniwa_to_mono_text,
    normalize_kakiniwa_act,
    validate_kakiniwa_act,
)
from core.length_controller import (
    MIN_FLOOR_CHARS,
    PRESET_SAME_SCALE,
    PRESET_STANDARD_LONG,
    PRESET_SUPER_LONG,
    SUPER_LONG_CAP,
    ActBudgetTracker,
    compute_length_plan,
)
from core.library_manager import BUCKETS, LibraryManager
from core.splitter import find_split_candidates, split_compilation_heuristic


class TestLengthController(unittest.TestCase):
    def test_short_file_lifts_to_8min_floor(self):
        plan = compute_length_plan(source_chars=1800, source_mode="FROM_FILE", scale_preset=PRESET_SAME_SCALE)
        self.assertGreaterEqual(plan.target_chars, MIN_FLOOR_CHARS)
        self.assertGreaterEqual(plan.min_chars, MIN_FLOOR_CHARS)
        self.assertGreaterEqual(plan.estimated_minutes_fast, 8.0)
        self.assertTrue(len(plan.warnings) >= 1)

    def test_same_scale_preserves_bounds(self):
        plan = compute_length_plan(source_chars=6000, source_mode="FROM_FILE", scale_preset=PRESET_SAME_SCALE)
        self.assertEqual(plan.target_chars, 6000)
        self.assertEqual(plan.min_chars, 5100)
        self.assertEqual(plan.max_chars, 6900)
        self.assertGreaterEqual(plan.total_acts, 4)

    def test_super_long_caps_at_80k_and_warns_on_idea(self):
        plan = compute_length_plan(source_chars=120, source_mode="DIRECT_IDEA", scale_preset=PRESET_SUPER_LONG)
        self.assertLessEqual(plan.max_chars, SUPER_LONG_CAP)
        self.assertTrue(any("CẢNH BÁO" in w for w in plan.warnings))

        huge = compute_length_plan(source_chars=60000, source_mode="FROM_FILE", scale_preset=PRESET_SUPER_LONG)
        self.assertLessEqual(huge.target_chars, SUPER_LONG_CAP)
        self.assertLessEqual(huge.max_chars, SUPER_LONG_CAP)

    def test_act_budget_tracker_converges(self):
        plan = compute_length_plan(source_chars=5000, source_mode="FROM_FILE", scale_preset=PRESET_SAME_SCALE)
        tracker = ActBudgetTracker(plan)
        for _ in range(plan.total_acts):
            t, mn, mx = tracker.next_act_budget()
            self.assertLessEqual(mn, t)
            self.assertLessEqual(t, mx)
            tracker.record_act(t)
        ok, msg = tracker.check_total_bounds()
        self.assertTrue(ok, msg)


class TestCasting(unittest.TestCase):
    def test_mono_mode_only_narrator(self):
        chars = [{"char_name": "誠司", "role": "protagonist", "gender": "male", "age_cat": "adult"}]
        res = assign_drama_cast(chars, voice_mode=VOICE_MODE_MONO)
        self.assertEqual(res["voice_mode"], VOICE_MODE_MONO)
        self.assertEqual(res["characters"], [])
        self.assertIn("誠司", res["overflow_to_narrator"])

    def test_multi_mode_caps_at_5_and_excludes_narrator_and_quirk(self):
        specs = [
            {"char_name": "誠司", "role": "protagonist", "gender": "male", "age_cat": "adult"},
            {"char_name": "裕子", "role": "antagonist", "gender": "female", "age_cat": "adult"},
            {"char_name": "田所", "role": "antagonist", "gender": "male", "age_cat": "adult"},
            {"char_name": "父", "role": "ally", "gender": "male", "age_cat": "old"},
            {"char_name": "愛ちゃん", "role": "support", "gender": "female", "age_cat": "child"},
            {"char_name": "社員A", "role": "support", "gender": "male", "age_cat": "teen"},
            {"char_name": "社員B", "role": "support", "gender": "female", "age_cat": "teen"},
        ]
        res = assign_drama_cast(specs, voice_mode=VOICE_MODE_MULTI, preferred_narrator_va="波音リツ")
        self.assertEqual(res["narrator"]["va_name"], "波音リツ")
        self.assertEqual(len(res["characters"]), MAX_CHARACTER_VAS)
        self.assertEqual(len(res["overflow_to_narrator"]), 2)

        vas = {norm(c["va_name"]) for c in res["characters"]}
        self.assertNotIn(norm("波音リツ"), vas)
        self.assertNotIn(norm("ずんだもん"), vas)
        self.assertNotIn(norm("ちび式じい"), vas)

        child_entry = next(c for c in res["characters"] if c["char_name"] == "愛ちゃん")
        self.assertIn(child_entry["va_name"], ("雨晴はう", "春歌ナナ", "猫使ビィ"))

        # Kiểm tra ánh xạ YMM4 chuẩn cho 黒沢冴白
        self.assertTrue(all(c["ymm4_name"] for c in res["characters"]))


class TestKakiniwaFormatter(unittest.TestCase):
    def test_spoken_char_count_ignores_tags_and_directives(self):
        sample = """
# テスト
## S1 応接室
@背景 応接室・昼
@BGM 緊張
> 誠司、静かに封筒を置く。
// 伏線: 離婚届
ナレーション: 俺は[間:0.5]｜誠司《せいじ》だ。[SE:ドア]
裕子(怒り): 《《絶対に》》許さない！[改行]出て行って！
""".strip()
        # Spoken parts:
        # "俺は誠司だ。" (6) + "絶対に許さない！出て行って！" (14) = 20 chars
        cnt = count_spoken_chars(sample, voice_mode="multi")
        self.assertEqual(cnt, 20)

        val = validate_kakiniwa_act(sample, allowed_speakers={"ナレーション", "誠司", "裕子"})
        self.assertTrue(val["valid"], val["errors"])
        self.assertEqual(val["foreshadow_plants"], ["離婚届"])

    def test_rejects_unknown_speaker_and_markdown_bold(self):
        bad = "ナレーション: **重要**です。\n謎の男: 誰だ！"
        val = validate_kakiniwa_act(bad, allowed_speakers={"ナレーション", "誠司"})
        self.assertFalse(val["valid"])
        self.assertTrue(len(val["errors"]) >= 2)

    def test_normalize_and_mono_conversion(self):
        raw = "＠背景 玄関\nナレーション： 俺は戻った。[間:0.4]\n裕子（困り）： どうして？"
        normed = normalize_kakiniwa_act(raw)
        self.assertIn("@背景 玄関", normed)
        self.assertIn("ナレーション: 俺は戻った。[間:0.4]", normed)
        self.assertIn("裕子(困り): どうして？", normed)

        mono = kakiniwa_to_mono_text(normed)
        self.assertIn("俺は戻った。", mono)
        self.assertIn("「どうして？」", mono)
        self.assertNotIn("@背景", mono)

    def test_build_cast_manifest(self):
        cast = assign_drama_cast(
            [{"char_name": "誠司", "role": "protagonist", "gender": "male", "age_cat": "adult"}],
            voice_mode=VOICE_MODE_MULTI,
        )
        m = build_cast_manifest(cast, title="テスト", episode="1")
        self.assertEqual(m["format"], "dramagen_cast_v1")
        self.assertIn("怒り", m["expression_to_mood"])


class TestSplitter(unittest.TestCase):
    def test_splits_compilation_without_breaking_single_story(self):
        story1 = "「お前はクビだ」\n" + ("俺は耐え続けた。そして準備を進めた。" * 70) + "\n今日も頑張るぞ。\n"
        story2 = "純愛\n「もう帰らないで」\n俺の名前は高橋、43歳だ。\n" + ("相棒の青木とシステムを守り抜いた。" * 70) + "\n最後までご視聴ありがとうございました。\n"
        combined = story1 + "\n" + story2

        units = split_compilation_heuristic(combined, min_story_chars=1200)
        self.assertEqual(len(units), 2)
        self.assertNotIn("ご視聴ありがとうございました", units[1]["text"])

        single_units = split_compilation_heuristic(story1, min_story_chars=1200)
        self.assertEqual(len(single_units), 1)

    def test_splits_compilation_by_self_intro_without_section_marker(self):
        part1 = "「中卒と車椅子のお荷物」\n俺の名前は高橋、43歳だ。\n" + ("工場のシステムを守った。" * 110) + "\nそう確信している。\n"
        part2 = "「どうして俺の部下は問題児ばかりなのか」\n上司の嫌味が響く。\n俺の名前は加藤、40歳の会社員だ。\n" + ("必ず見返してやると誓った。" * 110) + "\nよし、今日も頑張るぞ。\n"
        units = split_compilation_heuristic(part1 + "\n" + part2, min_story_chars=1200)
        self.assertEqual(len(units), 2)
        self.assertTrue(units[1]["text"].startswith("「どうして俺の部下は問題児ばかりなのか」"))


class TestLibraryManager(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="dramagen_lib_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_init_dedup_and_lru_sampling(self):
        mgr = LibraryManager(self.tmp_dir)
        for b in BUCKETS:
            self.assertTrue((self.tmp_dir / f"{b}.json").exists())

        res1 = mgr.add_entries(
            "motifs_trump_cards",
            [
                {
                    "motif_key": "hidden_land_ownership",
                    "core_genre": "sukatto",
                    "sub_niche": "b2b",
                    "pattern": "Chủ xưởng nhỏ thực chất là chủ đất nhà máy/trụ sở của đối tác.",
                    "artistic_intent": "Đảo ngược hoàn toàn cán cân quyền lực.",
                },
                {
                    "motif_key": "hidden_land_ownership",
                    "core_genre": "sukatto",
                    "sub_niche": "b2b",
                    "pattern": "Chủ xưởng nhỏ thực chất là chủ đất nhà máy/trụ sở của đối tác.",
                    "artistic_intent": "Trùng key để test gộp.",
                },
            ],
        )
        self.assertEqual(res1["added"], 1)
        self.assertEqual(res1["merged"], 1)

        s1 = mgr.sample_for_generation("sukatto", per_bucket=1, mark_used=True)
        self.assertEqual(len(s1["motifs_trump_cards"]), 1)
        first_id = s1["motifs_trump_cards"][0]["id"]

        # Lần gọi thứ 2 phải xoay sang mẫu chưa dùng (usage_count == 0)
        s2 = mgr.sample_for_generation("sukatto", per_bucket=1, mark_used=True)
        second_id = s2["motifs_trump_cards"][0]["id"]
        self.assertNotEqual(first_id, second_id)


if __name__ == "__main__":
    unittest.main()