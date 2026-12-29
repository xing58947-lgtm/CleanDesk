import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from threading import Event
import organizer as core


class TestCopies(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'临时'
        self.root.mkdir()
        swap=patch.object(core,'STATE',self.root.parent/'state')
        swap.start()
        self.addCleanup(swap.stop)
        for name,data in [('图.txt',b'abc'),('副本.txt',b'abc'),('相同大小.txt',b'xyz'),('空.txt',b''),('空2.txt',b'')]:
            (self.root/name).write_bytes(data)
        self.p=core.scan(self.root)
        self.g,self.err=core.duplicates(self.p)

    def test_groups(self):
        self.assertEqual([[i.name for i in g] for g in self.g],[['图.txt','副本.txt']])
        self.assertFalse(self.err)

    def test_keep_at_least_one(self):
        with self.assertRaises(ValueError):
            core.stage(self.p,self.g,{'图.txt','副本.txt'})

    def test_restore(self):
        self.assertEqual(core.stage(self.p,self.g,{'图.txt'}),(1,[]))
        self.assertTrue((self.root/'副本.txt').exists())
        self.assertEqual(core.undo(self.p,core.history(self.p)),(1,[]))
        self.assertEqual((self.root/'图.txt').read_bytes(),b'abc')

    def test_changed_keeper(self):
        (self.root/'图.txt').write_bytes(b'changed')
        self.assertEqual(core.stage(self.p,self.g,{'副本.txt'})[0],0)

    def test_conflict(self):
        f=core.destination(self.root,core.STAGING,True)/'副本.txt'
        f.write_bytes(b'untouched')
        self.assertEqual(core.stage(self.p,self.g,{'副本.txt'})[0],0)
        self.assertEqual(f.read_bytes(),b'untouched')

    def test_cancel(self):
        event=Event()
        event.set()
        self.assertEqual(core.duplicates(self.p,event),([],[]))

    def test_digest_collision(self):
        with patch('hashlib.sha256') as mock:
            mock.return_value.digest.return_value=b'x'
            self.assertEqual(core.duplicates(self.p)[0],self.g)
