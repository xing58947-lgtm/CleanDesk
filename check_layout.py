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
