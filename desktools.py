"""拖放预览、统计与本地快捷键。"""
import json
import os
import tempfile
from pathlib import Path
import organizer as core

DEFAULT = {"搜索文件":"Ctrl+F","刷新预览":"F5","选择文件夹":"Ctrl+O",
           "批量重命名":"F2","操作历史":"Ctrl+H","类型统计":"Ctrl+T","查找重复":"Ctrl+D"}
CHOICES = ["未设置"]+[f"F{i}" for i in range(2,13)]+["Ctrl+"+x for x in "BDEFGHIJKLMNOPQRSTUWY"]


def validate(keys):
    if not isinstance(keys,dict) or keys.keys()!=DEFAULT.keys():
        raise ValueError("快捷键配置不完整")
    used={}
    for action,key in keys.items():
        if key not in CHOICES:
            raise ValueError("无效的快捷键")
        if key=="未设置":
            continue
        if key in used:
            raise ValueError(f"「{action}」和「{used[key]}」都用了 {key}，请更换一个。")
        used[key]=action
    return keys


def load_keys():
    try:
        return validate(json.loads((core.STATE/"keys.json").read_text(encoding="utf8")))
    except (ValueError,OSError):
        return DEFAULT.copy()


def save_keys(keys):
    validate(keys)
    core.STATE.mkdir(parents=True,exist_ok=True)
    core.safe_folder(core.STATE)
    with tempfile.NamedTemporaryFile(dir=core.STATE,delete=False) as tmp:
        name=Path(tmp.name)
    try:
        name.write_text(json.dumps(keys,ensure_ascii=False,indent=2),encoding="utf8")
        os.replace(name,core.STATE/"keys.json")
    finally:
        name.unlink(missing_ok=True)


def drop_target(paths):
    paths=[Path(p) for p in paths]
    if not paths or any(not p.is_absolute() for p in paths):
        raise ValueError("请拖入本地文件或一个文件夹。")
    if len(paths)==1 and paths[0].is_dir():
        core.check_root(paths[0])
        return paths[0],set()
    base=paths[0].parent
    if any(p.parent!=base or p.is_dir() for p in paths):
        raise ValueError("请一次拖入一个文件夹，或来自同一文件夹的多个文件。")
    core.check_root(base)
    return base,{p.name for p in paths}


def stats(items,extension=False):
    counts={}
    for item in items:
        key=Path(item.name).suffix.lower() if extension else item.group
        n,size=counts.get(key,(0,0))
        counts[key]=(n+1,size+item.signature[2])
    return sorted(counts.items(),key=lambda row:(-row[1][1],row[0]))
