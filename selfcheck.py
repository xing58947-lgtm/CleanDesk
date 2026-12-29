"""Exercise the shipped GUI and file operations in a private temporary directory."""
from pathlib import Path
import tempfile
import os
from unittest.mock import patch


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(ui):
    core=ui.core
    with tempfile.TemporaryDirectory(prefix="CleanDesk-check-") as temp:
        state=Path(temp)/'state'
        demo=state/'示例桌面'
        with patch.object(core,'STATE',state), patch.object(core,'DEMO',demo):
            core.prepare_demo()
            root=ui.tk.Tk()
            app=None
            try:
                failures=[]
                root.report_callback_exception=lambda kind,err,tb:failures.append(str(err))
                app=ui.App(root)
                root.update()
                require(app.plan and app.plan.root==demo and len(app.chosen)==8,'Demo failed')
                if os.name=='nt':
                    require(app.drop is not None and app.drop.hwnd,'Windows drop registration failed')
                folder=Path(temp)/'资料 测试'
                folder.mkdir()
                src=folder/'课程笔记.txt'
                src.write_bytes(b'original')
                other=folder/'other.txt'
                other.write_bytes(b'keep')
                app.handle_drop([src])
                require(app.chosen=={src.name} and src.exists(),'Drop preview failed')
                plan=app.plan
                require(core.organize(plan,app.chosen)==(1,[]),'Move failed')
                dst=folder/core.BOX/'文档'/src.name
                require(dst.read_bytes()==b'original' and not src.exists(),'Archive mismatch')
                src.write_bytes(b'new')
                records=core.history(plan)
                require(records and core.undo(plan,records)[0]==0,'Collision check failed')
                require(src.read_bytes()==b'new' and dst.read_bytes()==b'original','Unexpected overwrite')
                src.rename(folder/'new.txt')
                require(core.undo(plan,core.history(plan))==(1,[]),'Retry failed')
                require(src.read_bytes()==b'original' and other.read_bytes()==b'keep','Restore failed')
                require(not failures,str(failures))
            finally:
                if app is None:
                    root.destroy()
                else:
                    app.close()
