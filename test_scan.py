"""扫描性能相关路径、边界情况和预览保护。测试只使用临时目录。"""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import organizer as core


class ScanTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "扫描"
        self.root.mkdir()
        swap = patch.object(core, "STATE", self.base / "state")
        swap.start()
        self.addCleanup(swap.stop)
        rules = patch.object(core, "RULES", core.DEFAULTS.copy())
        rules.start()
        self.addCleanup(rules.stop)
        keywords = patch.object(core, "KEYWORDS", {})
        keywords.start()
        self.addCleanup(keywords.stop)

    def touch(self, name, data=b"x"):
        path = self.root / name
        path.write_bytes(data)
        return path

    def test_empty_folder(self):
        plan = core.scan(self.root)
        self.assertEqual(plan.items, [])
        self.assertEqual(plan.ignored, 0)
        self.assertFalse(core.STATE.exists())
        self.assertFalse((self.root / core.BOX).exists())

    def test_scan_matches_lstat_fingerprint(self):
        path = self.touch("报告.PDF", b"abc")
        item = core.scan(self.root).items[0]
        self.assertEqual(item.signature, core.fingerprint(path))
        self.assertEqual(item.group, "文档")

    def test_ignored_and_nested_files(self):
        self.touch("可见.txt")
        for name in ("Desktop.ini", ".hidden.txt", "~$tmp.docx", "a.lnk", "tool.exe", "note.part"):
            self.touch(name)
        nested = self.root / "子目录"
        nested.mkdir()
        (nested / "里面.pdf").write_bytes(b"no")
        (self.root / "文件夹.pdf").mkdir()
        plan = core.scan(self.root)
        self.assertEqual([item.name for item in plan.items], ["可见.txt"])
        self.assertEqual(plan.ignored, 8)
        self.assertTrue((nested / "里面.pdf").exists())

    def test_unicode_and_case(self):
        self.touch("车辆工程笔记.TXT", b"n")
        self.touch("续航测试.Csv", b"c")
        plan = core.scan(self.root)
        groups = {item.name: item.group for item in plan.items}
        self.assertEqual(groups["车辆工程笔记.TXT"], "文档")
        self.assertEqual(groups["续航测试.Csv"], "表格")

    def test_conflict_uses_archive_listing(self):
        src = self.touch("照片.jpg", b"new")
        dest = core.destination(self.root, "图片", True) / src.name
        dest.write_bytes(b"old")
        item = core.scan(self.root).items[0]
        self.assertEqual(item.problem, "同名，跳过")
        self.assertEqual(core.organize(core.scan(self.root), {src.name}), (0, []))
        self.assertEqual(dest.read_bytes(), b"old")
        self.assertEqual(src.read_bytes(), b"new")

    def test_archive_file_blocks_destination(self):
        self.touch("照片.jpg")
        (self.root / core.BOX).write_bytes(b"not a folder")
        item = core.scan(self.root).items[0]
        self.assertEqual(item.problem, "目录不可用")
        self.assertEqual(core.organize(core.scan(self.root), {"照片.jpg"})[0], 0)
        self.assertTrue((self.root / "照片.jpg").exists())

    def test_group_path_is_file(self):
        self.touch("照片.jpg")
        box = self.root / core.BOX
        box.mkdir()
        (box / "图片").write_bytes(b"blocked")
        item = core.scan(self.root).items[0]
        self.assertEqual(item.problem, "目录不可用")

    def test_symlink_skipped(self):
        target = self.touch("真实.pdf", b"real")
        try:
            (self.root / "链接.pdf").symlink_to(target)
        except OSError:
            self.skipTest("此设备无法创建测试链接")
        plan = core.scan(self.root)
        self.assertEqual([item.name for item in plan.items], ["真实.pdf"])
        self.assertEqual(plan.ignored, 1)

    def test_large_scan_correct_and_read_only(self):
        kinds = [(".pdf", "文档"), (".jpg", "图片"), (".csv", "表格"), (".zip", "压缩包"),
                 (".mp3", "音频"), (".unknown", None), (".lnk", None)]
        expected = 0
        ignored = 0
        for i in range(1200):
            ext, group = kinds[i % len(kinds)]
            self.touch(f"file_{i:04d}{ext}")
            if group:
                expected += 1
            else:
                ignored += 1
        started = time.perf_counter()
        plan = core.scan(self.root)
        elapsed = time.perf_counter() - started
        self.assertEqual(len(plan.items), expected)
        self.assertEqual(plan.ignored, ignored)
        self.assertEqual(plan.items, sorted(plan.items, key=lambda item: (
            item.problem != "", list(core.RULES).index(item.group), item.name.casefold())))
        self.assertFalse((self.root / core.BOX).exists())
        self.assertLess(elapsed, 2.0)
        for item in plan.items:
            self.assertEqual(item.signature, core.fingerprint(self.root / item.name))

    def test_scan_after_partial_archive(self):
        keep = self.touch("留下.txt", b"keep")
        moved = self.touch("移走.pdf", b"move")
        plan = core.scan(self.root)
        self.assertEqual(core.organize(plan, {moved.name}), (1, []))
        again = core.scan(self.root)
        self.assertEqual([item.name for item in again.items], [keep.name])
        self.assertTrue((self.root / core.BOX / "文档" / moved.name).exists())
        self.assertEqual(core.undo(again, core.history(again)), (1, []))
        self.assertEqual(moved.read_bytes(), b"move")

    def test_scan_does_not_create_state_or_archive(self):
        self.touch("笔记.txt")
        core.scan(self.root)
        self.assertFalse(core.STATE.exists())
        self.assertFalse((self.root / core.BOX).exists())
        self.assertTrue((self.root / "笔记.txt").exists())

    def test_index_updates_after_rule_change(self):
        self.touch("实验.csv")
        self.assertEqual(core.scan(self.root).items[0].group, "表格")
        core.RULES.clear()
        core.RULES.update({"实验数据": (".csv",)})
        self.assertEqual(core.category("实验.csv"), "实验数据")
        self.assertEqual(core.scan(self.root).items[0].group, "实验数据")

    def test_root_restrictions_still_apply(self):
        (self.root / ".git").mkdir()
        with self.assertRaises(OSError):
            core.scan(self.root)
        with self.assertRaises(OSError):
            core.scan(Path(self.root.anchor))
