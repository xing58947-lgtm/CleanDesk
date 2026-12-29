"""Run on a machine with a display using python check_layout.py."""
import tempfile
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
from CleanDesk import App, core


def check():
    with tempfile.TemporaryDirectory() as tmp, patch.object(core, "STATE", Path(tmp)/"state"), patch.object(core, "DEMO", Path(tmp)/"demo"):
        core.prepare_demo()
        root = tk.Tk()
        app = App(root)
        try:
            app.query.set("csv")
            selected = app.chosen.copy()
            assert len(selected) == 3
            for theme in range(2):
                if theme:
                    app.switch_theme()
                for size in app.sizes:
                    app.text_size.set(size)
                    app.change_size()
                    for geometry in ("820x550", "1020x754", "1440x900"):
                        root.geometry(geometry)
                        root.update()
                        assert app.chosen == selected and app.query.get() == "csv"
                        assert app.list.winfo_height() >= 48
                        for control in (app.go, app.back, app.search, app.bulk):
                            assert control.winfo_ismapped() and control.winfo_width() >= 32
            print("18 layout combinations passed")
        finally:
            app.close()


if __name__ == "__main__":
    check()

def template_check():
    from tkinter import ttk
    def widgets(parent):
        for child in parent.winfo_children():
            yield child
            yield from widgets(child)
    with tempfile.TemporaryDirectory() as tmp, patch.object(core,'STATE',Path(tmp)/'state'), patch.object(core,'DEMO',Path(tmp)/'demo'), patch.dict(core.RULES), patch.dict(core.KEYWORDS):
        core.prepare_demo()
        root=tk.Tk()
        app=App(root)
        try:
            root.update()
            app.settings()
            root.update()
            win=root.grab_current()
            select=next(c for c in widgets(win) if isinstance(c,ttk.Combobox))
            select.set('课程学习')
            select.event_generate('<<ComboboxSelected>>')
            root.update()
            assert core.category('作业.pdf')=='文档'
            next(c for c in widgets(win) if isinstance(c,tk.Button) and c['text']=='保存并预览').invoke()
            root.update()
            assert not app.chosen and core.category('作业.pdf')=='作业'
            assert len(app.plan.items)==8
            print('Template UI passed')
        finally:
            app.close()


if __name__ == '__main__':
    template_check()
