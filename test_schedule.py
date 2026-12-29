import os
from pathlib import Path
from unittest.mock import patch
import unittest
import tempfile
import organizer as core
from schedule_task import Task


class TestTimer(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)/"定时测试"
        self.folder.mkdir()
        self.old=self.folder/"旧文档.txt"
        self.old.touch()
        os.utime(self.old,(1700000000,1700000000))
        self.new=self.folder/"正在下载.csv"
        self.new.touch()
        state=patch.object(core,'STATE',self.folder.parent/'state')
        state.start()
        self.addCleanup(state.stop)
        self.plan=core.scan(self.folder)

    def test_reminder_read_only(self):
        self.assertEqual(Task(self.plan,5).check(),(1,[]))
        self.assertTrue(self.old.exists())
        self.assertFalse(core.STATE.exists())

    def test_auto_and_undo(self):
        task=Task(self.plan,15,True)
        self.assertEqual(task.check(),(1,[]))
        self.assertTrue(self.new.exists())
        self.assertFalse(self.old.exists())
        self.assertEqual(task.check(),(0,[]))
        self.assertEqual(core.undo(self.plan,core.history(self.plan)),(1,[]))
        self.assertTrue(self.old.exists())

    def test_replaced_folder(self):
        task=Task(self.plan,30,True)
        self.folder.rename(self.folder.parent/"原文件夹")
        self.folder.mkdir()
        with self.assertRaises(ValueError):
            task.check()

    def test_rule_change(self):
        task=Task(self.plan,1,True)
        with patch.dict(core.RULES,{"新分类":(".x",)}):
            with self.assertRaises(ValueError):
                task.check()

    def test_invalid_interval(self):
        with self.assertRaises(ValueError):
            Task(self.plan,0,True)

    def test_changed_keywords_stop_auto_move(self):
        task = Task(self.plan, 1, True)
        with patch.dict(core.KEYWORDS, {"图片": ("旧文档",)}):
            with self.assertRaises(ValueError):
                task.check()
        self.assertTrue(self.old.exists())
