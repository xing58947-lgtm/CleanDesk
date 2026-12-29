"""智能分类模板：内置预览、自定义模板，以及只读推荐。预览和推荐都不改用户文件。"""
from languages import tr
from pathlib import Path
import json
import os
import re
import stat
import tempfile

import organizer

PRESETS = {
    "日常": (),
    "课程学习": (("课件", "pdf ppt pptx"), ("作业", "doc docx odt"), ("实验数据", "csv xls xlsx")),
    "摄影": (("照片", "jpg jpeg heic avif"), ("后期素材", "tif tiff png")),
    "办公": (("合同协议", "pdf"), ("文稿", "doc docx odt rtf wps"), ("报表", "csv xls xlsx ods et")),
}

DETAILS = {
    "日常": "按默认类型整理图片、文档、表格、演示、音频、视频和压缩包。",
    "课程学习": "把课件、作业和实验数据从普通文档表格中分开，并按文件名关键词细分。",
    "摄影": "把常见照片和后期素材从其他图片中分开。",
    "办公": "把合同、文稿和报表从普通文档表格中分开。",
}

KEYWORDS = {
    "日常": {},
    "课程学习": {
        "课件": ("课件", "讲义", "提纲", "lecture", "slides", "syllabus"),
        "作业": ("作业", "习题", "homework", "assignment"),
        "实验数据": ("实验", "数据集", "dataset", "labdata"),
    },
    "摄影": {
        "照片": ("照片", "相片", "photo", "img_", "dsc"),
        "后期素材": ("后期", "精修", "retouch"),
    },
    "办公": {
        "合同协议": ("合同", "协议", "contract", "agreement"),
        "文稿": ("文稿", "草稿", "draft", "memo"),
        "报表": ("报表", "月报", "年报", "report"),
    },
}

SPECIFIC = {name: tuple(group for group, _ in rows) for name, rows in PRESETS.items()}
STORE = "templates.json"
MAX_CUSTOM = 40


def store_path():
    return organizer.STATE / STORE


def check_name(name):
    if (not isinstance(name, str) or not organizer.plain_name(name) or name != name.strip()
            or not 1 <= len(name) <= 24 or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or name.split(".")[0].rstrip().upper() in organizer.RESERVED):
        raise ValueError(tr('模板名「{}」无效。请用 1–24 个字符，避开路径、首尾空格和系统保留名。', 'Invalid template name “{}”. Use 1–24 characters without paths, outer spaces or reserved names.').format(name))
    if name in PRESETS:
        raise ValueError(tr('「{}」是内置模板，请换一个名称。', '“{}” is a built-in template. Choose another name.').format(name))
    return name


def builtin_rows(name):
    rows = list(PRESETS[name])
    claimed = {"." + ext for _, text in rows for ext in text.split()}
    for group, extensions in organizer.DEFAULTS.items():
        kept = [ext for ext in extensions if ext not in claimed]
        if kept:
            rows.append((group, " ".join(kept)))
    return rows


def merge_defaults(rows):
    claimed = set()
    merged = []
    for name, text in rows:
        merged.append((name, text))
        for token in re.split(r"[,，、;；\s]+", str(text).strip()):
            if token:
                claimed.add("." + token.lower().removeprefix("."))
    for group, extensions in organizer.DEFAULTS.items():
        kept = [ext for ext in extensions if ext not in claimed]
        if kept and group not in {name for name, _ in merged}:
            merged.append((group, " ".join(kept)))
        elif kept:
            # 同名分类已由自定义模板占用时，把剩余默认后缀并入该行，避免丢失类型。
            for index, (name, text) in enumerate(merged):
                if name == group:
                    merged[index] = (name, (text + " " + " ".join(kept)).strip())
                    break
    return merged


def custom_templates():
    try:
        data = json.loads(store_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ValueError(tr('自定义模板无法读取，请检查本机配置。', 'Cannot read saved templates. Check local settings.')) from exc
    if not isinstance(data, dict):
        raise ValueError(tr('自定义模板格式错误', 'Invalid template data'))
    result = {}
    for name, item in data.items():
        if not isinstance(item, dict):
            raise ValueError(tr('自定义模板格式错误', 'Invalid template data'))
        rows = item.get("rows")
        if not isinstance(rows, list) or any(not isinstance(row, list) or len(row) != 2 for row in rows):
            raise ValueError(tr('自定义模板格式错误', 'Invalid template data'))
        result[name] = {
            "description": item.get("description") or "",
            "rows": [(row[0], row[1]) for row in rows],
            "keywords": item.get("keywords") or {},
            "fill_defaults": bool(item.get("fill_defaults", True)),
        }
    return result


def write_custom(data):
    organizer.STATE.mkdir(parents=True, exist_ok=True)
    organizer.safe_folder(organizer.STATE)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=organizer.STATE, delete=False) as handle:
            tmp = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, store_path())
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


def lookup(name):
    if name in PRESETS:
        return {
            "name": name,
            "builtin": True,
            "description": DETAILS[name],
            "rows": builtin_rows(name),
            "keywords": KEYWORDS.get(name, {}),
            "fill_defaults": True,
        }
    custom = custom_templates()
    if name not in custom:
        raise ValueError(tr('没有名为「{}」的模板', 'Template “{}” not found').format(name))
    item = custom[name]
    rows = merge_defaults(item["rows"]) if item["fill_defaults"] else list(item["rows"])
    return {
        "name": name,
        "builtin": False,
        "description": item["description"],
        "rows": rows,
        "keywords": item["keywords"],
        "fill_defaults": item["fill_defaults"],
    }


def preview(name):
    """返回校验后的规则，不改当前分类、不写磁盘、不移动文件。"""
    return organizer.validate(lookup(name)["rows"])


def preview_rows(name):
    rules = preview(name)
    return [(group, " ".join(exts)) for group, exts in rules.items()]


def list_templates():
    items = [{
        "name": name,
        "builtin": True,
        "description": DETAILS[name],
    } for name in PRESETS]
    for name, item in custom_templates().items():
        items.append({
            "name": name,
            "builtin": False,
            "description": item["description"],
        })
    return items


def clean_keywords(keywords, rules):
    cleaned = {}
    if not keywords:
        return cleaned
    if not isinstance(keywords, dict):
        raise ValueError(tr('关键词配置无效', 'Invalid keyword settings'))
    return {group:list(words) for group, words in organizer.validated_keywords(keywords, rules).items()}


def classify_name(filename, rules, keywords=None):
    suffix = Path(filename).suffix.lower()
    if suffix in organizer.BLOCK:
        return None
    group = None
    for label, extensions in rules.items():
        if suffix in extensions:
            group = label
            break
    if not group:
        return None
    if keywords:
        stem = Path(filename).stem.casefold()
        best, best_len = None, 0
        for label in rules:
            words = keywords.get(label, ())
            if isinstance(words, str):
                words = words.split()
            for word in words:
                token = str(word).casefold()
                if token and token in stem and len(token) > best_len:
                    best, best_len = label, len(token)
        if best:
            return best
    return group


def apply(name):
    """保存模板规则并启用对应关键词。只改本机分类配置，不移动任何文件。"""
    item = lookup(name)
    rules = organizer.validate(item["rows"])
    clean_keywords(item["keywords"], rules)
    organizer.save_rules([(group, " ".join(exts)) for group, exts in rules.items()], item["keywords"])
    return rules


def save_template(name, rows, description="", keywords=None, fill_defaults=True):
    check_name(name)
    rules = organizer.validate(rows)
    stored = custom_templates()
    if name not in stored and len(stored) >= MAX_CUSTOM:
        raise ValueError(tr('自定义模板最多 {} 个，请先删除不用的模板。', 'You can save up to {} templates. Delete an unused one first.').format(MAX_CUSTOM))
    cleaned_keywords = clean_keywords(keywords, rules)
    stored[name] = {
        "description": description.strip() if isinstance(description, str) else "",
        "rows": [[group, " ".join(exts)] for group, exts in rules.items()],
        "keywords": cleaned_keywords,
        "fill_defaults": bool(fill_defaults),
    }
    write_custom(stored)
    return preview(name)


def save_current(name, description=""):
    rows = [(group, " ".join(exts)) for group, exts in organizer.RULES.items()]
    return save_template(name, rows, description, organizer.KEYWORDS, fill_defaults=False)


def delete_template(name):
    if name in PRESETS:
        raise ValueError(tr('内置模板不能删除', 'Built-in templates cannot be deleted.'))
    stored = custom_templates()
    if name not in stored:
        raise ValueError(tr('没有名为「{}」的模板', 'Template “{}” not found').format(name))
    del stored[name]
    if stored:
        write_custom(stored)
    else:
        try:
            store_path().unlink(missing_ok=True)
        except OSError as exc:
            raise OSError(tr('无法删除自定义模板配置', 'Cannot delete template data')) from exc
    return True


def suggest(root):
    """根据当前目录第一层文件推荐模板。只读，不改规则、不移动文件。"""
    root = Path(root).absolute()
    organizer.check_root(root)
    files = []
    with os.scandir(root) as entries:
        for entry in entries:
            name = entry.name
            if not organizer.plain_name(name):
                continue
            suffix = Path(name).suffix.lower()
            if suffix in organizer.BLOCK:
                continue
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & organizer.IGNORED:
                continue
            files.append(name)
    ranked = []
    for item in list_templates():
        meta = lookup(item["name"])
        rules = organizer.validate(meta["rows"])
        specific = set(SPECIFIC.get(item["name"], ()))
        if not item["builtin"]:
            specific = {group for group, _ in custom_templates()[item["name"]]["rows"]}
        matched = 0
        keyword_hits = 0
        for filename in files:
            group = classify_name(filename, rules, meta["keywords"])
            if group in specific:
                matched += 1
            stem = Path(filename).stem.casefold()
            words = meta["keywords"].get(group, ()) if group else ()
            if isinstance(words, str):
                words = words.split()
            if any(str(word).casefold() in stem for word in words if word):
                keyword_hits += 1
        ranked.append({
            "name": item["name"],
            "builtin": item["builtin"],
            "description": item["description"],
            "matched": matched,
            "keyword_hits": keyword_hits,
            "score": matched + keyword_hits * 3,
            "files": len(files),
        })
    ranked.sort(key=lambda row: (-row["score"], -row["matched"], row["name"]))
    return ranked
