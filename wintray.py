"""Windows 通知区域图标。使用 Tk 主线程的 Windows 消息循环。"""
from languages import tr
import ctypes as c
from ctypes import wintypes as w
from collections import deque

U = c.WinDLL("user32",use_last_error=True)
S = c.WinDLL("shell32",use_last_error=True)
PTR = c.c_ssize_t
PROC = c.WINFUNCTYPE(PTR,w.HWND,w.UINT,w.WPARAM,w.LPARAM)
MSG = 0x8000 + 17


class Icon(c.Structure):
    _fields_ = [("size",w.DWORD),("window",w.HWND),("id",w.UINT),("flags",w.UINT),
                ("callback",w.UINT),("icon",w.HICON),("tip",w.WCHAR*128),
                ("state",w.DWORD),("mask",w.DWORD),("info",w.WCHAR*256),
                ("timeout",w.UINT),("title",w.WCHAR*64),("options",w.DWORD),
                ("guid",c.c_ubyte*16),("balloon",w.HICON)]


def api(dll,name,result,*types):
    func=getattr(dll,name)
    func.restype,func.argtypes=result,types
    return func


create=api(U,"CreateWindowExW",w.HWND,w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,
           c.c_int,c.c_int,c.c_int,c.c_int,w.HWND,w.HMENU,w.HINSTANCE,c.c_void_p)
destroy=api(U,"DestroyWindow",w.BOOL,w.HWND)
set_proc=api(U,"SetWindowLongPtrW" if c.sizeof(PTR)==8 else "SetWindowLongW",PTR,w.HWND,c.c_int,PTR)
forward=api(U,"CallWindowProcW",PTR,PTR,w.HWND,w.UINT,w.WPARAM,w.LPARAM)
notify=api(S,"Shell_NotifyIconW",w.BOOL,w.DWORD,c.POINTER(Icon))
register=api(U,"RegisterWindowMessageW",w.UINT,w.LPCWSTR)
send=api(U,"SendMessageW",PTR,w.HWND,w.UINT,w.WPARAM,w.LPARAM)
parent=api(U,"GetAncestor",w.HWND,w.HWND,w.UINT)
load=api(U,"LoadIconW",w.HICON,w.HINSTANCE,c.c_void_p)


class Tray:
    def __init__(self,root):
        self.events=deque()
        self.recreate=register("TaskbarCreated")
        self.proc=PROC(self.receive)
        self.hwnd=create(0,"STATIC","CleanDeskTray",0,0,0,0,0,None,None,None,None)
        if not self.hwnd:
            raise c.WinError(c.get_last_error())
        self.previous=set_proc(self.hwnd,-4,c.cast(self.proc,c.c_void_p).value)
        if not self.previous:
            destroy(self.hwnd)
            raise c.WinError(c.get_last_error())
        self.data=Icon()
        self.data.size=c.sizeof(Icon)
        self.data.window=self.hwnd
        self.data.id=1
        self.data.flags=7
        self.data.callback=MSG
        self.data.tip=tr('CleanDesk  ·  点击显示窗口', 'CleanDesk  ·  Click to restore')
        self.root=root
        if not self.add():
            self.close()
            raise OSError(tr('系统无法添加托盘图标', 'Could not create tray icon'))

    def add(self):
        top=parent(self.root.winfo_id(),2)
        self.data.icon=send(top,0x7f,0,0) or send(top,0x7f,1,0) or load(None,32512)
        return bool(notify(0,c.byref(self.data)))

    def receive(self,hwnd,msg,wp,lp):
        if msg==MSG:
            if lp in (0x202,0x205,0x405):
                self.events.append("show")
            return 0
        if self.recreate and msg==self.recreate:
            self.events.append("recreate")
        return forward(self.previous,hwnd,msg,wp,lp)

    def close(self):
        if self.hwnd:
            notify(2,c.byref(self.data))
            set_proc(self.hwnd,-4,self.previous)
            destroy(self.hwnd)
            self.hwnd=None
