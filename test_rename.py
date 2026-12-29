import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import organizer as core


class TestRename(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'示例'
        self.root.mkdir()
        swap=patch.object(core,'STATE',self.root.parent/'state')
        swap.start()
        self.addCleanup(swap.stop)
        self.names={'a.txt','b.TXT'}
        for n in self.names:
            (self.root/n).write_text(n)
        self.p=core.scan(self.root)
        self.preview=core.propose(self.p,self.names,'笔记',7)

    def apply(self):
        return core.rename_selected(self.p,self.names,'笔记',7,self.preview)

    def test_preview(self):
        self.assertEqual(self.preview,{'a.txt':'笔记_007.txt','b.TXT':'笔记_008.TXT'})
        self.assertEqual(core.activity(self.p),[])

    def test_undo_history(self):
        self.assertEqual(self.apply(),(2,[]))
        plan=core.scan(self.root)
        self.assertEqual(core.undo(plan,core.history(plan)),(2,[]))
        self.assertEqual(len(core.activity(plan)),4)
        self.assertEqual((self.root/'a.txt').read_text(),'a.txt')

    def test_bad_input(self):
        for n in ['..','A:B','../a','nul','LPT4','?', '']:
            with self.assertRaises(ValueError):
                core.propose(self.p,self.names,n,1)

    def test_conflict(self):
        (self.root/'笔记_008.TXT').touch()
        with self.assertRaises(ValueError):
            self.apply()
        self.assertTrue((self.root/'a.txt').is_file())

    def test_changed(self):
        (self.root/'a.txt').write_text("modified")
        self.assertEqual(self.apply()[0],1)
        self.assertEqual((self.root/'a.txt').read_text(),'modified')

    def test_mixed(self):
        self.apply()
        plan=core.scan(self.root)
        core.organize(plan,set(self.preview.values()))
        for i in range(2):
            self.assertEqual(core.undo(plan,core.history(plan)),(2,[]))
        self.assertEqual(len(core.activity(plan)),8)
        self.assertEqual((self.root/'b.TXT').read_text(),'b.TXT')

    def test_no_overwrite_undo(self):
        self.apply()
        (self.root/'a.txt').write_text('later')
        self.assertEqual(core.undo(self.p,core.history(self.p))[0],1)
        self.assertEqual((self.root/'a.txt').read_text(),'later')

class SortedBatch(unittest.TestCase):
    def test_sorted_numbering_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(core,'STATE',Path(tmp)/'state'):
            root=Path(tmp)/'files'
            root.mkdir()
            originals={'a.txt':b'a','b.txt':b'b'*20,'c.txt':b'ccc'}
            for name,data in originals.items():
                (root/name).write_bytes(data)
            plan=core.scan(root)
            plan.items.sort(key=lambda row: row.signature[2],reverse=True)
            selected={'a.txt','b.txt'}
            preview=core.propose(plan,selected,'文件')
            self.assertEqual(preview,{'b.txt':'文件_001.txt','a.txt':'文件_002.txt'})
            self.assertEqual(core.rename_selected(plan,selected,'文件',1,preview),(2,[]))
            self.assertEqual((root/'文件_001.txt').read_bytes(),originals['b.txt'])
            again=core.scan(root)
            self.assertEqual(core.undo(again,core.history(again)),(2,[]))
            self.assertEqual({p.name:p.read_bytes() for p in root.iterdir()},originals)
