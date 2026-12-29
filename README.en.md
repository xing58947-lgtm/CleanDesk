# CleanDesk · Desktop organizer

[简体中文](README.md) · **English**

Preview where each file will go before organizing your desktop. Keep the files you still need in place, move the rest into category folders and undo the last batch if you change your mind.

**1.2.0-rc.1** · Windows 10 / 11 x64 · Works offline · No account required

**[Download the portable Windows ZIP](https://github.com/xing58947-lgtm/CleanDesk/releases/download/v1.2.0-rc.1/CleanDesk-v1.2.0-rc.1-Windows-x64.zip)** · [Release notes and checksums](https://github.com/xing58947-lgtm/CleanDesk/releases/tag/v1.2.0-rc.1)

Extract the ZIP and open `CleanDesk.exe`. The candidate build is unsigned. Try it in the demo folder before using your own files.

## See it in 15 seconds

Leave the chart unchecked, organize the other seven files, then undo the move.

[![Preview, organize and undo a batch in CleanDesk](docs/demo-en.gif)](https://github.com/xing58947-lgtm/CleanDesk/raw/refs/heads/main/docs/CleanDesk-demo-en.mp4)

[Watch the MP4](docs/CleanDesk-demo-en.mp4) · [View the screenshot](docs/preview-en.png)

Recorded on Linux using copies of the sample files with English names. Windows dialogs and paths look different.

## First run

1. The interface starts in Chinese for a Chinese Windows display language and English otherwise. Click **English** or **中文** next to Settings to switch instantly. CleanDesk remembers your choice.
2. In **Demo**, uncheck the chart (`续航对比.svg`). Click **Organize** and confirm the folder and count. Select **Undo** to bring the files back.
3. Use **Desktop** or **Browse** to preview your own files. Review the checked items and back up important files before confirming.

Changing language never renames your files or folders. The archive is named `CleanDesk 归档`. English labels appear alongside the original built-in folder names. Edit the actual destination names under **Rules** if you prefer different names.

## Choose a workflow

| Rules | Statistics |
| --- | --- |
| [![Study template](docs/templates-en.png)](docs/templates-en.png) | [![File counts and sizes](docs/statistics-en.png)](docs/statistics-en.png) |
| Pick Study, Office or Photography. Adjust extensions or prioritize filename keywords. Save a personal template for later. | Press Ctrl+T to see file counts and total size by category or extension. Search first to narrow the results. |

- **Batch rename** — select files and press F2. Check the numbering and original extensions before applying changes.
- **Duplicates** — keep at least one copy per group. Staging moves the selected copies and does not free disk space.
- **Schedule** — reminders and automatic moves only run during the current session. Automatic mode includes unchecked and newly added eligible files in the chosen folder.

## File safety

Only top-level files are considered. Shortcuts, hidden files and name conflicts are skipped. Moving files changes their paths and may trigger cloud sync. Undo skips changed files and occupied paths. History stores local paths under `%LOCALAPPDATA%\CleanDesk`.

## Run from source

Use Python 3.10 or newer with Tkinter and SQLite. Run `python CleanDesk.py` to launch, `python -m unittest discover -v` for tests and `python check_layout.py` for GUI checks. On Windows, run `Build.cmd` in a fresh checkout to build the EXE. The first build downloads PyInstaller.

[Report a problem](https://github.com/xing58947-lgtm/CleanDesk/issues) · [Windows build](https://github.com/xing58947-lgtm/CleanDesk/actions/workflows/windows.yml)
