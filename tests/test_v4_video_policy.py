"""Offline regression tests for v4 character lock and fail-closed video policy."""
import os
import sys
import unittest
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from generate_assets import VideoGenerator
from generate_script import ScriptGenerator


class VideoPolicyTests(unittest.TestCase):
    def test_video_budget_counts_failed_attempt_reservations(self):
        generator = VideoGenerator.__new__(VideoGenerator)
        generator.generated_seconds = 0
        generator.cost_per_second = 0.02
        generator.max_budget = 1.0
        generator.max_video_seconds = 40
        generator.max_daily_budget = 3.0
        generator.budget_ledger_path = Path(tempfile.mkdtemp()) / "ledger.json"
        generator.estimated_cost = 0.0
        generator._reserve_budget(5)
        self.assertEqual(generator.generated_seconds, 5)
        self.assertAlmostEqual(generator.estimated_cost, 0.10)

    def test_video_budget_blocks_overrun(self):
        generator = VideoGenerator.__new__(VideoGenerator)
        generator.generated_seconds = 35
        generator.cost_per_second = 0.02
        generator.max_budget = 1.0
        generator.max_video_seconds = 40
        generator.max_daily_budget = 3.0
        generator.budget_ledger_path = Path(tempfile.mkdtemp()) / "ledger.json"
        generator.estimated_cost = 0.70
        with self.assertRaises(RuntimeError):
            generator._reserve_budget(10)

    def test_daily_budget_blocks_spend_across_runs(self):
        generator = VideoGenerator.__new__(VideoGenerator)
        generator.generated_seconds = 0
        generator.cost_per_second = 0.20
        generator.max_budget = 2.0
        generator.max_video_seconds = 40
        generator.max_daily_budget = 1.0
        generator.budget_ledger_path = Path(tempfile.mkdtemp()) / "ledger.json"
        generator.estimated_cost = 0.0
        generator._reserve_budget(5)
        with self.assertRaises(RuntimeError):
            generator._reserve_budget(1)

    def test_script_rejects_missing_scenes_instead_of_fabricating_placeholders(self):
        generator = ScriptGenerator.__new__(ScriptGenerator)
        generator.character_bible = {"couple_id":"CN-COUPLE-001","identity_lock":"固定夫妻",
            "visual_style":"realistic","negative_prompt":"different people",
            "husband":{"id":"CN-HUSBAND-001","description":"中国老人丈夫","identity_lock":"丈夫固定"},
            "wife":{"id":"CN-WIFE-001","description":"中国老人妻子","identity_lock":"妻子固定"}}
        script = {"title": "标题", "cover_title": "封面", "cover_subtitle": "副标题",
            "scenes": [], "bgm_mood": "温暖", "tags": []}
        with self.assertRaises(ValueError):
            generator._validate_and_fix(script)

    def test_script_prompts_receive_same_character_identity(self):
        generator = ScriptGenerator.__new__(ScriptGenerator)
        generator.character_bible = {"couple_id":"CN-COUPLE-001","identity_lock":"固定夫妻",
            "visual_style":"realistic","negative_prompt":"different people",
            "husband":{"id":"CN-HUSBAND-001","description":"72岁中国男性","identity_lock":"丈夫固定"},
            "wife":{"id":"CN-WIFE-001","description":"68岁中国女性","identity_lock":"妻子固定"}}
        scenes = [{"narration": "旁白", "image_prompt": "elderly woman", "video_prompt": "gentle movement",
                   "subtitle": "字幕"} for _ in range(6)]
        script = {"title": "标题", "cover_title": "封面", "cover_subtitle": "副标题",
                  "scenes": scenes, "bgm_mood": "温暖", "tags": []}
        result = generator._validate_and_fix(script)
        for scene in result["scenes"]:
            self.assertIn("CN-HUSBAND-001", scene["image_prompt"])
            self.assertIn("CN-WIFE-001", scene["image_prompt"])
            self.assertIn("CN-COUPLE-001", scene["video_prompt"])
            self.assertIn("CN-HUSBAND-001", scene["video_prompt"])
            self.assertIn("CN-WIFE-001", scene["video_prompt"])


    def test_character_bible_has_two_distinct_fixed_chinese_leads(self):
        import yaml
        bible = yaml.safe_load((ROOT / "config" / "character_bible.yaml").read_text(encoding="utf-8"))["main_characters"]
        self.assertEqual(bible["husband"]["id"], "CN-HUSBAND-001")
        self.assertEqual(bible["wife"]["id"], "CN-WIFE-001")
        self.assertNotEqual(bible["husband"]["id"], bible["wife"]["id"])
        self.assertIn("同一张脸", bible["husband"]["identity_lock"])
        self.assertIn("同一张脸", bible["wife"]["identity_lock"])

if __name__ == "__main__":
    unittest.main()
