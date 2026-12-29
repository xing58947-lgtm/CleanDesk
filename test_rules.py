import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
import organizer as core


class RulesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "测试"
        self.folder.mkdir()
        for field, value in [("STATE",Path(tmp.name)/"config"), ("RULES",core.DEFAULTS.copy())]:
            swap = patch.object(core,field,value)
            swap.start()
            self.addCleanup(swap.stop)

    def test_save_reload(self):
        core.save_rules([("实验数据","CSV，.tsv;dat")])
        core.RULES.clear()
        core.load_rules()
        self.assertEqual(core.RULES,{"实验数据":(".csv",".tsv",".dat")})

    def test_duplicate(self):
        for rows in [[("A","jpg"),("B",".JPG")],[("A","pdf"),("a","jpg")],[("A","png PNG")]]:
            with self.assertRaises(ValueError):
                core.save_rules(rows)

    def test_bad_folder(self):
        for name in ["", "..", "../abc", r"..\abc", "C:abc","CON.txt","PRN", "LPT1", "test.", "a*", "x ", "A|B"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                core.save_rules([(name,"txt")])

    def test_bad_ext(self):
        for ext in ["","..csv","*.csv","EXE","lnk","cmd","../pdf","zip/pdf"]:
            with self.assertRaises(ValueError):
                core.save_rules([("测试",ext)])

    def test_failed_save(self):
        core.save_rules([("实验数据","csv")])
        with patch.object(core.os,"replace",side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                core.save_rules([("图表","png")])
        core.load_rules()
        self.assertEqual(core.category("Test.csv"),"实验数据")

    def test_rename_and_undo(self):
        (self.folder/"实验.csv").write_bytes(b"data")
        plan=core.scan(self.folder)
        core.save_rules([("实验数据","csv")])
        self.assertEqual(core.organize(plan,{"实验.csv"})[0],0)
        plan=core.scan(self.folder)
        self.assertEqual(core.organize(plan,{"实验.csv"}),(1,[]))
        core.save_rules([])
        core.load_rules()
        plan=core.scan(self.folder)
        self.assertEqual(core.undo(plan,core.history(plan)),(1,[]))
        self.assertEqual((self.folder/"实验.csv").read_bytes(),b"data")

    def test_corrupt(self):
        core.STATE.mkdir()
        (core.STATE/"rules.json").write_text("{")
        with self.assertRaises(ValueError):
            core.load_rules()
