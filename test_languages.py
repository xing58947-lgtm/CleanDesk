import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import languages as lang
import organizer as core
import rule_templates as templates


class LanguageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        for obj, key, value in [(lang, "current", "zh"), (core, "STATE", self.base/"prefs"),
                                (core, "RULES", core.DEFAULTS.copy()), (core, "KEYWORDS", {})]:
            ctx = patch.object(obj, key, value)
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_choice_survives_restart(self):
        with patch.object(lang, "system_language", return_value="en"):
            self.assertEqual(lang.load(core.STATE), "en")
            lang.select(core.STATE, "zh")
            self.assertEqual(lang.load(core.STATE), "zh")
            (core.STATE/"language.txt").write_bytes(b"\xff")
            self.assertEqual(lang.load(core.STATE), "en")

    def test_failure_keeps_language(self):
        lang.select(core.STATE, "zh")
        with patch.object(lang.os, "replace", side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                lang.select(core.STATE, "en")
        self.assertEqual(lang.current, "zh")
        self.assertEqual(lang.load(core.STATE), "zh")

    def test_cross_language_undo(self):
        templates.apply("课程学习")
        src = self.base/"实验笔记.pdf"
        src.write_bytes(b"content")
        plan = core.scan(self.base)
        lang.select(core.STATE, "en")
        self.assertEqual(core.organize(plan,{src.name}), (1,[]))
        self.assertTrue((self.base/core.BOX/"实验数据"/src.name).exists())
        self.assertEqual(lang.action_name(core.activity(plan)[0][1]), "Organize")
        lang.select(core.STATE,"zh")
        self.assertEqual(core.undo(plan,core.history(plan)), (1,[]))
        self.assertEqual(src.read_bytes(),b"content")

    def test_english_validation(self):
        lang.current = "en"
        with self.assertRaisesRegex(ValueError, "protected"):
            core.validate([("Reports", ".exe")])
        self.assertEqual(lang.category("私人资料"),"私人资料")
