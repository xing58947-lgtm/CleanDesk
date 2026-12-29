import unittest
import organizer
from rule_templates import PRESETS, preview


class Templates(unittest.TestCase):
    def test_coverage(self):
        baseline = sorted(ext for group in organizer.DEFAULTS.values() for ext in group)
        for name in PRESETS:
            self.assertEqual(sorted(ext for group in preview(name).values() for ext in group), baseline)

    def test_preview_is_independent(self):
        before = organizer.RULES.copy()
        rules = preview("课程学习")
        self.assertIn(".csv", rules["实验数据"])
        rules.clear()
        self.assertEqual(organizer.RULES, before)
        self.assertEqual(preview("日常"), organizer.DEFAULTS)
