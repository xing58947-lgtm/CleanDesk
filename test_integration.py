import tempfile
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch
import organizer as core
import rule_templates as templates


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for key, value in [('STATE',self.root/'state'),('RULES',core.DEFAULTS.copy()),('KEYWORDS',{})]:
            change = patch.object(core,key,value)
            change.start()
            self.addCleanup(change.stop)

    def test_missing_windows_file_id(self):
        src = self.root/'作业.pdf'
        src.write_bytes(b'abc')
        entry = SimpleNamespace(name=src.name,stat=lambda **kw:SimpleNamespace(st_ino=0,st_dev=0))
        from contextlib import nullcontext
        with patch.object(core.os,'scandir',return_value=nullcontext([entry])):
            plan = core.scan(self.root)
        self.assertEqual(plan.items[0].signature,core.fingerprint(src))
        self.assertEqual(core.organize(plan,{src.name}),(1,[]))
        self.assertEqual(core.undo(plan,core.history(plan)),(1,[]))
        self.assertEqual(src.read_bytes(),b'abc')

    def test_atomic_save(self):
        templates.apply('课程学习')
        with patch.object(core.os,'replace',side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                templates.apply('摄影')
        self.assertEqual(core.category('作业.pdf'),'作业')
        core.KEYWORDS.clear()
        core.load_rules()
        self.assertEqual(core.category('作业.pdf'),'作业')

    def test_windows_case_collision(self):
        import ntpath
        src = self.root/'Slides.pdf'
        src.write_bytes(b'new')
        dst = core.destination(self.root,'文档',True)/'slides.PDF'
        dst.write_bytes(b'old')
        with patch.object(core.os.path,'normcase',ntpath.normcase):
            plan = core.scan(self.root)
            self.assertEqual(plan.items[0].problem,'同名，跳过')
            self.assertEqual(core.organize(plan,{src.name}),(0,[]))
        self.assertEqual(dst.read_bytes(),b'old')
        self.assertEqual(src.read_bytes(),b'new')
