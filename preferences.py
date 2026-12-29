"""用户主动开启的登录启动项，只影响当前 Windows 用户。"""
from languages import tr
import os
from pathlib import Path
import sys

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "CleanDesk"
HOME = Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent


def command():
    if getattr(sys,"frozen",False):
        cmd = f'"{sys.executable}"'
    else:
        exe = Path(sys.executable).with_name("pythonw.exe")
        script = HOME / "Background.pyw"
        if not exe.is_file() or not script.is_file():
            raise OSError(tr('请确认已安装 Windows Python，并完整解压程序。', 'Install Python for Windows and extract all program files.'))
        cmd = f'"{exe}" "{script}"'
    if len(cmd) > 259:
        raise OSError(tr('路径过长，请将程序放在较短路径下。', 'Move the program to a shorter path.'))
    return cmd


def startup_state():
    if os.name != "nt":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN) as key:
            value,kind = winreg.QueryValueEx(key,NAME)
    except FileNotFoundError:
        return False
    if kind != winreg.REG_SZ or value != command():
        raise OSError(tr('已有其他路径的 CleanDesk 启动项，请先在旧版中关闭。', 'A different installation already starts at login. Disable it there first.'))
    return True


def set_startup(enabled):
    current = startup_state()
    if current is None:
        raise OSError(tr('登录启动仅支持 Windows。', 'Start at login requires Windows.'))
    if current == enabled:
        return
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,RUN,0,winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key,NAME,0,winreg.REG_SZ,command())
        else:
            winreg.DeleteValue(key,NAME)


def set_marker(folder,name,enabled):
    import organizer as core
    folder.mkdir(parents=True,exist_ok=True)
    core.safe_folder(folder)
    path=folder/name
    if enabled:
        if not path.is_file():
            path.touch(exist_ok=False)
    else:
        path.unlink(missing_ok=True)
