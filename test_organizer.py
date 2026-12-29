"""所有测试都在独立的临时目录中进行，不使用真实桌面。"""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import organizer as core


class TestDesk(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "练习 空间"
        self.root.mkdir()
        mock_state = patch.object(core, "STATE", self.root.parent / "state")
        mock_state.start()
        self.addCleanup(mock_state.stop)
        self.path = self.root / "报告.PDF"
        self.path.write_bytes(b"my report")
        self.dst = self.root / core.BOX / "文档" / self.path.name

    def scan(self):
        return core.scan(self.root)

    def run_one(self):
        return core.organize(self.scan(), {self.path.name})

    def revert(self):
        p = self.scan()
        return core.undo(p, core.history(p))

    def test_preview_is_read_only(self):
        for n in ("Desktop.ini",".私人.txt","~$文档.docx","浏览器.lnk","链接.url","Game.exe","程序.py","未完成.mp4.part"):
            (self.root / n).touch()
        sub = self.root / "子目录"
        sub.mkdir()
        (sub / "图片.png").touch()
        p = self.scan()
        self.assertEqual(p.ignored,9)
        self.assertEqual([i.name for i in p.items],[self.path.name])
        self.assertEqual(core.history(p),[])
        self.assertFalse(core.STATE.exists())
        self.assertFalse((self.root/core.BOX).exists())

    def test_selective_and_restart(self):
        other = self.root / "作业.csv"
        other.touch()
        self.assertEqual(self.run_one(), (1, []))
        self.assertTrue(other.is_file())
        self.assertEqual(self.dst.read_bytes(), b"my report")
        self.assertFalse(self.path.exists())
        self.assertEqual(self.revert(), (1, []))
        self.assertEqual(self.path.read_bytes(), b"my report")
        self.assertFalse(self.dst.exists())
        self.assertEqual(self.revert(), (0, []))

    def test_existing_conflict(self):
        self.dst.parent.mkdir(parents=True)
        self.dst.write_bytes(b"original")
        self.assertTrue(self.scan().items[0].problem)
        self.assertEqual(self.run_one(), (0, []))
        self.assertEqual(self.dst.read_bytes(), b"original")
        self.assertEqual(self.path.read_bytes(), b"my report")

    def test_conflict_appears_after_preview(self):
        p = self.scan()
        self.dst.parent.mkdir(parents=True)
        self.dst.write_bytes(b"existing")
        self.assertEqual(core.organize(p, {self.path.name})[0], 0)
        self.assertEqual(self.dst.read_bytes(), b"existing")
        self.assertTrue(self.path.is_file())

    def test_original_changed(self):
        p = self.scan()
        self.path.write_bytes(b"changed report")
        self.assertEqual(core.organize(p,{self.path.name})[0],0)
        self.assertFalse(self.dst.exists())

    def test_archive_changed(self):
        self.run_one()
        self.dst.write_bytes(b"modified new report")
        self.assertEqual(self.revert()[0],0)
        self.assertTrue(self.dst.exists())
        self.assertFalse(self.path.exists())

    def test_undo_conflict_retry(self):
        self.run_one()
        self.path.write_bytes(b"other")
        self.assertEqual(self.revert()[0],0)
        self.assertEqual(self.path.read_bytes(),b"other")
        self.path.rename(self.path.with_name("另一份.pdf"))
        self.assertEqual(self.revert(),(1,[]))

    def test_two_batches(self):
        self.run_one()
        (self.root/"附件.zip").touch()
        self.assertEqual(core.organize(self.scan(),{"附件.zip"}),(1,[]))
        self.assertEqual(self.revert(),(1,[]))
        self.assertTrue(self.dst.exists())
        self.assertEqual(self.revert(),(1,[]))
        self.assertTrue(self.path.exists())

    def test_symlinks(self):
        try:
            (self.root/"链接.pdf").symlink_to(self.path)
            (self.root/core.BOX).symlink_to(self.root.parent,target_is_directory=True)
        except OSError:
            self.skipTest("此设备无法创建测试链接")
        p = self.scan()
        self.assertEqual(len(p.items),1)
        self.assertTrue(p.items[0].problem)
        self.assertEqual(self.run_one()[0],0)

    def test_access_denied(self):
        with patch.object(core,"move_new",side_effect=PermissionError("已占用")):
            n,errors = self.run_one()
        self.assertEqual(n,0)
        self.assertTrue(errors)
        self.assertTrue(self.path.exists())
        self.assertFalse(core.history(self.scan()))

    def test_interrupted(self):
        original = core.move_new
        def sudden_stop(src,dst):
            original(src,dst)
            raise KeyboardInterrupt()
        with patch.object(core,"move_new",side_effect=sudden_stop):
            with self.assertRaises(KeyboardInterrupt):
                self.run_one()
        self.assertTrue(self.dst.exists())
        self.assertEqual(self.revert(),(1,[]))

    def test_folders_isolated(self):
        self.run_one()
        other = self.root.parent / "第二个目录"
        other.mkdir()
        self.assertFalse(core.history(core.scan(other)))

    def test_target_may_not_be_git_repo_or_drive(self):
        (self.root/".git").mkdir()
        with self.assertRaises(OSError):
            self.scan()
        with self.assertRaises(OSError):
            core.scan(Path(self.root.anchor))


if __name__ == "__main__":
    unittest.main()
