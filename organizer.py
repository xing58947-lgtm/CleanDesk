"""CleanDesk 的文件整理逻辑。预览只读，整理和撤销共用同一套保护。"""
from languages import tr
from dataclasses import dataclass
import os
from pathlib import Path
import sqlite3
import stat
import sys
import uuid

# 想试改第一个功能？把 ".csv" 从「表格」移到新建的「实验数据」中。
RULES = {
    "图片": (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".heic", ".avif", ".tif", ".tiff"),
    "文档": (".doc", ".docx", ".pdf", ".txt", ".md", ".rtf", ".odt", ".wps"),
    "表格": (".csv", ".xls", ".xlsx", ".ods", ".et"),
    "演示": (".ppt", ".pptx", ".odp", ".dps"),
    "音频": (".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac"),
    "视频": (".mp4", ".mov", ".avi", ".mkv", ".wmv", ".webm", ".m4v"),
    "压缩包": (".zip", ".tar", ".gz", ".rar", ".7z", ".bz2", ".xz"),
}
BOX = "CleanDesk 归档"
APP = Path(__file__).resolve().parent
DEMO = APP / "示例桌面"
STATE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "CleanDesk"
if getattr(sys, "frozen", False):
    DEMO = STATE / "示例桌面"


def prepare_demo():
    # A one-file bundle extracts resources to a temporary directory on each run.
    if DEMO != APP / "示例桌面" and not DEMO.exists():
        import shutil
        shutil.copytree(APP / "示例桌面", DEMO)


IGNORED = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM | stat.FILE_ATTRIBUTE_REPARSE_POINT
BLOCK = (".exe", ".lnk", ".url", ".bat", ".cmd", ".ps1", ".msi", ".py", ".pyw", ".com", ".scr", ".dll")


KEYWORDS = {}
_INDEX = {}
_INDEX_TOKEN = None


def rule_index():
    """扩展名到分类的反向索引。规则原地更新后自动失效并重建。"""
    global _INDEX, _INDEX_TOKEN
    token = tuple(RULES.items())
    if token != _INDEX_TOKEN:
        index = {}
        for label, extensions in RULES.items():
            for ext in extensions:
                index[ext] = label
        _INDEX = index
        _INDEX_TOKEN = token
    return _INDEX


def match_keywords(name):
    """文件名包含模板关键词时，归入更具体的分类。未启用关键词时返回空。"""
    if not KEYWORDS:
        return None
    stem = Path(name).stem.casefold()
    best, best_len = None, 0
    for label in RULES:
        for word in KEYWORDS.get(label, ()):
            token = word.casefold()
            if token and token in stem and len(token) > best_len:
                best, best_len = label, len(token)
    return best


def category(name):
    """按文件扩展名查分类；启用模板关键词时，已识别文件可再按文件名细分。"""
    suffix = Path(name).suffix.lower()
    if suffix in BLOCK:
        return None
    group = rule_index().get(suffix)
    if not group:
        return None
    return match_keywords(name) or group


def plain_name(name):
    return (isinstance(name, str) and name and not name.startswith((".", "~"))
            and not name.endswith((" ", ".")) and not any(c in name for c in "/\\:\0"))


def safe_folder(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError(tr('请使用普通文件夹，不能是链接或重定向目录。\n{}', 'Choose a regular folder, not a link or redirected folder.\n{}').format(path))
    return info.st_dev, info.st_ino


def check_root(root):
    key = safe_folder(root)
    path = root.resolve(strict=True)
    if path == path.parent or path in (APP, STATE) or os.path.normcase(path.name) == os.path.normcase(BOX) or (path / ".git").exists():
        raise OSError(tr('请选桌面或普通资料文件夹，跳过磁盘根目录、归档目录、程序目录和 Git 仓库根目录。', 'Select a folder outside the drive root, archive, app folder or Git repository root.'))
    return key


def signature_of(info):
    # 不打开文件内容。预览与实际移动时对比身份、长度和修改时间。
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & IGNORED:
        raise OSError(tr('该文件受保护或属于链接', 'Protected file or link'))
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def fingerprint(path):
    return signature_of(path.lstat())


def destination(root, group, create=False):
    if not plain_name(group):
        raise OSError(tr('分类名无效', 'Invalid category name'))
    folder = root
    for part in (BOX, group):
        folder = folder / part
        if create:
            folder.mkdir(exist_ok=True)
        try:
            safe_folder(folder)
        except FileNotFoundError:
            if create:
                raise
    return folder


def require_free(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return
    raise FileExistsError(tr('目标位置已有同名文件或目录', 'A file or folder already exists at the destination'))


@dataclass(frozen=True)
class Item:
    name: str
    group: str
    signature: tuple
    problem: str = ""


@dataclass
class Plan:
    root: Path
    identity: tuple
    items: list
    ignored: int


def archive_occupancy(root):
    """一次核对归档目录，避免扫描时对每个文件重复 lstat 目标路径。"""
    box = root / BOX
    try:
        safe_folder(box)
    except FileNotFoundError:
        return False, None
    except OSError:
        return True, {}
    folders = {}
    for group in RULES:
        folder = box / group
        try:
            safe_folder(folder)
        except FileNotFoundError:
            folders[group] = set()
            continue
        except OSError:
            folders[group] = None
            continue
        try:
            with os.scandir(folder) as entries:
                folders[group] = {os.path.normcase(entry.name) for entry in entries}
        except OSError:
            folders[group] = None
    return False, folders


def destination_problem(root, group, name, box_bad, folders):
    if box_bad:
        return "目录不可用"
    if folders is None:
        return ""
    if group not in folders:
        try:
            require_free(destination(root, group) / name)
            return ""
        except FileExistsError:
            return "同名，跳过"
        except OSError:
            return "目录不可用"
    names = folders[group]
    if names is None:
        return "目录不可用"
    if os.path.normcase(name) in names:
        return "同名，跳过"
    return ""


def scan(root):
    root = Path(root).absolute()
    identity = check_root(root)
    rule_index()
    box_bad, folders = archive_occupancy(root)
    order = {label: index for index, label in enumerate(RULES)}
    rows, ignored = [], 0
    with os.scandir(root) as entries:
        for entry in entries:
            name = entry.name
            group = category(name)
            if not group or not plain_name(name):
                ignored += 1
                continue
            try:
                # Windows DirEntry.stat lacks the file ID used by undo and move checks.
                info = entry.stat(follow_symlinks=False)
                sig = fingerprint(root / name) if not info.st_ino or not info.st_dev else signature_of(info)
            except OSError:
                ignored += 1
                continue
            rows.append(Item(name, group, sig, destination_problem(root, group, name, box_bad, folders)))
    rows.sort(key=lambda x: (x.problem != "", order.get(x.group, len(order)), x.name.casefold()))
    return Plan(root, identity, rows, ignored)


def move_new(src, dst):
    # Windows 的 rename 在目标已存在时失败，绝不使用会覆盖目标的 replace。
    require_free(dst)
    if os.name == "nt":
        os.rename(src, dst)
    elif sys.platform.startswith("linux"):
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        if not hasattr(libc, "renameat2"):
            raise OSError(tr('系统不支持防覆盖移动', 'This system cannot move files safely without overwriting'))
        if libc.renameat2(-100, os.fsencode(src), -100, os.fsencode(dst), 1) != 0:
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err))
    else:
        raise OSError(tr('请在 Windows 上运行', 'Please use Windows'))


def open_db():
    STATE.mkdir(parents=True, exist_ok=True)
    safe_folder(STATE)
    db = sqlite3.connect(STATE / "undo.sqlite3", timeout=2)
    db.execute("""CREATE TABLE IF NOT EXISTS moves (
        id INTEGER PRIMARY KEY, folder TEXT, batch TEXT, name TEXT, category TEXT,
        fingerprint TEXT, state TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS activity (
        id INTEGER PRIMARY KEY, folder TEXT, batch TEXT, action TEXT, src TEXT, dst TEXT,
        stamp TEXT DEFAULT (datetime('now','localtime')))""")
    return db


def root_key(plan):
    return os.path.normcase(str(plan.root)) + "|" + str(plan.identity)


def history(plan):
    """返回当前目录最后一批尚未撤销的记录。扫描时不新建数据库。"""
    if not (STATE / "undo.sqlite3").exists():
        return []
    db = open_db()
    try:
        rows = db.execute("SELECT id,batch,name,category,fingerprint,state FROM moves WHERE folder=? ORDER BY id DESC",
                          (root_key(plan),)).fetchall()
        result = []
        for row in rows:
            _, batch, name, group, sig, state = row
            if result and batch != result[0][1]:
                break
            if not plain_name(name) or not (plain_name(group) or (group.startswith(RENAME) and plain_name(group[len(RENAME):]) and Path(group[len(RENAME):]).suffix==Path(name).suffix)):
                continue
            if state == "pending":
                # 上次运行可能突然中断，只恢复目的地身份相符的文件。
                try:
                    if str(fingerprint(moved_path(plan.root,name,group))) != sig:
                        continue
                except OSError:
                    continue
            result.append(row)
        return result
    finally:
        db.close()


def organize(plan, selected, keepers=None, rename_map=None):
    """移动列表中明确勾选的文件。先记录，再移动，以便意外退出后可撤销。"""
    todo = [i for i in plan.items if (keepers is not None or not i.problem) and i.name in selected]
    errors, total = [], 0
    if not todo:
        return total, errors
    db = open_db()
    batch = uuid.uuid4().hex
    try:
        for item in todo:
            try:
                if check_root(plan.root) != plan.identity:
                    raise OSError(tr('目录已变更', 'Folder changed'))
                if not plain_name(item.name) or category(item.name) != item.group:
                    raise OSError(tr('分类规则已改变，请刷新', 'Rules changed. Refresh the preview.'))
                src = plan.root / item.name
                if fingerprint(src) != item.signature:
                    raise OSError(tr('预览后文件有变动，请刷新', 'File changed after preview. Refresh to continue.'))
                target = STAGING if keepers is not None else item.group
                if rename_map is not None:
                    target=RENAME+rename_map[item.name]
                    dst=moved_path(plan.root,item.name,target)
                else:
                    dst = destination(plan.root, target, True) / item.name
                require_free(dst)
                with db:
                    idx = db.execute("INSERT INTO moves VALUES(NULL,?,?,?,?,?, 'pending')",
                                     (root_key(plan), batch, item.name, target, str(item.signature))).lastrowid
                try:
                    if fingerprint(src) != item.signature:
                        raise OSError(tr('文件已变化', 'File changed'))
                    if keepers is not None:
                        keeper = keepers[item.name]
                        if keeper.name in selected or not same_bytes(plan.root,keeper,item):
                            raise OSError(tr('内容有变化，已跳过', 'Content changed. Skipped.'))
                    move_new(src, dst)
                except OSError:
                    with db:
                        db.execute("DELETE FROM moves WHERE id=?", (idx,))
                    raise
                total += 1
                with db:
                    log_event(db,plan,batch,item.name,target)
                    db.execute("UPDATE moves SET state='done' WHERE id=?", (idx,))
            except OSError as e:
                errors.append(f"{item.name}  ·  {e}")
    finally:
        db.close()
    return total, errors


def undo(plan, records):
    """只还原身份相符、内容未检测到变化且原位置空闲的文件。"""
    errors, total = [], 0
    if not records:
        return total, errors
    if history(plan) != records:
        raise OSError(tr('撤销记录已变化，请刷新后重试', 'Undo records changed. Refresh and try again.'))
    db = open_db()
    try:
        for idx, batch, name, group, sig, _ in records:
            try:
                if check_root(plan.root) != plan.identity:
                    raise OSError(tr('目录已变更', 'Folder changed'))
                src = moved_path(plan.root,name,group)
                if str(fingerprint(src)) != sig:
                    raise OSError(tr('文件已修改或更换，请手动确认', 'File modified or replaced. Check it manually.'))
                with db:
                    db.execute("UPDATE moves SET state='pending' WHERE id=?", (idx,))
                move_new(src, plan.root / name)
                total += 1
                with db:
                    log_event(db,plan,batch,name,group,True)
                    db.execute("DELETE FROM moves WHERE id=?", (idx,))
            except OSError as e:
                errors.append(f"{name}  ·  {e}")
                with db:
                    db.execute("UPDATE moves SET state='done' WHERE id=?", (idx,))
    finally:
        db.close()
    return total, errors


# 用户规则与出厂规则分开。历史记录直接保存原分类名，不靠当前分类推算路径。
import json
import re
import tempfile

DEFAULTS = RULES.copy()
RESERVED = {"CON","PRN","NUL","AUX","CONIN$","CONOUT$","CLOCK$"}
RESERVED.update(prefix+n for prefix in ("COM","LPT") for n in "0123456789¹²³")
PROTECTED = set(BLOCK) | {".vbs",".js",".jse",".wsf",".hta",".jar",".pif",".reg",
                          ".cpl",".sys",".ini",".msix",".ahk",".sh",".appref-ms",".wsh"}


def validate(rows):
    rules, groups, owners = {}, set(), {}
    for name, text in rows:
        if (not isinstance(name,str) or not isinstance(text,str) or not plain_name(name)
                or name != name.strip() or len(name)>24
                or re.search(r'[<>:"/\\|?*\x00-\x1f]',name)
                or name.split('.')[0].rstrip().upper() in RESERVED):
            raise ValueError(tr('分类名「{}」无效。请用 1–24 个字符，避开路径、首尾空格和系统保留名。', 'Invalid name “{}”. Use 1–24 characters without paths, outer spaces or reserved names.').format(name))
        if name == STAGING:
            raise ValueError(tr('此名称已用于暂存重复文件，请换一个名称。', 'This name is reserved for staged copies.'))
        if name.casefold() in groups:
            raise ValueError(tr('分类名「{}」重复。', 'Duplicate name “{}”.').format(name))
        groups.add(name.casefold())
        extensions = []
        for token in re.split(r'[,，、;；\s]+',text.strip()):
            if not token:
                continue
            ext = "." + token.lower().removeprefix(".")
            if not re.fullmatch(r'\.[a-z0-9][a-z0-9_+-]{0,19}',ext):
                raise ValueError(tr('「{}」中的 {} 无效。请填单个后缀，如 pdf 或 .jpg。', 'Invalid extension in “{}” ({}). Enter one extension such as pdf or .jpg.').format(name, token))
            if ext in PROTECTED:
                raise ValueError(tr('{} 属于受保护类型，请把它从「{}」中移除。', '{} is protected. Remove it from “{}”.').format(ext, name))
            if ext in owners:
                raise ValueError(tr('{} 重复，出现在「{}」和「{}」。每个后缀只保留一次。', '{} appears in both “{}” and “{}”. Use each extension once.').format(ext, owners[ext], name))
            owners[ext] = name
            extensions.append(ext)
        if not extensions:
            raise ValueError(tr('请为「{}」填写扩展名，或移除该行。', 'Enter extensions for “{}” or remove the row.').format(name))
        rules[name] = tuple(extensions)
    return rules


def keywords_path():
    return STATE / "keywords.json"


def validated_keywords(mapping, rules):
    """只更新内存中的关键词。未知分类会被忽略，避免旧模板残留影响整理。"""
    cleaned = {}
    if mapping:
        if not isinstance(mapping, dict):
            raise ValueError(tr('关键词配置无效', 'Invalid keyword settings'))
        for group, words in mapping.items():
            if group not in rules:
                continue
            if isinstance(words, str):
                words = [part for part in re.split(r'[,，、;；\s]+', words) if part]
            if not isinstance(words, (list, tuple)):
                raise ValueError(tr('关键词配置无效', 'Invalid keyword settings'))
            tokens, seen = [], set()
            for word in words:
                if not isinstance(word, str):
                    raise ValueError(tr('关键词无效', 'Invalid keyword'))
                token = word.strip()
                if (not token or len(token) > 24 or token != word.strip()
                        or re.search(r'[<>:"/\\|?*\x00-\x1f]', token)):
                    raise ValueError(tr('关键词「{}」无效', 'Invalid keyword “{}”').format(word))
                key = token.casefold()
                if key not in seen:
                    seen.add(key)
                    tokens.append(token)
            if tokens:
                cleaned[group] = tuple(tokens)
    return cleaned


def apply_keywords(mapping=None):
    cleaned = validated_keywords(mapping, RULES)
    KEYWORDS.clear()
    KEYWORDS.update(cleaned)
    return cleaned


def set_keywords(mapping=None):
    save_rules([(group, " ".join(exts)) for group,exts in RULES.items()], mapping)


def load_keywords():
    try:
        data = json.loads(keywords_path().read_text(encoding="utf-8"))
        apply_keywords(data if isinstance(data, dict) else {})
    except (OSError, ValueError, TypeError):
        KEYWORDS.clear()


def save_rules(rows, keywords=None):
    rules = validate(rows)
    clean = validated_keywords(keywords, rules)
    STATE.mkdir(parents=True, exist_ok=True)
    safe_folder(STATE)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=STATE, delete=False) as f:
            tmp = Path(f.name)
            json.dump({"rows":[[k, " ".join(v)] for k,v in rules.items()], "keywords":clean}, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,STATE/"rules.json")
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
    RULES.clear()
    RULES.update(rules)
    apply_keywords(clean)
    try:
        keywords_path().unlink(missing_ok=True)
    except OSError:
        pass


def load_rules():
    embedded = None
    try:
        rows = json.loads((STATE/"rules.json").read_text(encoding="utf-8"))
        if isinstance(rows,dict):
            embedded = rows.get("keywords", {})
            rows = rows.get("rows")
        if not isinstance(rows,list) or any(not isinstance(r,list) or len(r)!=2 for r in rows):
            raise ValueError(tr('配置格式错误', 'Invalid configuration'))
        rules = validate(rows)
    except FileNotFoundError:
        rules = DEFAULTS.copy()
    RULES.clear()
    RULES.update(rules)
    if embedded is None:
        load_keywords()
    else:
        apply_keywords(embedded)


STAGING = "重复文件暂存"
CHUNK = 1024 * 1024


def checked_file(folder, item):
    path = folder / item.name
    if not plain_name(item.name) or fingerprint(path) != item.signature or path.lstat().st_nlink != 1:
        raise OSError(tr('文件已变动或存在硬链接，请重新查重', 'File changed or hard-linked. Scan again.'))
    return path


def same_bytes(folder, first, second, stop=None):
    a, b = checked_file(folder, first), checked_file(folder, second)
    if first.signature[:2] == second.signature[:2]:
        return False
    with a.open("rb") as left, b.open("rb") as right:
        while True:
            if stop and stop.is_set():
                return False
            block = left.read(CHUNK)
            if block != right.read(CHUNK):
                return False
            if not block:
                break
    checked_file(folder, first)
    checked_file(folder, second)
    return True


def duplicates(plan, stop=None):
    """先按大小分桶，摘要只做筛选，最终以实际字节为准。"""
    import hashlib
    from collections import defaultdict
    if check_root(plan.root) != plan.identity:
        raise OSError(tr('目录已变化', 'Folder changed'))
    sizes, hashes, skipped = defaultdict(list), defaultdict(list), []
    for item in plan.items:
        if item.signature[2]:
            sizes[item.signature[2]].append(item)
    for bucket in sizes.values():
        if len(bucket)<2:
            continue
        for item in bucket:
            try:
                digest=hashlib.sha256()
                with checked_file(plan.root,item).open("rb") as f:
                    while True:
                        if stop and stop.is_set():
                            return [], []
                        block=f.read(CHUNK)
                        if not block:
                            break
                        digest.update(block)
                checked_file(plan.root,item)
                hashes[digest.digest()].append(item)
            except OSError as e:
                skipped.append(f"{item.name} · {e}")
    groups=[]
    for bucket in hashes.values():
        if len(bucket)<2:
            continue
        matches=[]
        for item in sorted(bucket,key=lambda i:(len(i.name),i.name.casefold())):
            if stop and stop.is_set():
                return [], []
            try:
                for group in matches:
                    if same_bytes(plan.root,group[0],item,stop):
                        group.append(item)
                        break
                else:
                    matches.append([item])
            except OSError as e:
                skipped.append(f"{item.name} · {e}")
        groups.extend(group for group in matches if len(group)>1)
    groups.sort(key=lambda g:g[0].signature[2]*(len(g)-1),reverse=True)
    return groups,skipped


def stage(plan,groups,selected):
    keepers={}
    for group in groups:
        kept=[i for i in group if i.name not in selected]
        if not kept:
            raise ValueError(tr('每组必须至少保留一份', 'Keep at least one copy in each group.'))
        for item in group:
            if item.name in selected:
                keepers[item.name]=kept[0]
    if set(keepers)!=set(selected):
        raise ValueError(tr('选择范围已变化，请重新扫描', 'Selection changed. Scan again.'))
    return organize(plan,selected,keepers)


RENAME = ":name:"


def moved_path(folder, name, group):
    if group.startswith(RENAME):
        new=group[len(RENAME):]
        if not plain_name(new) or Path(new).suffix != Path(name).suffix:
            raise ValueError(tr('重命名记录无效', 'Invalid rename record'))
        return folder/new
    return destination(folder,group)/name


def propose(plan,selected,prefix,start=1):
    """按预览顺序编号。任何同名冲突均阻止整个批次开始。"""
    if (not plain_name(prefix) or prefix.strip()!=prefix or len(prefix)>60
            or re.search(r'[<>:"/\\|?*\x00-\x1f]',prefix)
            or prefix.split('.')[0].rstrip().upper() in RESERVED):
        raise ValueError(tr('请填写有效前缀（1–60 字，不能含路径、保留名或特殊字符）。', 'Use a valid prefix of 1–60 characters without paths, reserved names or special characters.'))
    if not isinstance(start,int) or not 0<=start<=999999:
        raise ValueError(tr('起始号应为 0 到 999999 之间的整数。', 'Start at a number between 0 and 999999.'))
    if check_root(plan.root)!=plan.identity:
        raise ValueError(tr('目录已改变，请刷新。', 'Folder changed. Refresh the preview.'))
    result={}
    for item in plan.items:
        if item.name in selected and not item.problem:
            new=f"{prefix}_{start+len(result):03d}{Path(item.name).suffix}"
            if new.casefold()!=item.name.casefold():
                try:
                    require_free(plan.root/new)
                except FileExistsError:
                    raise ValueError(tr('已有文件「{}」，请换前缀或起始号。', '“{}” already exists. Change the prefix or starting number.').format(new)) from None
            result[item.name]=new
    if not result or set(result)!=set(selected):
        raise ValueError(tr('请重新勾选可操作的文件。', 'Select eligible files again.'))
    return result


def rename_selected(plan,selected,prefix,start,preview):
    names=propose(plan,selected,prefix,start)
    if names!=preview:
        raise ValueError(tr('预览已变化，请重新确认。', 'Preview changed. Confirm again.'))
    names={k:v for k,v in names.items() if k.casefold()!=v.casefold()}
    return organize(plan,set(names),rename_map=names)


def log_event(db,plan,batch,name,target,undo=False):
    if target.startswith(RENAME):
        action,dest="重命名",target[len(RENAME):]
    else:
        action="暂存" if target==STAGING else "整理"
        dest=f"{BOX} / {target} / {name}"
    if undo:
        action="撤销"+action
        name,dest=dest,name
    db.execute("INSERT INTO activity(folder,batch,action,src,dst) VALUES(?,?,?,?,?)",
               (root_key(plan),batch,action,name,dest))


def activity(plan):
    if not (STATE/"undo.sqlite3").is_file():
        return []
    db=open_db()
    try:
        return db.execute("""SELECT stamp,action,src,dst FROM activity
                             WHERE folder=? ORDER BY id DESC LIMIT 500""",(root_key(plan),)).fetchall()
    finally:
        db.close()
