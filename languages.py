"""Presentation language only. Never translate paths, storage keys or rule IDs."""
import ctypes
import locale
import os
from pathlib import Path
import tempfile

current = "zh"
TEMPLATES = {"日常":"Everyday", "课程学习":"Study", "摄影":"Photography", "办公":"Office"}
CATEGORIES = {
    "图片":"Images", "文档":"Documents", "表格":"Spreadsheets", "演示":"Slides",
    "音频":"Audio", "视频":"Video", "压缩包":"Archives", "课件":"Coursework",
    "作业":"Assignments", "实验数据":"Lab data", "照片":"Photos", "后期素材":"Editing",
    "合同协议":"Contracts", "文稿":"Drafts", "报表":"Reports",
}
ACTIONS = {
    "搜索文件":"Search files", "刷新预览":"Refresh preview", "选择文件夹":"Browse",
    "批量重命名":"Batch rename", "操作历史":"History", "类型统计":"Statistics",
    "查找重复":"Find duplicates", "整理":"Organize", "撤销整理":"Undo organize",
    "重命名":"Rename", "撤销重命名":"Undo rename", "暂存":"Stage", "撤销暂存":"Undo staging",
}


def tr(zh, en):
    return en if current == "en" else zh


def action_name(key):
    return tr(key, ACTIONS.get(key, key))


def category(key):
    return tr(key, CATEGORIES.get(key,key))


def system_language():
    if os.name == "nt":
        try:
            lang = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            if lang:
                return "zh" if lang & 0x3ff == 4 else "en"
        except (OSError, AttributeError):
            pass
    try:
        name = locale.getlocale()[0] or ""
    except ValueError:
        name = ""
    return "zh" if name.lower().startswith("zh") else "en"


def load(folder):
    global current
    try:
        value = (folder/"language.txt").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        value = ""
    current = value if value in ("zh", "en") else system_language()
    return current


def select(folder, value):
    global current
    if value not in ("zh", "en"):
        raise ValueError("Unsupported language")
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        path.write_text(value, encoding="ascii")
        os.replace(path, folder/"language.txt")
    finally:
        path.unlink(missing_ok=True)
    current = value
