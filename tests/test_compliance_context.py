import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from compliance import ComplianceChecker


class ComplianceContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = ComplianceChecker()

    def test_platform_name_in_personal_story_is_allowed(self):
        self.assertEqual(self.checker.check_text("老父亲偷偷学做抖音，只为给孙女拍成长纪录片"), [])

    def test_ordinal_first_is_allowed(self):
        self.assertEqual(self.checker.check_text("这是他第一次给孙女拍视频"), [])
        self.assertEqual(self.checker.check_text("第一场戏唱得很认真"), [])

    def test_emotional_healing_metaphor_is_allowed(self):
        self.assertEqual(self.checker.check_text("照顾流浪猫的过程治愈了自己"), [])
        self.assertEqual(self.checker.check_text("这是一段很治愈的陪伴"), [])

    def test_medical_claim_is_still_blocked(self):
        issues = self.checker.check_text("这个偏方可以治愈糖尿病")
        self.assertTrue(any(i["matched_word"] == "治愈" for i in issues))

    def test_absolute_promotional_claim_is_still_blocked(self):
        issues = self.checker.check_text("这是全行业第一的产品")
        self.assertTrue(any(i["matched_word"] == "第一" for i in issues))

    def test_platform_diversion_is_still_blocked(self):
        issues = self.checker.check_text("抖音主页见，私信我领取资料")
        self.assertTrue(any(i["matched_word"] == "抖音" for i in issues))


if __name__ == "__main__":
    unittest.main()
