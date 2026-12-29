"""用无控制台的 Python 启动。"""
from pathlib import Path
import runpy
import ctypes

try:
    runpy.run_path(str(Path(__file__).with_name("CleanDesk.py")), run_name="__main__")
except Exception as exc:
    ctypes.windll.user32.MessageBoxW(None, str(exc), "CleanDesk", 16)
