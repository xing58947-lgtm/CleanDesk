"""CleanDesk 1.2.0-rc.1 · 本地桌面整理助手。用 python CleanDesk.py 启动。"""
import languages as lang
from languages import tr
import ctypes
import os
from pathlib import Path
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.font import Font
import organizer as core
import rule_templates as templates
from tkinter import simpledialog
import desktools as tools
import preferences as prefs
import time
from schedule_task import Task

# Windows 11 Fluent Design tokens (Mica-like neutrals + system accent).
# BG: window layer, PAPER: card layer, SOFT: accent-tinted fill, LINE: stroke.
BG, PAPER, INK, MUTED, LINE = "#F3F3F3", "#FFFFFF", "#1B1B1B", "#616161", "#E5E5E5"
BLUE, SOFT = "#0067C0", "#E8F2FA"
FONT = "Segoe UI Variable Text" if os.name == "nt" else "Noto Sans CJK SC"
COLORS = {"图片": "#8764B8", "文档": "#2B88D8", "表格": "#107C41", "演示": "#D83B01",
          "音频": "#C239B3", "视频": "#5C2E91", "压缩包": "#986F0B"}

LIGHT=(BG,PAPER,INK,MUTED,LINE,BLUE,SOFT,COLORS,"#0067C0","#FFFFFF")
DARK=("#202020","#2B2B2B","#FFFFFF","#C8C8C8","#3D3D3D","#4CC2FF","#2C3E4C",
      dict(zip(COLORS,("#C3A3FF","#8EB5FF","#5EDBBC","#FFAC7F","#FF98CB","#A89AFF","#F5C771"))),
      "#4CC2FF","#000000")
ACCENT, ACCENT_FG = "#0067C0", "#FFFFFF"


def palette(dark):
    global BG,PAPER,INK,MUTED,LINE,BLUE,SOFT,COLORS,ACCENT,ACCENT_FG
    BG,PAPER,INK,MUTED,LINE,BLUE,SOFT,COLORS,ACCENT,ACCENT_FG=DARK if dark else LIGHT


def blend(color, other, ratio):
    """Mix two #RRGGBB colors; ratio is the share of `color`."""
    a=[int(color[i:i+2],16) for i in (1,3,5)]
    b=[int(other[i:i+2],16) for i in (1,3,5)]
    return "#"+"".join(f"{round(x*ratio+y*(1-ratio)):02X}" for x,y in zip(a,b))


def enable_dpi_awareness():
    """Opt into per-monitor DPI awareness on Windows so text stays crisp.

    Must run before the Tk root is created. Any failure is non-fatal: the
    app simply falls back to the system-scaled (possibly blurrier) mode.
    """
    if os.name != "nt":
        return
    try:
        # PROCESS_PER_MONITOR_DPI_AWARE = 2 (Windows 8.1+).
        if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:
            return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass


def pick_font(root):
    """Prefer Segoe UI Variable, then Segoe UI / YaHei UI, by availability."""
    global FONT
    try:
        from tkinter.font import families
        available=set(families(root))
    except tk.TclError:
        return FONT
    choices=(("Segoe UI Variable Text","Segoe UI Variable Display","Segoe UI",
              "Microsoft YaHei UI") if os.name=="nt" else
             ("Noto Sans CJK SC","Microsoft YaHei UI","Segoe UI"))
    for name in choices:
        if name in available:
            FONT=name
            break
    return FONT


def desktop():
    if os.name == "nt":
        # 从 Windows 获取实际桌面路径，兼容已迁到其他磁盘的桌面。
        out = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, out) == 0 and out.value:
            return Path(out.value)
        raise OSError(tr('无法定位桌面，请点「选择文件夹」手动指定。', 'Cannot locate your desktop. Use Browse to select it.'))
    return Path.home() / "Desktop"


def display_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:g} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


class App:
    def __init__(self, root):
        self.root = root
        self.query=tk.StringVar(root,"")
        self.sort_by=None
        self.descending=False
        self.plan = None
        self.chosen = set()
        self.recent = []
        self.busy = False
        self.task=self.alarm=self.tray=None
        self.last=""

        pick_font(root)
        # Physical pixels per 96-dpi unit; >1 on high-DPI Windows displays.
        try:
            self.scale=max(1.0, root.winfo_fpixels("1i")/96.0)
        except tk.TclError:
            self.scale=1.0
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(round(1020*self.scale),sw-36)}x{min(round(754*self.scale),sh-100)}")
        root.minsize(min(round(820*self.scale),sw-36),min(round(530*self.scale),sh-100))
        self.to_tray=(core.STATE/"close.tray").is_file()
        root.protocol("WM_DELETE_WINDOW", self.request_close)
        root.report_callback_exception = self.exception
        self.font = Font(family=FONT, size=-14)
        self.small = Font(family=FONT, size=-13)
        self.bold = Font(family=FONT, size=-14, weight="bold")
        self.sizes={"标准":14,"大号":18,"特大":22}
        try:
            pref=(core.STATE/"text-size.txt").read_text(encoding="utf8").strip()
        except (OSError,UnicodeError):
            pref=""
        self.text_size=tk.StringVar(root,pref if pref in self.sizes else "大号")
        self.body=Font(family=FONT,size=-18)
        self.meta=Font(family=FONT,size=-16)
        self.badge=Font(family=FONT,size=-17,weight="bold")
        self.controls=Font(family=FONT,size=-16,weight="bold")
        self.caption_fonts={}
        self.layout_key=None
        root.bind("<Configure>",self.fit_fonts,add="+")
        self.dark=(core.STATE/"dark.mode").is_file()
        self.build()
        self.query.trace_add("write",self.search_changed)
        self.bind_keys(tools.load_keys())
        self.drop=None
        if os.name=="nt":
            try:
                from windrop import Drop
                self.drop=Drop(root)
                root.after(180,self.poll_drop)
            except Exception:
                self.last=tr('拖放不可用，请选择文件夹', 'Drag and drop unavailable. Use Browse.')
                self.task_label()
        root.bind("<Control-a>",lambda e:None if e.widget==self.search else self.toggle_all())
        root.bind("<Control-z>",lambda e:None if e.widget==self.search else self.run(True))
        if core.DEMO.is_dir():
            self.load(core.DEMO)
        else:
            self.folder.config(text=tr('请选择文件夹', 'Select a folder'))

    def handle_drop(self,paths):
        if self.busy or self.root.grab_current():
            return
        try:
            folder,names=tools.drop_target(paths)
        except (OSError,ValueError) as exc:
            messagebox.showwarning(tr('未载入', 'Could not load'),str(exc),parent=self.root)
            return
        if not self.load(folder,tr('已打开目录，请勾选文件', 'Folder opened. Select files to organize.')):
            return
        if names:
            self.chosen={i.name for i in self.plan.items if i.name in names and not i.problem}
            self.notice=tr('拖入 {} 项，已勾选 {} 项', 'Dropped {}   ·   Selected {}').format(len(names), len(self.chosen))
            self.render()

    def poll_drop(self):
        try:
            while self.drop.queue:
                self.handle_drop(self.drop.queue.popleft())
        finally:
            self.root.after(180,self.poll_drop)

    def bind_keys(self,keys):
        for seq in getattr(self,"bound",[]):
            self.root.unbind(seq)
        self.bound=[]
        self.keys=keys
        actions={"搜索文件":lambda:self.focus_search(None),"刷新预览":self.reload,
                 "选择文件夹":self.pick,"批量重命名":lambda:self.records_window(True),
                 "操作历史":self.records_window,"类型统计":self.statistics,"查找重复":self.find_copies}
        for action,key in keys.items():
            if key=="未设置":
                continue
            seq="<Control-"+key[-1].lower()+">" if key.startswith("Ctrl+") else "<"+key+">"
            def invoke(event,fn=actions[action]):
                if not self.busy and not self.root.grab_current():
                    fn()
                return "break"
            self.root.bind(seq,invoke)
            self.bound.append(seq)

    def key_options(self,parent):
        win=tk.Toplevel(parent)
        win.transient(parent)
        win.configure(bg=BG)
        win.title(tr('CleanDesk   ·   快捷键', 'CleanDesk   ·   Shortcuts'))
        win.grab_set()
        self.label(win,tr('快捷键', 'Shortcuts'),size=21,bold=True).pack(anchor="w",padx=22,pady=(18,6))
        self.label(win,tr('仅主窗口生效。Ctrl+A 全选和 Ctrl+Z 撤销为固定操作。', 'Main window only. Ctrl+A selects all and Ctrl+Z undoes the last batch.'),MUTED,13).pack(padx=22,pady=(0,15))
        values={}
        def shown(key):
            return tr("未设置","None") if key=="未设置" else key
        for action in tools.DEFAULT:
            row=self.box(win,PAPER)
            row.pack(fill="x",padx=22,pady=1)
            self.label(row,lang.action_name(action)).pack(side="left",padx=12)
            var=tk.StringVar(win,shown(self.keys[action]))
            values[action]=var
            ttk.Combobox(row,width=13,values=[shown(key) for key in tools.CHOICES],state="readonly",textvariable=var,
                         font=self.font).pack(side="right",padx=12,pady=7)
        def close():
            win.destroy()
            parent.grab_set()
        def save():
            keys={k:("未设置" if v.get()=="None" else v.get()) for k,v in values.items()}
            try:
                tools.save_keys(keys)
            except (ValueError,OSError) as err:
                messagebox.showwarning(tr('未保存', 'Not saved'),str(err),parent=win)
                return
            self.bind_keys(keys)
            close()
        def reset():
            for k,v in values.items():
                v.set(tools.DEFAULT[k])
        bar=self.box(win,BG)
        bar.pack(fill="x",padx=22,pady=14)
        self.button(bar,tr('恢复默认', 'Restore defaults'),reset).pack(side="left")
        self.button(bar,tr('保存快捷键', 'Save shortcuts'),save,ACCENT,ACCENT_FG).pack(side="right")
        self.button(bar,tr('取消', 'Cancel'),close).pack(side="right",padx=6)
        win.protocol("WM_DELETE_WINDOW",close)
        win.bind("<Escape>",lambda e:close())
        return win

    def statistics(self):
        if not self.plan or self.busy:
            return
        items=self.filtered()
        total=sum(i.signature[2] for i in items)
        win=tk.Toplevel(self.root)
        win.transient(self.root)
        win.grab_set()
        win.title(tr('CleanDesk   ·   文件类型统计', 'CleanDesk   ·   File statistics'))
        win.configure(bg=BG)
        win.geometry("685x490")
        win.minsize(560,330)
        head=self.box(win,BG)
        head.pack(fill="x",padx=22,pady=(19,7))
        self.label(head,tr('类型统计', 'Statistics'),size=22,bold=True).pack(side="left")
        self.label(win,tr('当前预览共 {} 个文件，合计 {}。按文件大小占比排序。', '{} files   ·   {} total   ·   Sorted by disk usage').format(len(items), display_size(total)),MUTED,13).pack(anchor="w",padx=23)
        frame=self.box(win,PAPER)
        frame.pack(fill="both",expand=True,padx=22,pady=17)
        c=tk.Canvas(frame,bg=PAPER,highlightthickness=0)
        scroll=ttk.Scrollbar(frame,command=c.yview)
        scroll.pack(side="right",fill="y")
        c.config(yscrollcommand=scroll.set)
        c.pack(fill="both",expand=True)
        c.bind("<MouseWheel>",lambda e:c.yview_scroll(-int(e.delta/120),"units"))
        extension=False
        def draw(e=None):
            rows=tools.stats(items,extension)
            w=c.winfo_width()
            c.delete("all")
            c.config(scrollregion=(0,0,w,max(c.winfo_height(),len(rows)*50+45)))
            def text(x,y,s,anchor="w",color=INK):
                c.create_text(x,y,text=s,font=self.small,fill=color,anchor=anchor)
            text(15,22,tr('扩展名', 'Extension') if extension else tr('分类', 'Category'),color=MUTED)
            for x,s in [(w-194,tr('占比', 'Share')),(w-118,tr('数量', 'Count')),(w-17,tr('大小', 'Size'))]:
                text(x,22,s,"e",MUTED)
            if not rows:
                text(20,77,tr('没有匹配文件', 'No matching files'))
            for n,(name,(num,size)) in enumerate(rows):
                y=n*50+68
                color=COLORS.get(name,BLUE)
                ratio=size/total if total else 0
                text(15,y,self.shorten(name if extension else lang.category(name),115))
                c.create_line(140,y,w-260,y,width=9,fill=LINE,capstyle="round")
                if ratio:
                    c.create_line(140,y,140+(w-400)*ratio,y,width=9,fill=color,capstyle="round")
                text(w-194,y,f"{ratio:.1%}","e")
                text(w-118,y,num,"e")
                text(w-17,y,display_size(size),"e")
        def toggle():
            nonlocal extension
            extension=not extension
            change.config(text=tr('按分类查看', 'By category') if extension else tr('按扩展名查看', 'By extension'))
            c.yview_moveto(0)
            draw()
        change=self.button(head,tr('按扩展名查看', 'By extension'),toggle,SOFT,BLUE)
        change.pack(side="right")
        c.bind("<Configure>",draw)
        win.bind("<Escape>",lambda e:win.destroy())
        return win

    def preferences(self):
        if self.busy:
            return
        win=tk.Toplevel(self.root)
        win.title(tr('CleanDesk   ·   设置中心', 'CleanDesk   ·   Settings'))
        win.configure(bg=BG)
        win.transient(self.root)
        win.resizable(False,False)
        win.grab_set()
        top=self.box(win,BG)
        top.pack(fill="x",padx=24,pady=(20,12))
        tk.Label(top,image=self.logo,bg=BG,bd=0).pack(side="left",padx=(0,12))
        self.label(top,tr('设置中心', 'Settings'),size=22,bold=True).pack(side="left")
        self.label(top,"CleanDesk   /   1.2.0-rc.1",MUTED,13).pack(side="right")
        reason=tr('仅支持 Windows', 'Windows only')
        try:
            startup=prefs.startup_state()
        except OSError as e:
            reason=str(e)
            startup=None
        dark=tk.BooleanVar(win,self.dark)
        tray=tk.BooleanVar(win,self.to_tray)
        login=tk.BooleanVar(win,bool(startup))
        def option(title,desc,var,enabled=True):
            card=self.box(win,PAPER)
            card.pack(fill="x",padx=24,pady=4)
            check=tk.Checkbutton(card,text=title,variable=var,bg=PAPER,fg=INK,
                   selectcolor=SOFT,activebackground=PAPER,activeforeground=BLUE,
                   highlightthickness=0,font=self.bold,bd=0,anchor="w",
                   state="normal" if enabled else "disabled",disabledforeground=MUTED)
            check.pack(anchor="w",padx=14,pady=(13,4))
            hint=self.label(card,desc,MUTED,13)
            hint.configure(wraplength=475,justify="left")
            hint.pack(anchor="w",padx=(39,20),pady=(0,13))
        option(tr('深色模式', 'Dark mode'),tr('主窗口、文件预览和设置窗口同步切换。', 'Use a dark background throughout CleanDesk.'),dark)
        option(tr('关闭窗口时收起到托盘', 'Minimize to tray on close'),tr('点击托盘图标恢复窗口。可在此页点「退出程序」完全关闭。', 'Click the tray icon to restore. Use Quit here to exit completely.'),tray,os.name=="nt")
        option(tr('登录 Windows 时启动', 'Start at Windows sign-in'),tr('登录当前账户后打开示例桌面。不会恢复定时任务或移动文件。', 'Open the demo on sign-in. No scheduled tasks will resume or move files.') if startup is not None else reason,login,startup is not None)
        self.label(win,tr('定时整理单独开启，仅在本次运行期间有效。', 'Schedules only run during the current session.'),MUTED,13).pack(anchor="w",padx=25,pady=13)
        def save():
            change=startup is not None and startup!=login.get()
            if change and login.get() and not messagebox.askokcancel(tr('添加登录启动项', 'Start at sign-in'),
                    tr('为当前 Windows 用户添加 CleanDesk 启动项？\n\n', 'Start CleanDesk when you sign in to Windows?\n\n')+str(prefs.HOME)+tr('\n\n可随时在此关闭。', '\n\nYou can turn this off in Settings.'),default="cancel",parent=win):
                return
            try:
                if change:
                    prefs.set_startup(login.get())
                if tray.get()!=self.to_tray:
                    prefs.set_marker(core.STATE,"close.tray",tray.get())
                    self.to_tray=tray.get()
            except OSError as e:
                messagebox.showerror(tr('设置未全部保存', 'Some settings could not be saved'),str(e),parent=win)
                return
            switch=dark.get()!=self.dark
            win.destroy()
            if switch:
                self.switch_theme()
        def quit_app():
            win.destroy()
            self.close()
        footer=self.box(win,PAPER)
        footer.pack(fill="x")
        self.button(footer,tr('快捷键', 'Shortcuts'),lambda:self.key_options(win),SOFT,BLUE).pack(side="left",padx=(12,0))
        self.button(footer,tr('退出程序', 'Quit'),quit_app,PAPER,"#FEA4AF" if self.dark else "#A33544").pack(side="left",padx=12,pady=14)
        self.button(footer,tr('保存设置', 'Save settings'),save,ACCENT,ACCENT_FG).pack(side="right",padx=(8,22))
        self.button(footer,tr('取消', 'Cancel'),win.destroy).pack(side="right")
        win.bind("<Escape>",lambda e:win.destroy())
        return win

    def request_close(self):
        if self.to_tray and os.name=="nt":
            self.hide()
        else:
            self.close()

    def switch_theme(self):
        if self.busy:
            return
        self.dark=not self.dark
        try:
            core.STATE.mkdir(parents=True,exist_ok=True)
            core.safe_folder(core.STATE)
            marker=core.STATE/"dark.mode"
            if self.dark:
                marker.touch(exist_ok=False)
            else:
                marker.unlink(missing_ok=True)
        except OSError:
            messagebox.showwarning(tr('外观', 'Appearance'),tr('本次切换有效，无法保存偏好。', 'Theme changed for this session only.'),parent=self.root)
        self.rebuild()

    def change_language(self):
        if self.busy or self.root.grab_current():
            return
        try:
            core.STATE.mkdir(parents=True, exist_ok=True)
            core.safe_folder(core.STATE)
            lang.select(core.STATE, tr("en","zh"))
        except OSError as error:
            messagebox.showerror(tr("无法保存语言","Language not saved"),str(error),parent=self.root)
            return
        self.notice=self.last=""
        self.rebuild()

    def rebuild(self):
        offset=self.list.yview()[0]
        for widget in self.root.winfo_children():
            widget.destroy()
        self.build()
        if self.plan:
            self.describe()
            self.root.update_idletasks()
            self.render()
            self.list.yview_moveto(offset)
        else:
            self.folder.config(text=tr('请选择文件夹', 'Select a folder'))

    def change_size(self,event=None):
        if event is not None:
            self.text_size.set(list(self.sizes)[event.widget.current()])
        self.fit_fonts()
        try:
            core.STATE.mkdir(parents=True,exist_ok=True)
            core.safe_folder(core.STATE)
            (core.STATE/"text-size.txt").write_text(self.text_size.get(),encoding="utf8")
        except OSError:
            messagebox.showwarning(tr('字号', 'Text size'),tr('本次调整有效，无法保存字号。', 'Text size changed for this session only.'),parent=self.root)

    def fit_fonts(self,event=None):
        if event is not None and event.widget!=self.root:
            return
        width,height=self.root.winfo_width(),self.root.winfo_height()
        wanted=min(26,round(self.sizes[self.text_size.get()]*min(1.5,self.scale)))
        limit=14 if width<960 or height<620 else 17 if width<1140 else 20
        bar=min(wanted,limit)
        key=(wanted,bar)
        if key==self.layout_key:
            return
        self.layout_key=key
        self.body.config(size=-wanted)
        self.meta.config(size=-min(20,max(13,wanted-2)))
        self.badge.config(size=-min(wanted,18))
        self.controls.config(size=-bar)
        for (size,_),font in self.caption_fonts.items():
            font.config(size=-(size+bar-14))
        if hasattr(self,"header") and self.header.winfo_exists():
            self.head()
            self.show_path()
            self.render()

    def build(self):
        root=self.root
        root.title(tr('CleanDesk 1.2.0-rc.1   ·   桌面整理助手', 'CleanDesk 1.2.0-rc.1   ·   Desktop organizer'))
        palette(self.dark)
        root.configure(bg=BG)
        style=ttk.Style(root)
        style.theme_use("clam")
        for orient in ("Vertical","Horizontal"):
            style.configure(f"{orient}.TScrollbar",background=blend(MUTED,PAPER,.45),
                            troughcolor=PAPER,arrowcolor=MUTED,bordercolor=PAPER,
                            lightcolor=PAPER,darkcolor=PAPER,arrowsize=11,gripcount=0)
            style.map(f"{orient}.TScrollbar",background=[("active",MUTED),("pressed",BLUE)])
        style.configure("TCombobox",fieldbackground=PAPER,background=PAPER,foreground=INK,
                        arrowcolor=MUTED,bordercolor=LINE,lightcolor=PAPER,darkcolor=PAPER,
                        selectbackground=SOFT,selectforeground=INK,padding=4)
        style.map("TCombobox",fieldbackground=[("readonly",PAPER),("disabled",BG)],
                  foreground=[("disabled",MUTED)],bordercolor=[("focus",BLUE)],
                  arrowcolor=[("active",BLUE)])
        style.configure("Treeview",background=PAPER,fieldbackground=PAPER,foreground=INK,
                        borderwidth=0,relief="flat")
        style.configure("Treeview.Heading",background=BG,foreground=MUTED,borderwidth=0,
                        relief="flat",padding=(8,6))
        style.map("Treeview",background=[("selected",SOFT)],foreground=[("selected",INK)])
        style.map("Treeview.Heading",background=[("active",SOFT)])
        # Combobox dropdown list follows the theme too.
        for option,value in (("background",PAPER),("foreground",INK),
                             ("selectBackground",SOFT),("selectForeground",INK)):
            root.option_add(f"*TCombobox*Listbox.{option}",value)
        self.logo=tk.PhotoImage(file=str(core.APP/"icon.png"))
        root.iconphoto(True,self.logo)
        if os.name=="nt":
            try:
                root.iconbitmap(default=str(core.APP/"CleanDesk.ico"))
            except tk.TclError:
                pass
        top = self.box(root, BG)
        top.pack(fill="x")
        tk.Label(top,image=self.logo,bd=0,bg=BG).pack(side="left",padx=(27,10),pady=13)
        self.label(top,"CleanDesk",size=23,bold=True).pack(side="left")
        self.button(top,tr('设置中心', 'Settings'),self.preferences,SOFT,BLUE,8).pack(side="left",padx=(12,4))
        self.button(top,tr("English","中文"),self.change_language,BG,BLUE,6).pack(side="left")
        self.button(top,tr('选择文件夹', 'Browse'),self.pick,SOFT,BLUE).pack(side="right",padx=(5,26))
        self.button(top,tr('我的桌面', 'Desktop'),self.use_desktop).pack(side="right",padx=3)
        self.button(top,tr('示例桌面', 'Demo'),lambda:self.load(core.DEMO)).pack(side="right")
        self.button(top,tr('分类管理', 'Rules'),self.settings,BG,BLUE).pack(side="right",padx=3)
        self.line(root)

        panel = self.box(root, BG)
        panel.pack(fill="x",padx=27,pady=(18,15))
        self.folder = self.label(panel,"",size=23,bold=True)
        self.folder.pack(side="left")
        self.tag = self.label(panel,"",BLUE,12,True)
        self.tag.pack(side="left",padx=12,ipadx=9,ipady=3)
        self.button(panel,tr('刷新', 'Refresh'),self.reload,PAPER).pack(side="right")
        self.button(panel,tr('打开目录', 'Open'),self.open_dir,PAPER).pack(side="right",padx=7)
        self.button(panel,tr('查找重复', 'Duplicates'),self.find_copies,SOFT,BLUE).pack(side="right")
        selector=ttk.Combobox(panel,values=tr(list(self.sizes),["Normal","Large","XL"]),
                              state="readonly",width=tr(5,7),font=self.controls)
        selector.current(list(self.sizes).index(self.text_size.get()))
        selector.pack(side="right",padx=(5,12),ipady=2)
        selector.bind("<<ComboboxSelected>>",self.change_size)
        self.label(panel,tr('字号', 'Text'),MUTED,13).pack(side="right")
        self.path = self.label(root,"",MUTED,13)
        self.path.pack(fill="x",padx=28,pady=(0,8))
        self.path.bind("<Configure>",lambda e:self.show_path())

        strip=self.box(root,BG)
        strip.pack(fill="x",padx=27,pady=(0,12))
        self.label(strip,tr('按类勾选', 'Select by'),MUTED,13,True).pack(side="left",padx=(0,14))
        rail=self.box(strip,BG)
        rail.pack(fill="x",expand=True)
        self.groups=tk.Canvas(rail,bg=BG,highlightthickness=0,height=40,width=1,cursor="hand2")
        self.groups.pack(fill="x")
        self.slider=ttk.Scrollbar(rail,orient="horizontal",command=self.groups.xview)
        self.groups.configure(xscrollcommand=self.slider.set)
        self.groups.bind("<Button-1>",self.group_click)
        self.groups.bind("<Configure>",lambda e:self.group_bar(self.filtered()) if self.plan else None)
        foot = self.box(root,PAPER)
        foot.pack(side="bottom",fill="x")
        self.line(root,side="bottom")
        self.go = self.button(foot,tr('整理所选', 'Organize'),self.run,ACCENT,ACCENT_FG,18)
        self.go.config(state="disabled")
        self.go.pack(side="right",padx=(7,27),pady=17)
        self.back = self.button(foot,tr('撤销上次', 'Undo'),lambda:self.run(True),SOFT,BLUE,14)
        self.back.config(state="disabled")
        self.back.pack(side="right",padx=4,pady=17)
        details = self.box(foot,PAPER)
        details.pack(side="left",padx=(27,0))
        self.summary = self.label(details,"",INK,15,True)
        self.summary.pack(anchor="w")
        self.note = self.label(details,"",MUTED,12)
        self.note.pack(anchor="w",pady=(3,0))

        tools=self.box(root,BG)
        tools.pack(side="bottom",fill="x",padx=26,pady=(0,9))
        self.button(tools,tr('定时整理', 'Schedule'),self.schedule,SOFT,BLUE).pack(side="left")
        self.clock=self.label(tools,"",MUTED,13)
        self.clock.pack(side="left",padx=12)
        self.button(tools,tr('收起到托盘', 'Tray'),self.hide,PAPER,BLUE).pack(side="right")
        self.button(tools,tr('操作历史', 'History'),self.records_window,PAPER,BLUE).pack(side="right",padx=7)
        self.button(tools,tr('类型统计', 'Stats'),self.statistics,PAPER,BLUE).pack(side="right",padx=(7,0))
        self.button(tools,tr('批量重命名', 'Rename'),lambda:self.records_window(True),PAPER,BLUE).pack(side="right")
        self.task_label()
        card = tk.Frame(root,bg=PAPER,highlightbackground=LINE,highlightthickness=1)
        card.pack(fill="both",expand=True,padx=26,pady=(0,9))
        bar = self.box(card,PAPER)
        bar.pack(fill="x",padx=17,pady=6)
        self.heading = self.label(bar,tr('整理预览', 'Preview'),size=16,bold=True)
        self.heading.pack(side="left")
        self.counts = self.label(bar,"",MUTED,13)
        self.counts.pack(side="left",padx=16)
        self.bulk = self.button(bar,tr('取消全选', 'Deselect all'),self.toggle_all,PAPER,BLUE,4)
        self.bulk.pack(side="right")
        self.button(bar,tr('清空', 'Clear'),lambda:self.query.set(""),PAPER,MUTED,5).pack(side="right",padx=6)
        self.search=tk.Entry(bar,textvariable=self.query,bg=PAPER,fg=INK,selectbackground=SOFT,selectforeground=INK,insertbackground=INK,
                             width=tr(13,10),font=self.controls,relief="flat",highlightthickness=1,
                             highlightbackground=LINE,highlightcolor=BLUE)
        self.search.pack(side="right",ipady=5)
        self.search.bind("<Escape>",lambda e:self.query.set(""))
        self.label(bar,tr('搜索', 'Search'),MUTED,13).pack(side="right",padx=8)
        self.line(card)
        header = tk.Canvas(card,height=35,highlightthickness=0,bg=BG)
        header.pack(fill="x")
        self.header=header
        header.config(cursor="hand2")
        header.bind("<Configure>",self.head)
        header.bind("<Button-1>",self.sort_click)
        view = self.box(card,PAPER)
        view.pack(fill="both",expand=True)
        self.list = tk.Canvas(view,bg=PAPER,highlightthickness=0,bd=0,yscrollincrement=24)
        scrollbar = ttk.Scrollbar(view,orient="vertical",command=self.list.yview)
        self.visible=[]
        self.drawn_range=None
        def scroll_changed(first,last):
            scrollbar.set(first,last)
            if self.visible:
                self.draw_rows()
        self.list.config(yscrollcommand=scroll_changed)
        scrollbar.pack(side="right",fill="y")
        self.list.pack(fill="both",expand=True)
        self.layout_key=None
        self.fit_fonts()
        self.list.bind("<Configure>",self.render)
        self.list.bind("<Button-1>",self.click)
        self.list.bind("<Motion>",self.hover)
        self.list.bind("<Leave>",lambda e:self.list.delete("hover"))
        self.list.bind("<MouseWheel>",lambda e:self.list.yview_scroll(-int(e.delta/120)*3,"units"))
        self.list.bind("<MouseWheel>",lambda e:self.list.delete("hover"),add="+")
        for key,amount in (("<Button-4>",-3),("<Button-5>",3)):
            self.list.bind(key,lambda e,n=amount:self.list.yview_scroll(n,"units"))

    def group_click(self,event):
        if self.busy or not self.plan:
            return
        x=self.groups.canvasx(event.x)
        for a,b,name in self.chips:
            if a <= x <= b:
                names={i.name for i in self.filtered() if i.group==name and not i.problem}
                if names <= self.chosen:
                    self.chosen.difference_update(names)
                else:
                    self.chosen.update(names)
                self.notice=""
                self.render()
                break

    def group_bar(self,rows):
        c=self.groups
        c.delete("all")
        self.chips=[]
        totals={}
        for i in rows:
            if not i.problem:
                chosen,total=totals.get(i.group,(0,0))
                totals[i.group]=(chosen+int(i.name in self.chosen),total+1)
        x=0
        for name,(n,t) in totals.items():
            color=COLORS.get(name,BLUE)
            label=f"{lang.category(name)}   {n}/{t}"
            end=x+self.meta.measure(label)+43
            c.create_line(x+16,20,end-16,20,width=32,capstyle="round",fill=PAPER if n else blend(PAPER,BG,.5))
            c.create_oval(x+12,16,x+20,24,fill=color,outline="")
            c.create_text(x+28,20,text=label,anchor="w",font=self.meta,fill=INK if n else MUTED)
            self.chips.append((x,end,name))
            x=end+9
        if not totals:
            c.create_text(0,20,text=tr('暂无可选分类', 'No categories available'),anchor="w",font=self.meta,fill=MUTED)
        width=c.winfo_width()
        c.configure(scrollregion=(0,0,max(x,width),40))
        if x>width:
            if not self.slider.winfo_manager():
                self.slider.pack(fill="x")
        else:
            self.slider.pack_forget()
            c.xview_moveto(0)

    def exception(self, kind, error, tb):
        messagebox.showerror(tr('操作未完成', 'Operation incomplete'),tr('{}\n\n请刷新预览，检查文件和撤销记录。', '{}\n\nRefresh the preview and check files and undo history.').format(error),parent=self.root)

    def front(self):
        self.root.deiconify()
        self.root.lift()
        if self.tray:
            self.tray.close()
            self.tray=None

    def hide(self):
        if self.busy or self.tray:
            return
        try:
            if os.name!="nt":
                raise OSError(tr('原生托盘仅支持 Windows。', 'The system tray requires Windows.'))
            from wintray import Tray
            self.tray=Tray(self.root)
        except Exception as exc:
            messagebox.showwarning(tr('未能收起', 'Cannot minimize to tray'),tr('{}\n可用窗口右上角的最小化按钮，定时任务仍会运行。', '{}\nMinimize the window instead. Your schedule will keep running.').format(exc),parent=self.root)
            return
        self.root.withdraw()
        self.root.after(250,self.check_tray)

    def check_tray(self):
        if not self.tray:
            return
        while self.tray.events:
            cmd=self.tray.events.popleft()
            if cmd=="show" or not self.tray.add():
                self.front()
                return
        self.root.after(250,self.check_tray)

    def task_label(self):
        t=self.task
        if not t:
            text=self.last or tr('定时整理未开启', 'Off')
        else:
            minutes=max(1,int((t.next_run-time.monotonic()+59)//60))
            mode=tr('自动整理', 'Auto') if t.auto else tr('仅提醒', 'Reminder')
            text=tr('{}  ·  {}  ·  约 {} 分钟后检查', '{}  ·  {}  ·  {} min').format(mode, self.shorten(t.folder.name, 95), minutes)
            if self.last:
                text+="   "+self.last
        self.clock.config(text=self.shorten(text,210))

    def stop_task(self,note=None):
        if note is None:
            note=tr("已停止定时任务","Schedule stopped")
        if self.alarm:
            self.root.after_cancel(self.alarm)
        self.alarm=None
        self.task=None
        self.last=note
        self.task_label()

    def tick(self):
        self.alarm=None
        t=self.task
        if not t:
            return
        due=time.monotonic()>=t.next_run
        if due and not self.busy and self.root.grab_current() is None:
            self.busy=True
            try:
                n,errors=t.check()
                t.next_run=time.monotonic()+60*t.minutes
                self.last=(tr('已整理 {} 项', 'Organized {}').format(n) if t.auto else tr('可整理 {} 项', '{} ready').format(n)) if n else tr('本次无移动', 'No files moved')
                if n and t.auto and self.plan.root==t.folder:
                    self.load(t.folder,self.last)
                if errors:
                    raise OSError(tr('{} 项已移动。部分文件未能移动。\n', '{} moved. Some files could not be moved.\n').format(n)+'\n'.join(errors[:3]))
                if n and not t.auto:
                    self.front()
                    if messagebox.askyesno(tr('CleanDesk 提醒', 'CleanDesk reminder'),tr('{}\n\n有 {} 个文件可整理。打开这个文件夹的完整预览？\n本次没有移动文件。', '{}\n\n{} files are ready. Open the full preview? No files have been moved.').format(t.folder, n),parent=self.root):
                        self.load(t.folder,tr('请手动勾选要整理的文件', 'Select files to organize'))
            except Exception as error:
                self.stop_task(tr('异常已停止，请检查任务', 'Schedule stopped after an error'))
                self.front()
                messagebox.showwarning(tr('定时任务已停止', 'Schedule stopped'),str(error),parent=self.root)
            finally:
                self.busy=False
        if self.task:
            self.task_label()
            self.alarm=self.root.after(1000 if due else 5000,self.tick)

    def schedule(self):
        if not self.plan or self.busy:
            return
        win=tk.Toplevel(self.root)
        win.title(tr('CleanDesk   ·   定时整理', 'CleanDesk   ·   Schedule'))
        win.transient(self.root)
        win.configure(bg=BG)
        win.grab_set()
        win.resizable(False,False)
        t=self.task
        path=self.plan.root
        self.label(win,tr('定时整理', 'Schedule'),size=22,bold=True).pack(anchor="w",padx=24,pady=(20,6))
        def line(text,color=MUTED):
            label=self.label(win,text,color,13)
            label.configure(wraplength=514,justify="left")
            label.pack(anchor="w",padx=24,pady=4)
        if t:
            line(tr('运行中   ·   {}   ·   每 {} 分钟\n{}', 'Running   ·   {}   ·   Every {} min\n{}').format(tr('自动整理', 'Auto') if t.auto else tr('仅提醒', 'Reminder'), t.minutes, t.folder),BLUE)
        line(tr('本次设置的目标文件夹', 'Target folder'),MUTED)
        line(str(path),INK)
        card=self.box(win,PAPER)
        card.pack(fill="x",padx=24,pady=12)
        minutes=tk.IntVar(win,value=t.minutes if t else 30)
        auto=tk.BooleanVar(win,value=t.auto if t and t.folder==path else False)
        def options(title,var,choices):
            row=self.box(card,PAPER)
            row.pack(fill="x",padx=13,pady=10)
            self.label(row,title,INK,14,True).pack(side="left",padx=(0,12))
            for value,text in choices:
                tk.Radiobutton(row,text=text,value=value,variable=var,indicatoron=True,
                               font=self.small,padx=5,pady=7,bg=PAPER,fg=INK,selectcolor=SOFT,
                               activebackground=SOFT,activeforeground=INK,highlightthickness=0,
                               relief="flat",bd=0,cursor="hand2").pack(side="left",padx=3)
        options(tr('检查间隔', 'Interval'),minutes,[(m,tr('{} 分钟', '{}m').format(m)) for m in (1,5,15,30,60,120)])
        options(tr('处理方式', 'Mode'),auto,[(False,tr('只提醒我', 'Remind me')),(True,tr('自动整理', 'Auto-organize'))])
        line(tr('自动整理会移动此目录第一层所有符合分类规则的文件，包含未勾选和后来新增的文件。最近 2 分钟修改的文件暂时跳过。', 'Auto-organize moves all eligible top-level files, including unchecked and new files. Files modified in the last two minutes are skipped.'))
        line(tr('切换预览不会更换任务目录。仅本次运行有效，退出程序或保存新规则会停止任务。', 'Changing the preview will not change this folder. Quitting or saving rules stops the schedule.'))
        line(tr('收起到托盘后点击图标即可恢复。定时任务不会自动查重。', 'Click the tray icon to restore the window. Scheduled runs do not scan for duplicates.'))
        footer=self.box(win,PAPER)
        footer.pack(fill="x",pady=(15,0))
        def enable():
            if auto.get() and not messagebox.askokcancel(tr('允许定时移动文件？', 'Allow scheduled moves?'),
                    tr('{}\n\n每 {} 分钟自动整理所有符合条件的文件，包括未勾选的文件。将按批次记录撤销。', '{}\n\nEvery {} minutes, move all eligible files, including unchecked files? Each batch can be undone.').format(path, minutes.get()),parent=win,default="cancel"):
                return
            self.stop_task("")
            self.task=Task(self.plan,minutes.get(),auto.get())
            win.destroy()
            self.tick()
        def stop():
            self.stop_task()
            win.destroy()
        if t:
            self.button(footer,tr('停止任务', 'Stop'),stop,SOFT,BLUE).pack(side="left",padx=18)
        self.button(footer,tr('替换当前任务', 'Replace schedule') if t else tr('开启任务', 'Start'),enable,ACCENT,ACCENT_FG).pack(side="right",padx=18,pady=14)
        self.button(footer,tr('取消', 'Cancel'),win.destroy).pack(side="right")
        win.bind("<Escape>",lambda e:win.destroy())
        return win

    def close(self):
        if not self.busy:
            self.stop_task()
            if self.tray:
                self.tray.close()
            if self.drop:
                self.drop.close()
            self.root.destroy()

    @staticmethod
    def box(parent, bg):
        return tk.Frame(parent,bg=bg)

    @staticmethod
    def line(parent,side="top"):
        tk.Frame(parent,bg=LINE,height=1).pack(fill="x",side=side)

    def label(self,parent,text,fg=None,size=14,bold=False):
        style=(FONT,-size,"bold" if bold else "normal")
        if parent.winfo_toplevel()==self.root:
            key=(size,bold)
            if key not in self.caption_fonts:
                self.caption_fonts[key]=Font(family=FONT,size=-size,weight=style[2])
            style=self.caption_fonts[key]
        fg=fg or INK
        return tk.Label(parent,text=text,bg=parent["bg"],fg=fg,anchor="w",padx=0,pady=0,
                        font=style)

    def button(self,parent,text,fn,bg=None,fg=None,pad=12):
        bg,fg=bg or PAPER,fg or INK
        # Fluent states: hover lifts toward the accent/ink, press goes deeper.
        if bg==ACCENT:
            hover,press=blend(ACCENT,"#FFFFFF",.88),blend(ACCENT,"#000000",.82)
        elif bg==SOFT:
            hover,press=blend(SOFT,BLUE,.82),blend(SOFT,BLUE,.68)
        else:
            hover,press=blend(bg,INK,.94),blend(bg,INK,.88)
        stroke=blend(ACCENT,"#000000",.75) if bg==ACCENT else LINE
        b=tk.Button(parent,text=text,command=fn,bg=bg,fg=fg,bd=0,
                    highlightthickness=1,highlightbackground=stroke,highlightcolor=BLUE,
                    activebackground=press,activeforeground=fg,disabledforeground=MUTED,
                    relief="flat",font=self.controls if parent.winfo_toplevel()==self.root else self.bold,cursor="hand2",padx=pad,pady=7)
        def paint(color):
            if b["state"]!="disabled":
                b.config(bg=color)
        b.bind("<Enter>",lambda e:paint(hover))
        b.bind("<Leave>",lambda e:paint(bg))
        b.bind("<ButtonPress-1>",lambda e:paint(press))
        b.bind("<ButtonRelease-1>",lambda e:paint(hover))
        return b

    def shorten(self,text,width,tail=False,font=None):
        font=font or self.font
        if font.measure(text)<=width:
            return text
        lo,hi=0,len(text)
        while hi-lo>1:
            middle=(lo+hi)//2
            part=text[-middle:] if tail else text[:middle]
            if font.measure(part+"…")<=width:
                lo=middle
            else:
                hi=middle
        if tail:
            return "…"+(text[-lo:] if lo else "")
        return text[:lo]+"…"

    def show_path(self):
        if self.plan:
            if self.plan.root == core.DEMO:
                self.path.config(text=tr('这里是练习目录。可拖入同一目录下的文件或一个文件夹，确认后才会移动。', 'Try the demo first. Drop files from one folder or a single folder to preview them.'))
            else:
                self.path.config(text=self.shorten(str(self.plan.root),max(240,self.path.winfo_width()),True,self.controls))

    def load(self,folder,notice=""):
        try:
            plan=core.scan(folder)
            recent=core.history(plan)
        except (OSError,core.sqlite3.Error) as e:
            messagebox.showerror(tr('无法打开', 'Could not open folder'),str(e),parent=self.root)
            return
        self.query.set("")
        self.plan,self.recent=plan,recent
        self.describe()
        self.groups.xview_moveto(0)
        self.chosen=set() if notice else {i.name for i in plan.items if not i.problem}
        self.show_path()
        self.notice=notice
        self.list.yview_moveto(0)
        self.render()
        return True

    def describe(self):
        plan=self.plan
        demo=plan.root==core.DEMO
        self.folder.config(text=self.shorten(tr(plan.root.name,"Demo") if demo else plan.root.name,174,font=self.caption_fonts[(23,True)]))
        self.tag.config(text=tr('练习模式', 'Practice') if demo else tr('实际文件夹', 'Live files'),anchor="center",
                        bg=("#18483E" if demo else "#503A22") if self.dark else ("#DDF5E9" if demo else "#FFF0D7"),
                        fg=("#80E7C2" if demo else "#FFCB88") if self.dark else ("#116B53" if demo else "#8B5105"))
        self.show_path()

    def reload(self):
        if self.plan and not self.busy:
            query,selected=self.query.get(),self.chosen.copy()
            self.load(self.plan.root)
            self.query.set(query)
            self.chosen.intersection_update(selected)
            self.render()

    def open_dir(self):
        if not self.plan:
            return
        if os.name=="nt":
            os.startfile(str(self.plan.root))
        else:
            subprocess.Popen(["xdg-open",str(self.plan.root)])

    def use_desktop(self):
        self.load(desktop())

    def pick(self):
        self.busy=True
        try:
            path=filedialog.askdirectory(parent=self.root,title=tr('选择需要预览的文件夹', 'Select a folder to preview'),mustexist=True)
        finally:
            self.busy=False
        if path:
            self.load(Path(path))

    def toggle_all(self):
        if self.plan and not self.busy:
            names={i.name for i in self.filtered() if not i.problem}
            self.chosen=set() if self.chosen==names else names
            self.notice=""
            self.render()

    def at(self,y):
        index=int(self.list.canvasy(y)//48)
        if self.plan and 0<=index<len(self.visible):
            return self.visible[index]

    @staticmethod
    def rounded(canvas,x1,y1,x2,y2,radius,**kw):
        points=[x1+radius,y1,x2-radius,y1,x2,y1,x2,y1+radius,x2,y2-radius,x2,y2,
                x2-radius,y2,x1+radius,y2,x1,y2,x1,y2-radius,x1,y1+radius,x1,y1]
        return canvas.create_polygon(points,smooth=True,**kw)

    def hover(self,e):
        item=self.at(e.y)
        self.list.config(cursor="hand2" if item and not item.problem else "")
        self.list.delete("hover")
        if item:
            y=int(self.list.canvasy(e.y)//48)*48
            self.rounded(self.list,6,y+3,self.list.winfo_width()-6,y+45,6,
                         fill=blend(SOFT,PAPER,.55),outline="",tags="hover")
            self.list.tag_lower("hover")

    def click(self,e):
        item=self.at(e.y)
        if item and not item.problem and not self.busy:
            self.chosen.symmetric_difference_update([item.name])
            self.notice=""
            self.render()

    def sort_click(self,e):
        if self.busy or not self.plan:
            return
        w=self.header.winfo_width()
        col=0 if e.x<w-378 else 1 if e.x<w-268 else 2
        self.descending=not self.descending if self.sort_by==col else col==1
        self.sort_by=col
        self.head()
        self.list.yview_moveto(0)
        self.render()

    def head(self,e=None):
        c=self.header
        w=c.winfo_width()
        c.delete("all")
        for index,(x,title) in enumerate([(58,tr('文件名', 'File name')),(w-364,tr('大小', 'Size')),(w-235,tr('归档至', 'Destination'))]):
            active=index==self.sort_by
            mark=("  ↓" if self.descending else "  ↑") if active else "  ↕"
            c.create_text(x,17,text=title+mark,font=self.meta,anchor="w",fill=BLUE if active else MUTED)

    def render(self,event=None):
        if not self.plan:
            return
        rows=self.visible=self.filtered()
        self.group_bar(rows)
        valid=sum(not i.problem for i in rows)
        count=len(self.chosen)
        size=sum(i.signature[2] for i in rows if i.name in self.chosen)
        self.bulk.config(text=tr('取消全选', 'Deselect all') if count==valid and count else tr('全选', 'Select all'),
                         state="normal" if valid else "disabled")
        self.go.config(text=tr('整理所选  ( {} )', 'Organize ({})').format(count),state="normal" if count else "disabled",
                       bg=ACCENT if count else LINE)
        self.back.config(state="normal" if self.recent else "disabled")
        self.counts.config(text=tr('可整理 {} 项     已跳过 {} 项', '{} ready   ·   {} skipped').format(valid, self.plan.ignored + len(rows) - valid))
        if self.query.get().strip():
            self.counts.config(text=tr('匹配 {} 项', '{} matches').format(len(rows)))
        self.summary.config(text=self.notice or tr('已选 {} 个文件   ·   {}', '{} selected   ·   {}').format(count, display_size(size)))
        self.note.config(text=tr("仅整理当前层，跳过快捷方式和同名文件。","Top level only. Shortcuts and conflicts skipped."))
        c=self.list
        w,h=c.winfo_width(),c.winfo_height()
        c.delete("all")
        c.config(scrollregion=(0,0,w,max(h,48*len(rows))))
        if not rows:
            c.create_text(w//2,h//2-20,text=tr('没有匹配的文件', 'No matching files') if self.query.get().strip() else tr('当前没有待整理的文件', 'No files to organize'),fill=INK,font=(FONT,-18,"bold"))
            hint=tr('点击「撤销上次」可把文件移回原位。', 'Use Undo to restore the last batch.') if self.recent else tr('可换个文件夹，或添加图片、文档等文件后刷新。', 'Choose another folder or add files and refresh.')
            if self.query.get().strip():
                hint=tr('清空搜索框查看全部文件。', 'Clear search to see all files.')
            c.create_text(w//2,h//2+17,text=hint,font=self.body,fill=MUTED)
        self.drawn_range=None
        if rows:
            self.draw_rows()

    def draw_rows(self):
        # Keep a small buffer above and below the viewport, even on large desktops.
        c=self.list
        w,h=c.winfo_width(),c.winfo_height()
        start=max(0,int(c.canvasy(0)//48)-2)
        end=min(len(self.visible),int(c.canvasy(h)//48)+3)
        if self.drawn_range==(start,end,w):
            return
        self.drawn_range=(start,end,w)
        c.delete("all")
        for n in range(start,end):
            item=self.visible[n]
            y=24+n*48
            selected=item.name in self.chosen
            color=COLORS.get(item.group,BLUE)
            if selected:
                self.rounded(c,6,y-21,w-6,y+21,6,fill=blend(SOFT,PAPER,.45),outline="")
            c.create_line(16,y+23,w-16,y+23,fill=LINE)
            self.rounded(c,20,y-8,36,y+8,4,outline=BLUE if selected else MUTED,
                         fill=BLUE if selected else PAPER,width=1)
            if selected:
                c.create_line(23,y,27,y+4,33,y-4,fill=PAPER,width=2,capstyle="round",joinstyle="round")
            c.create_polygon(58,y-10,70,y-10,75,y-5,75,y+10,58,y+10,fill=color)
            c.create_polygon(69,y-10,69,y-4,75,y-4,fill=PAPER)
            c.create_line(61,y+1,71,y+1,fill=PAPER)
            c.create_line(61,y+5,68,y+5,fill=PAPER)
            def put(x,s,fg=MUTED,font=self.body):
                c.create_text(x,y,text=s,fill=fg,font=font,anchor="w")
            put(87,self.shorten(item.name,max(60,w-475),font=self.body),INK if selected else MUTED)
            put(w-364,display_size(item.signature[2]),font=self.meta)
            put(w-262,"→",MUTED,self.badge)
            if item.problem:
                put(w-235,{"同名，跳过":tr("同名，跳过","Conflict"),"目录不可用":tr("目录不可用","Unavailable")}.get(item.problem,item.problem),"#FFB581" if self.dark else "#9F510D")
            else:
                x=w-235
                display=lang.category(item.group)
                if display!=item.group:
                    display+=" · "+item.group
                name=self.shorten(display,max(40,w-x-29),font=self.badge)
                width=self.badge.measure(name)+18
                tint="#"+"".join(f"{round(a*.13+b*.87)//257:02x}" for a,b in zip(c.winfo_rgb(color),c.winfo_rgb(PAPER)))
                self.rounded(c,x,y-12,x+width,y+12,6,fill=tint,outline="")
                put(x+9,name,color,self.badge)

    def settings(self):
        if self.busy:
            return
        win=tk.Toplevel(self.root)
        win.title(tr('CleanDesk   ·   分类管理', 'CleanDesk   ·   Rules'))
        win.transient(self.root)
        win.configure(bg=BG)
        win.geometry(f"{min(760,win.winfo_screenwidth()-40)}x{min(580,win.winfo_screenheight()-90)}")
        win.minsize(600,410)
        win.grab_set()
        self.label(win,tr('分类管理', 'Rules'),size=23,bold=True).pack(anchor="w",padx=24,pady=(18,5))
        self.label(win,tr('直接修改分类名或后缀，多个后缀用空格或逗号分隔。保存只影响后续整理。', 'Folder names are literal. Separate extensions with commas or spaces. Saving affects future moves.'),MUTED,13).pack(anchor="w",padx=24)
        footer=self.box(win,PAPER)
        footer.pack(side="bottom",fill="x")
        area=self.box(win,BG)
        area.pack(fill="both",expand=True,padx=24,pady=15)
        title=self.box(area,BG)
        title.pack(fill="x",pady=(0,6))
        self.label(title,tr('分类文件夹', 'Folder name'),MUTED,13,True).place(x=10,y=8)
        self.label(title,tr("扩展名","Extensions"),MUTED,13,True).place(x=tr(197,300),y=8)
        self.button(title,tr('＋ 新增分类', '+ Add rule'),lambda:add("",(),True),SOFT,BLUE).pack(side="right")
        canvas=tk.Canvas(area,bg=PAPER,highlightthickness=0)
        scroll=ttk.Scrollbar(area,orient="vertical",command=canvas.yview)
        scroll.pack(side="right",fill="y")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(fill="both",expand=True)
        table=self.box(canvas,PAPER)
        item=canvas.create_window(0,0,window=table,anchor="nw")
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(item,width=e.width))
        table.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        win.bind("<MouseWheel>",lambda e:canvas.yview_scroll(-int(e.delta/120),"units"))
        rows=[]

        def add(name,exts,focus=False):
            line=self.box(table,PAPER)
            line.pack(fill="x",padx=10,pady=7)
            def field(value):
                entry=tk.Entry(line,font=self.font,fg=INK,insertbackground=INK,relief="flat",bg=BG,selectbackground=SOFT,selectforeground=INK,
                               highlightthickness=1,highlightbackground=LINE,highlightcolor=BLUE)
                entry.insert(0,value)
                return entry
            key=field(name)
            key.place(x=0,y=0,width=170,relheight=1)
            if lang.category(name)!=name:
                hint=self.label(line,lang.category(name),MUTED,12)
                hint.place(x=177,y=0,width=110,relheight=1)
                key.bind("<KeyRelease>",lambda e:hint.config(text=lang.CATEGORIES.get(key.get(),"")))
            value=field(" ".join(exts))
            row=(line,key,value)
            rows.append(row)
            def remove():
                rows.remove(row)
                line.destroy()
            self.button(line,tr('移除', 'Remove'),remove,PAPER,"#FF9BA8" if self.dark else "#AA3D4D",6).pack(side="right")
            value.pack(side="left",padx=(tr(187,290),6),fill="both",expand=True)
            if focus:
                win.update_idletasks()
                canvas.yview_moveto(1)
                key.focus_set()

        def populate(mapping):
            for line,_,_ in rows:
                line.destroy()
            rows.clear()
            for name,extensions in mapping.items():
                add(name,extensions)
            canvas.yview_moveto(0)

        bar=self.box(win,BG)
        bar.pack(before=area,fill="x",padx=24,pady=(10,0))
        self.label(bar,tr('分类模板', 'Template'),MUTED,14,True).pack(side="left")
        chosen=tk.StringVar(win,tr('当前规则', 'Current rules'))
        selector=ttk.Combobox(bar,textvariable=chosen,state="readonly",width=15,font=self.font)
        selector.pack(side="left",padx=10)
        use_words=tk.BooleanVar(win,bool(core.KEYWORDS))
        words=dict(core.KEYWORDS)
        template_ids={}
        def refresh_choices(builtin_only=False):
            template_ids.clear()
            template_ids[tr("当前规则","Current rules")]=None
            items=({"name":k,"builtin":True} for k in templates.PRESETS) if builtin_only else templates.list_templates()
            for item in items:
                key=item["name"]
                label=tr(key,lang.TEMPLATES[key]) if item["builtin"] else key
                while label in template_ids:
                    label+=" *"
                template_ids[label]=key
            selector["values"]=list(template_ids)
        def choose(event=None):
            nonlocal words
            try:
                name=template_ids[chosen.get()]
                if name is None:
                    rules,words=core.RULES,dict(core.KEYWORDS)
                else:
                    rules=templates.preview(name)
                    words=templates.lookup(name)["keywords"]
                populate(rules)
                use_words.set(bool(words))
            except (ValueError,OSError) as exc:
                messagebox.showerror(tr('模板不可用', 'Template unavailable'),str(exc),parent=win)
        def draft():
            items=[(k.get(),v.get()) for _,k,v in rows]
            keys=templates.clean_keywords(words if use_words.get() else {},core.validate(items))
            return items,keys
        def store():
            name=simpledialog.askstring(tr('另存模板', 'Save as template'),tr('输入新模板名称', 'New template name'),parent=win)
            if not name:
                return
            try:
                name=name.strip()
                if name in template_ids or name in template_ids.values():
                    raise ValueError(tr('已有同名模板，请换个名称。', 'Name already in use. Choose another.'))
                items,keys=draft()
                templates.save_template(name,items,keywords=keys,fill_defaults=False)
                refresh_choices()
                chosen.set(name)
            except (OSError,ValueError) as exc:
                messagebox.showerror(tr('未保存模板', 'Could not save template'),str(exc),parent=win)
        try:
            refresh_choices()
        except (OSError,ValueError) as exc:
            refresh_choices(True)
            messagebox.showwarning(tr('自定义模板不可用', 'Custom templates unavailable'),str(exc),parent=win)
        selector.bind("<<ComboboxSelected>>",choose)
        tk.Checkbutton(bar,text=tr('文件名关键词优先', 'Prefer name keywords'),variable=use_words,bg=BG,fg=INK,
                       selectcolor=PAPER,activebackground=BG,activeforeground=INK,
                       font=self.small).pack(side="left")
        self.button(bar,tr('另存模板', 'Save as template'),store,SOFT,BLUE).pack(side="right")
        def reset():
            chosen.set(tr("日常","Everyday"))
            choose()
        def save():
            try:
                items,keys=draft()
                core.save_rules(items,keys)
                if self.task:
                    self.stop_task(tr('分类已更新，定时任务已停止', 'Rules updated. Schedule stopped.'))
            except (ValueError,OSError) as error:
                messagebox.showerror(tr('暂未保存', 'Could not save'),str(error),parent=win)
                return
            win.destroy()
            if self.plan:
                self.chosen.clear()
                self.render()
                self.load(self.plan.root,tr('规则已保存，请重新勾选文件', 'Rules saved. Select files again.'))

        populate(core.RULES)
        self.button(footer,tr('恢复默认', 'Reset'),reset,PAPER,MUTED).pack(side="left",padx=12,pady=13)
        self.button(footer,tr('保存并预览', 'Save and preview'),save,ACCENT,ACCENT_FG).pack(side="right",padx=(4,22))
        self.button(footer,tr('取消', 'Cancel'),win.destroy).pack(side="right")
        win.bind("<Escape>",lambda e:win.destroy())
        return win

    def find_copies(self):
        from threading import Thread, Event
        from queue import Queue
        if self.busy or not self.plan:
            return
        folder=self.plan.root
        win=tk.Toplevel(self.root)
        win.title(tr('CleanDesk   ·   重复文件', 'CleanDesk   ·   Duplicates'))
        win.configure(bg=BG)
        win.geometry(f"{min(800,win.winfo_screenwidth()-48)}x{min(565,win.winfo_screenheight()-100)}")
        win.transient(self.root)
        win.grab_set()
        self.label(win,tr('重复文件', 'Duplicates'),size=22,bold=True).pack(anchor="w",padx=22,pady=(17,4))
        self.label(win,self.shorten(str(folder),670,True),MUTED,13).pack(anchor="w",padx=22)
        status=self.label(win,tr('正在核对当前层已分类的非空文件…', 'Comparing nonempty files in this folder…'),BLUE,14,True)
        status.pack(anchor="w",padx=22,pady=12)
        bottom=self.box(win,PAPER)
        bottom.pack(side="bottom",fill="x")
        self.label(win,tr('点击文件行切换保留或暂存。每组至少留一份。暂存不会释放磁盘空间。', 'Click a row to keep or stage a copy. Keep at least one per group. Staging does not free space.'),MUTED,13).pack(side="bottom",anchor="w",padx=22,pady=12)
        frame=self.box(win,PAPER)
        frame.pack(fill="both",expand=True,padx=22)
        style=ttk.Style(win)
        style.configure("Dup.Treeview",font=self.font,background=PAPER,fieldbackground=PAPER,
                        foreground=INK,rowheight=36,borderwidth=0)
        style.configure("Dup.Treeview.Heading",font=self.bold,foreground=MUTED,background=BG,borderwidth=0,relief="flat",padding=(8,6))
        style.map("Dup.Treeview",background=[("selected",SOFT)],foreground=[("selected",INK)])
        tree=ttk.Treeview(frame,columns=("group","name","size","move"),show="headings",
                          selectmode="none",style="Dup.Treeview")
        for col,title,width in [("group",tr('组别', 'Group'),75),("name",tr('文件名', 'File name'),390),("size",tr('大小', 'Size'),105),("move",tr('处理方式', 'Action'),118)]:
            tree.heading(col,text=title,anchor="w")
            tree.column(col,width=width,stretch=col=="name",anchor="w")
        sy=ttk.Scrollbar(frame,command=tree.yview)
        sx=ttk.Scrollbar(frame,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        sx.pack(side="bottom",fill="x")
        sy.pack(side="right",fill="y")
        tree.pack(fill="both",expand=True)
        tree.tag_configure("keep",foreground=COLORS["表格"])
        tree.tag_configure("move",foreground=INK)
        chosen=set()
        indexes={}
        groups=[]
        stop=Event()
        q=Queue()
        plan=None
        moving=False

        def close():
            if not moving:
                stop.set()
                win.destroy()

        def update():
            size=0
            for key,(number,item) in indexes.items():
                move=item.name in chosen
                if move:
                    size+=item.signature[2]
                tree.item(key,values=(f"  {number}",item.name,display_size(item.signature[2]),
                                      tr('移至暂存', 'Stage') if move else tr('保留原位', 'Keep')),tags=("move" if move else "keep",))
            status.config(text=tr('发现 {} 组重复文件    ·    已选 {} 份副本    ·    {}', '{} groups   ·   {} copies selected   ·   {}').format(len(groups), len(chosen), display_size(size)))
            action.config(state="normal" if chosen else "disabled")

        def click(e):
            key=tree.identify_row(e.y)
            if moving or key not in indexes or tree.identify_region(e.x,e.y)!="cell":
                return
            number,item=indexes[key]
            if item.name in chosen:
                chosen.remove(item.name)
            elif all(i.name in chosen or i==item for i in groups[number-1]):
                messagebox.showinfo(tr('保留一份', 'Keep one copy'),tr('请先点击同组另一份副本，将它改为保留原位。', 'Choose another copy to keep first.'),parent=win)
                return
            else:
                chosen.add(item.name)
            update()

        def work(fn):
            def job():
                try:
                    q.put(fn())
                except Exception as err:
                    q.put(err)
            Thread(target=job,daemon=True).start()
            win.after(70,poll)

        def scan_folder():
            p=core.scan(folder)
            return p,core.duplicates(p,stop)

        def poll():
            nonlocal plan,groups,moving
            if q.empty():
                win.after(70,poll)
                return
            result=q.get()
            if isinstance(result,Exception):
                messagebox.showerror(tr('操作中断', 'Operation interrupted'),str(result),parent=win)
                win.destroy()
                if moving:
                    self.load(folder,tr('请检查文件和撤销记录', 'Check files and undo history'))
                return
            if moving:
                total,errors=result
                win.destroy()
                self.load(folder,tr('已暂存 {} 份副本，可撤销', 'Staged {} copies. Undo is available.').format(total))
                if errors:
                    messagebox.showwarning(tr('部分副本未移动', 'Some copies were not moved'),"\n".join(errors[:5]),parent=self.root)
                return
            plan,(groups,errors)=result
            width=390
            for n,group in enumerate(groups,1):
                for i,item in enumerate(group):
                    width=max(width,self.font.measure(item.name)+24)
                    key=tree.insert("","end")
                    indexes[key]=(n,item)
                    if i:
                        chosen.add(item.name)
            tree.column("name",width=width,minwidth=width)
            update()
            if not groups:
                status.config(text=tr('当前扫描范围内未发现重复文件', 'No duplicates found'))
            if errors:
                messagebox.showwarning(tr('部分文件未能核对', 'Some files could not be checked'),"\n".join(errors[:5]),parent=win)

        def apply():
            nonlocal moving
            if not chosen or moving:
                return
            target=folder/core.BOX/core.STAGING
            if not messagebox.askokcancel(tr('确认移动副本', 'Stage copies'),tr('将 {} 份副本移到下列位置？\n\n{}\n\n可在主窗口撤销。暂存不释放空间。', 'Move {} copies to this folder?\n\n{}\n\nYou can undo this. Staging does not free space.').format(len(chosen), target),parent=win,default="cancel"):
                return
            moving=True
            action.config(state="disabled")
            cancel.config(state="disabled")
            status.config(text=tr('正在重新核对内容并暂存，请稍候…', 'Checking contents again and staging copies…'))
            work(lambda:core.stage(plan,groups,chosen))

        tree.bind("<Button-1>",click)
        action=self.button(bottom,tr('暂存所选副本', 'Stage selected'),apply,ACCENT,ACCENT_FG)
        action.config(state="disabled")
        action.pack(side="right",padx=(8,22),pady=12)
        cancel=self.button(bottom,tr('关闭', 'Close'),close)
        cancel.pack(side="right")
        win.protocol("WM_DELETE_WINDOW",close)
        win.bind("<Escape>",lambda e:close())
        work(scan_folder)
        return win

    def filtered(self):
        if not self.plan:
            return []
        query=self.query.get().strip().casefold()
        rows=[i for i in self.plan.items if query in i.name.casefold()]
        if self.sort_by is not None:
            keys=(lambda i:i.name.casefold(),lambda i:i.signature[2],lambda i:i.group.casefold())
            rows.sort(key=keys[self.sort_by], reverse=self.descending)
        return rows

    def search_changed(self,*args):
        if self.plan:
            self.chosen.intersection_update(i.name for i in self.filtered())
            self.notice=""
            self.list.yview_moveto(0)
            self.groups.xview_moveto(0)
            self.render()

    def focus_search(self,event):
        self.search.focus_set()
        self.search.select_range(0,"end")
        return "break"

    def records_window(self,rename=False):
        if self.busy or not self.plan:
            return
        selected=self.chosen.copy()
        ordered=core.Plan(self.plan.root,self.plan.identity,self.filtered(),self.plan.ignored)
        if rename and not selected:
            messagebox.showinfo(tr('批量重命名', 'Rename'),tr('请先勾选文件。', 'Select files first.'),parent=self.root)
            return
        logs=[] if rename else core.activity(self.plan)
        title=tr('批量重命名', 'Rename') if rename else tr('操作历史', 'History')
        win=tk.Toplevel(self.root)
        win.title("CleanDesk   ·   "+title)
        win.transient(self.root)
        win.configure(bg=BG)
        win.geometry(f"{min(920,win.winfo_screenwidth()-50)}x{min(555,win.winfo_screenheight()-96)}")
        win.grab_set()
        self.label(win,title,size=21,bold=True).pack(anchor="w",padx=22,pady=(18,5))
        self.label(win,self.shorten(str(self.plan.root),650,True),MUTED,13).pack(anchor="w",padx=22)
        fields=self.box(win,BG)
        fields.pack(fill="x",padx=22,pady=10)
        footer=self.box(win,PAPER)
        footer.pack(side="bottom",fill="x")
        status=self.label(win,"",BLUE,13)
        status.pack(side="bottom",anchor="w",padx=22,pady=12)
        view=self.box(win,PAPER)
        view.pack(fill="both",expand=True,padx=22)
        style=ttk.Style(win)
        style.configure("Log.Treeview",font=self.small,background=PAPER,fieldbackground=PAPER,
                        foreground=INK,rowheight=33,borderwidth=0)
        style.configure("Log.Treeview.Heading",font=self.bold,foreground=MUTED,background=BG,borderwidth=0,relief="flat",padding=(8,6))
        style.map("Log.Treeview",background=[("selected",SOFT)],foreground=[("selected",INK)])
        columns=(tr('原文件名', 'Original name'),tr('新文件名', 'New name')) if rename else (tr('操作时间', 'Time'),tr('操作', 'Action'),tr('原位置', 'From'),tr('新位置', 'To'))
        tree=ttk.Treeview(view,columns=columns,show="headings",style="Log.Treeview")
        for name,width in zip(columns,[360,360] if rename else [167,100,205,335]):
            tree.heading(name,text=name,anchor="w")
            tree.column(name,width=width,anchor="w",minwidth=width)
        sy=ttk.Scrollbar(view,command=tree.yview)
        sx=ttk.Scrollbar(view,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        sx.pack(side="bottom",fill="x")
        sy.pack(side="right",fill="y")
        tree.pack(fill="both",expand=True)
        win.bind("<Escape>",lambda e:win.destroy())

        def fill(rows):
            tree.delete(*tree.get_children())
            for row in rows:
                tree.insert("","end",values=row)
            for index,name in enumerate(columns):
                if rows:
                    width=max(self.small.measure(row[index]) for row in rows)+22
                    tree.column(name,minwidth=max(width,tree.column(name,"minwidth")))

        if not rename:
            fill([(date,lang.action_name(action),src,dst) for date,action,src,dst in logs])
            status.config(text=tr('当前目录最近 {} 条记录（最多 500 条） · 从 0.7 版开始记录，按文件列出。', 'Showing the latest {} operations for this folder (up to 500).').format(len(logs)))
            self.button(footer,tr('关闭', 'Close'),win.destroy,ACCENT,ACCENT_FG).pack(side="right",padx=22,pady=12)
            def undo_last():
                win.destroy()
                self.run(True)
            if self.recent:
                self.button(footer,tr('撤销最近一批', 'Undo last batch'),undo_last,SOFT,BLUE).pack(side="right")
            return win

        prefix=tk.StringVar(win,tr('资料', 'File'))
        start=tk.StringVar(win,"1")
        for text,var,width in [(tr('前缀', 'Prefix'),prefix,23),(tr('起始号', 'Start at'),start,8)]:
            self.label(fields,text,MUTED,13).pack(side="left")
            box=tk.Entry(fields,textvariable=var,width=width,font=self.font,bg=PAPER,fg=INK,selectbackground=SOFT,selectforeground=INK,
                         insertbackground=INK,relief="flat",highlightthickness=1,
                         highlightbackground=LINE,highlightcolor=BLUE)
            box.pack(side="left",padx=(8,18),ipady=6)
        self.label(fields,tr('保留扩展名，按预览顺序编号', 'Keep extensions and use preview order'),MUTED,13).pack(side="left")
        preview={}
        def apply():
            if not preview or not messagebox.askokcancel(tr('确认重命名', 'Confirm rename'),
                    tr('按预览修改 {} 个文件名？\n文件位置不变，可按批撤销。', 'Rename {} files as shown?\nFiles stay in place. You can undo this batch.').format(action_count()),
                    parent=win,default="cancel"):
                return
            try:
                total,errors=core.rename_selected(ordered,selected,prefix.get(),int(start.get()),preview)
            except (ValueError,OSError) as err:
                messagebox.showwarning(tr('请重新检查', 'Check the preview'),str(err),parent=win)
                refresh()
                return
            win.destroy()
            if self.task and self.task.folder==self.plan.root:
                self.stop_task(tr('重命名后已停止定时任务', 'Schedule stopped after renaming'))
            self.load(self.plan.root,tr('已重命名 {} 个文件', 'Renamed {} files').format(total))
            if errors:
                messagebox.showwarning(tr('部分文件未更名', 'Some files could not be renamed'),"\n".join(errors[:5]),parent=self.root)
        def action_count():
            return sum(k.casefold()!=v.casefold() for k,v in preview.items())
        def refresh(*args):
            nonlocal preview
            preview={}
            try:
                if not start.get().isdecimal() or len(start.get())>6:
                    raise ValueError(tr('起始号请输入 1–6 位数字。', 'Enter a starting number with 1–6 digits.'))
                preview=core.propose(ordered,selected,prefix.get(),int(start.get()))
                status.config(text=tr('将重命名 {} 项  ·  同名项保持原样', '{} to rename   ·   Unchanged names skipped').format(action_count()),fg=BLUE)
            except (ValueError,OSError) as err:
                status.config(text=self.shorten(str(err),650),fg=COLORS["演示"])
            fill(list(preview.items()))
            go.config(state="normal" if action_count() else "disabled")
        go=self.button(footer,tr('确认重命名', 'Rename'),apply,ACCENT,ACCENT_FG)
        go.pack(side="right",padx=22,pady=12)
        self.button(footer,tr('取消', 'Cancel'),win.destroy).pack(side="right")
        prefix.trace_add("write",refresh)
        start.trace_add("write",refresh)
        refresh()
        return win

    def run(self,revert=False):
        if self.busy or not self.plan:
            return
        count=len(self.recent) if revert else len(self.chosen)
        if not count:
            return
        self.busy=True
        try:
            action=tr('撤销', 'Undo') if revert else tr('整理', 'Organize')
            folder=self.plan.root
            text=(tr('撤销最近一批操作，恢复 {} 个文件的原名和位置？', 'Restore the original names and locations of {} files?').format(count) if revert
                  else tr('将选中的 {} 个文件移入「{}」下的分类文件夹？', 'Move {} selected files into category folders under “{}”?').format(count, core.BOX))
            if not messagebox.askokcancel(tr('确认', 'Confirm ')+action,text+"\n\n"+str(folder)+
                     tr('\n\n已有同名文件或文件发生变动时会跳过，不会覆盖。', '\n\nExisting destinations and changed files will be skipped.'),parent=self.root,default="cancel"):
                return
            self.root.configure(cursor="watch")
            self.root.update_idletasks()
            if revert:
                if self.task and self.task.folder==folder:
                    self.stop_task(tr('撤销时已停止定时任务', 'Undo stopped the schedule'))
                total,errors=core.undo(self.plan,self.recent)
            else:
                total,errors=core.organize(self.plan,self.chosen)
            msg=tr('已{} {} 个文件', '{}   ·   {} files').format(action, total)
            if errors:
                msg+=tr('   ·   {} 项未移动', '   ·   {} skipped').format(len(errors))
            self.load(folder,msg)
            if errors:
                messagebox.showwarning(msg,"\n".join(errors[:5])[:720],parent=self.root)
        finally:
            self.root.configure(cursor="")
            self.busy=False


if __name__ == "__main__":
    enable_dpi_awareness()
    import sys
    if sys.argv[1:]==["--self-test"]:
        import selfcheck
        try:
            selfcheck.run(sys.modules[__name__])
        except Exception:
            if not getattr(sys,"frozen",False):
                raise
            sys.exit(1)
        sys.exit(0)
    lang.load(core.STATE)
    window=tk.Tk()
    try:
        core.prepare_demo()
    except OSError as error:
        messagebox.showwarning(tr('示例目录不可用', 'Demo unavailable'),str(error),parent=window)
    try:
        core.load_rules()
    except (ValueError,OSError) as error:
        core.RULES.clear()
        messagebox.showwarning(tr('无法读取分类', 'Cannot read rules'),tr('{}\n已暂停分类。请打开分类管理，恢复默认或重设规则。', '{}\nSorting paused. Open Rules to reset or edit them.').format(error),parent=window)
    App(window)
    window.mainloop()
