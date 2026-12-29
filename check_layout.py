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


def scrolling_check():
    with tempfile.TemporaryDirectory() as tmp, patch.object(core, "STATE", Path(tmp)/"state"), patch.object(core, "DEMO", Path(tmp)/"files"):
        core.DEMO.mkdir()
        for n in range(1200):
            (core.DEMO/f"file-{n:04d}.txt").touch()
        root=tk.Tk()
        app=App(root)
        try:
            root.geometry("1020x754")
            root.update()
            assert len(app.visible)==1200 and len(app.list.find_all())<500
            app.list.yview_moveto(1)
            root.update()
            last=app.visible[-1].name
            assert last in [app.list.itemcget(i,'text') for i in app.list.find_all() if app.list.type(i)=='text']
            y=int(1199*48+24-app.list.canvasy(0))
            app.list.event_generate("<Button-1>", x=32, y=y)
            root.update()
            assert last not in app.chosen and len(app.chosen)==1199
            app.query.set("file-0000")
            root.update()
            assert app.at(24).name=="file-0000.txt"
            print("Large list scroll, selection and filter passed")
        finally:
            app.close()


def language_check():
    import languages as lang
    from tkinter import ttk
    def widgets(w):
        for child in w.winfo_children():
            yield child
            yield from widgets(child)
    with tempfile.TemporaryDirectory() as tmp, patch.object(core,"STATE",Path(tmp)/"state"), patch.object(core,"DEMO",Path(tmp)/"demo"), patch.object(lang,"current","zh"):
        core.prepare_demo()
        root = tk.Tk()
        app = App(root)
        try:
            root.update()
            app.query.set("csv")
            selected = app.chosen.copy()
            app.change_language()
            root.update()
            assert app.chosen == selected and "Organize" in app.go["text"]
            assert app.query.get()=="csv" and lang.load(core.STATE)=="en"
            for size in ("820x550","1020x754","1440x900"):
                root.geometry(size)
                root.update()
                assert app.bulk.winfo_ismapped() and app.search.winfo_width()>35
            for open_window in (app.statistics,app.preferences,app.settings,app.records_window,lambda:app.records_window(True)):
                win=open_window()
                root.update()
                assert win and win.title().replace("·","").isascii(), win.title()
                if "Rules" in win.title():
                    selector=next(c for c in widgets(win) if isinstance(c,ttk.Combobox))
                    assert "Study" in selector["values"]
                    selector.set("Study")
                    selector.event_generate("<<ComboboxSelected>>")
                    root.update()
                win.destroy()
            app.change_language()
            root.update()
            assert app.chosen==selected and "整理所选" in app.go["text"]
            print("Language switching and English dialogs passed")
        finally:
            app.close()


if __name__ == "__main__":
    language_check()
    check()
    template_check()
    scrolling_check()
