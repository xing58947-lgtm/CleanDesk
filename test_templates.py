"""模板、智能分类和自定义规则测试。全部在临时目录中进行。"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import organizer
from rule_templates import (
    PRESETS, apply, classify_name, delete_template, list_templates, preview,
    save_current, save_template, suggest,
)


class Templates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "资料"
        self.root.mkdir()
        self.state = self.base / "state"
        self.rules_before = organizer.RULES.copy()
        self.keywords_before = organizer.KEYWORDS.copy()
        for field, value in (("STATE", self.state), ("RULES", organizer.DEFAULTS.copy()), ("KEYWORDS", {})):
            swap = patch.object(organizer, field, value)
            swap.start()
            self.addCleanup(swap.stop)
        self.addCleanup(self.restore)

    def restore(self):
        organizer.RULES.clear()
        organizer.RULES.update(self.rules_before)
        organizer.KEYWORDS.clear()
        organizer.KEYWORDS.update(self.keywords_before)

    def write(self, name, data=b"data"):
        path = self.root / name
        path.write_bytes(data)
        return path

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
        self.assertFalse(self.state.exists())

    def test_unknown_template(self):
        with self.assertRaises(ValueError):
            preview("不存在的模板")

    def test_list_includes_builtin(self):
        names = [item["name"] for item in list_templates()]
        self.assertEqual(names[:len(PRESETS)], list(PRESETS))
        self.assertTrue(all(item["builtin"] for item in list_templates()))

    def test_apply_does_not_move_files(self):
        src = self.write("课程作业.pdf", b"homework")
        apply("课程学习")
        self.assertTrue(src.exists())
        self.assertFalse((self.root / organizer.BOX).exists())
        self.assertEqual(organizer.category("课件.pdf"), "课件")
        self.assertEqual(organizer.category("课程作业.pdf"), "作业")
        self.assertEqual(organizer.category("记录.csv"), "实验数据")
        self.assertEqual(organizer.category("照片.png"), "图片")

    def test_smart_keywords_require_known_extension(self):
        apply("课程学习")
        self.assertEqual(organizer.category("作业.exe"), None)
        self.assertEqual(organizer.category("作业.unknown"), None)
        self.assertEqual(classify_name("第三章作业.pdf", preview("课程学习"), {"作业": ["作业"]}), "作业")
        self.assertIsNone(classify_name("作业.exe", preview("课程学习"), {"作业": ["作业"]}))

    def test_default_rules_ignore_keywords_until_apply(self):
        self.assertEqual(organizer.category("课程作业.pdf"), "文档")
        self.assertEqual(organizer.category("假期.jpg"), "图片")

    def test_apply_organize_undo_and_overwrite(self):
        src = self.write("实验记录.csv", b"table")
        apply("课程学习")
        plan = organizer.scan(self.root)
        self.assertEqual(plan.items[0].group, "实验数据")
        self.assertEqual(organizer.organize(plan, {src.name}), (1, []))
        archived = self.root / organizer.BOX / "实验数据" / src.name
        self.assertEqual(archived.read_bytes(), b"table")
        self.assertFalse(src.exists())
        self.assertEqual(organizer.undo(plan, organizer.history(plan)), (1, []))
        self.assertEqual(src.read_bytes(), b"table")

        plan = organizer.scan(self.root)
        organizer.organize(plan, {src.name})
        src.write_bytes(b"new copy")
        self.assertEqual(organizer.undo(plan, organizer.history(plan))[0], 0)
        self.assertEqual(src.read_bytes(), b"new copy")
        self.assertEqual(archived.read_bytes(), b"table")

    def test_stale_plan_after_apply(self):
        src = self.write("讲义.pdf", b"slides")
        plan = organizer.scan(self.root)
        apply("课程学习")
        self.assertEqual(organizer.organize(plan, {src.name})[0], 0)
        self.assertTrue(src.exists())

    def test_undo_after_manual_rule_change(self):
        src = self.write("月报.xlsx", b"sheet")
        apply("办公")
        plan = organizer.scan(self.root)
        self.assertEqual(plan.items[0].group, "报表")
        self.assertEqual(organizer.organize(plan, {src.name}), (1, []))
        organizer.save_rules([("表格", "xlsx")])
        self.assertEqual(organizer.KEYWORDS, {})
        self.assertEqual(organizer.undo(plan, organizer.history(plan)), (1, []))
        self.assertEqual(src.read_bytes(), b"sheet")

    def test_custom_template_roundtrip(self):
        save_template("我的课程", [("笔记", "md txt"), ("实验", "csv")],
                      description="自用", keywords={"实验": ["实验", "lab"]})
        names = [item["name"] for item in list_templates()]
        self.assertIn("我的课程", names)
        rules = preview("我的课程")
        self.assertEqual(rules["笔记"], (".md", ".txt"))
        self.assertIn(".pdf", rules["文档"])
        apply("我的课程")
        self.assertEqual(organizer.category("课堂笔记.md"), "笔记")
        self.assertEqual(organizer.category("lab-01.csv"), "实验")
        self.assertEqual(organizer.category("照片.jpg"), "图片")

    def test_custom_cannot_override_builtin_or_use_bad_name(self):
        with self.assertRaises(ValueError):
            save_template("日常", [("笔记", "md")])
        with self.assertRaises(ValueError):
            save_template("../x", [("笔记", "md")])
        with self.assertRaises(ValueError):
            delete_template("摄影")

    def test_save_current_and_delete_custom(self):
        organizer.save_rules([("实验数据", "csv tsv")])
        save_current("实验备份", "从当前规则保存")
        self.assertEqual(preview("实验备份"), {"实验数据": (".csv", ".tsv")})
        delete_template("实验备份")
        with self.assertRaises(ValueError):
            preview("实验备份")
        self.assertTrue((self.root).is_dir())

    def test_custom_preview_does_not_change_rules(self):
        save_template("临时", [("草稿", "txt")])
        before = organizer.RULES.copy()
        preview("临时")
        self.assertEqual(organizer.RULES, before)

    def test_fill_defaults_false_keeps_exact_rules(self):
        save_template("仅笔记", [("笔记", "md")], fill_defaults=False)
        self.assertEqual(preview("仅笔记"), {"笔记": (".md",)})
        apply("仅笔记")
        self.write("课堂.md")
        self.write("照片.jpg")
        plan = organizer.scan(self.root)
        self.assertEqual([item.name for item in plan.items], ["课堂.md"])
        self.assertEqual(plan.ignored, 1)

    def test_corrupt_custom_store(self):
        self.state.mkdir()
        (self.state / "templates.json").write_text("{")
        with self.assertRaises(ValueError):
            list_templates()
        self.assertTrue(self.root.is_dir())

    def test_suggest_prefers_course_template(self):
        for name in ("课件-第一章.pdf", "第三章作业.docx", "实验数据.csv", "随手记.txt"):
            self.write(name)
        ranked = suggest(self.root)
        self.assertEqual(ranked[0]["name"], "课程学习")
        self.assertGreater(ranked[0]["score"], 0)
        self.assertEqual(organizer.RULES, organizer.DEFAULTS)
        self.assertFalse((self.root / organizer.BOX).exists())

    def test_suggest_photo_folder(self):
        for name in ("DSC_1001.jpg", "精修.tif", "说明.txt"):
            self.write(name)
        ranked = suggest(self.root)
        self.assertEqual(ranked[0]["name"], "摄影")

    def test_suggest_office_folder(self):
        for name in ("租赁合同.pdf", "会议文稿.docx", "五月报表.xlsx"):
            self.write(name)
        ranked = suggest(self.root)
        self.assertEqual(ranked[0]["name"], "办公")

    def test_apply_conflict_skips_existing(self):
        src = self.write("合同.pdf", b"mine")
        apply("办公")
        dest = organizer.destination(self.root, "合同协议", True) / src.name
        dest.write_bytes(b"kept")
        plan = organizer.scan(self.root)
        self.assertEqual(plan.items[0].problem, "同名，跳过")
        self.assertEqual(organizer.organize(plan, {src.name}), (0, []))
        self.assertEqual(dest.read_bytes(), b"kept")
        self.assertEqual(src.read_bytes(), b"mine")

    def test_reload_keeps_applied_keywords(self):
        apply("课程学习")
        organizer.RULES.clear()
        organizer.KEYWORDS.clear()
        organizer.load_rules()
        self.assertEqual(organizer.category("期末作业.docx"), "作业")
        organizer.save_rules([("文档", "docx")])
        organizer.load_rules()
        self.assertEqual(organizer.category("期末作业.docx"), "文档")
