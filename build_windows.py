"""Build from a clean source extraction, never package user-edited demo files."""
import hashlib
import os
from pathlib import Path

SAMPLES = {'示例桌面/Python 练习.md': '316d285135626a7c225050e9112df1047983d614a2c6bad5a5e914f886830c98', '示例桌面/十二月开销.csv': 'cc879d162f073cd37e63c5a9fb3fd9bbb100c310661d4b18540de9b88961b4a9', '示例桌面/正在进行的作业/保持原位.txt': '591a4ee16ac30b848b25ec8d9d6c54ac48a77af3ac6bb827322c356f3b725120', '示例桌面/续航对比.svg': 'd8eed3c6550b260dad37b596203d855342fbf1efc85bb9e75e37733c88054c14', '示例桌面/续航测试 - 副本.csv': 'b59cdda84e4678fac79c757c285c9151703b8e9fc807b0c271ae200e327bf17f', '示例桌面/续航测试.csv': 'b59cdda84e4678fac79c757c285c9151703b8e9fc807b0c271ae200e327bf17f', '示例桌面/课程资料备份.zip': '3c3ca4b93ca8b5f21072118fb27f6439e1168b0993b78d36a5b8cfb102ef97bf', '示例桌面/车辆工程笔记 (2).txt': 'cad64e679c3248ae50877d122d77a84e1ccb49f5d52e214a7c1c664c2331781b', '示例桌面/车辆工程笔记.txt': 'cad64e679c3248ae50877d122d77a84e1ccb49f5d52e214a7c1c664c2331781b'}
BASE = Path(__file__).resolve().parent

def build_args():
    options = ["--onefile", "--windowed", "--clean", "--name", "CleanDesk",
               "--icon", "CleanDesk.ico", "--add-data", "CleanDesk.ico:.",
               "--add-data", "icon.png:."]
    for filename, digest in SAMPLES.items():
        source = BASE / filename
        if source.is_symlink() or hashlib.sha256(source.read_bytes()).hexdigest() != digest:
            raise ValueError("示例资料已修改，请在新解压的目录运行 Build.cmd")
        options.extend(["--add-data", f"{filename}:{Path(filename).parent.as_posix()}"])
    return options + ["CleanDesk.py"]

if __name__ == "__main__":
    if os.name != "nt":
        raise SystemExit("请在 Windows 上打包")
    import PyInstaller.__main__
    os.chdir(BASE)
    PyInstaller.__main__.run(build_args())
