import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import organizer as core
import desktools as tools


class TestTools(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        m=patch.object(core,"STATE",self.root/"state")
        m.start()
        self.addCleanup(m.stop)
        self.a=self.root/"测试.CSV"
        self.a.write_bytes(b"abc")
        self.b=self.root/"测试2.csv"
        self.b.write_bytes(b"b")

    def test_multiple(self):
        self.assertEqual(tools.drop_target([self.a,self.b]),(self.root,{self.a.name,self.b.name}))
    def test_mixed(self):
        with self.assertRaises(ValueError):
            tools.drop_target([self.a,self.root])
    def test_folder(self):
        self.assertEqual(tools.drop_target([self.root]),(self.root,set()))
    def test_stats(self):
        rows=core.scan(self.root).items
        self.assertEqual(tools.stats(rows),[("表格",(2,4))])
        self.assertEqual(tools.stats(rows,True),[(".csv",(2,4))])
        self.assertEqual(tools.stats([]),[])
    def test_conflict(self):
        with self.assertRaises(ValueError):
            tools.save_keys({**tools.DEFAULT,"搜索文件":"F5"})
    def test_config(self):
        keys={**tools.DEFAULT,"搜索文件":"F9","操作历史":"未设置"}
        tools.save_keys(keys)
        self.assertEqual(keys,tools.load_keys())
        (core.STATE/"keys.json").write_text("{")
        self.assertEqual(tools.load_keys(),tools.DEFAULT)
