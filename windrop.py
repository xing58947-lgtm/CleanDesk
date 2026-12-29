"""使用 Windows Shell 文件拖放，原生回调只复制路径。"""
import ctypes as c
from ctypes import wintypes as w
from collections import deque
from wintray import api, parent, S, PTR

common=c.WinDLL("comctl32",use_last_error=True)
callback=c.WINFUNCTYPE(PTR,w.HWND,w.UINT,w.WPARAM,w.LPARAM,c.c_size_t,c.c_size_t)
attach=api(common,"SetWindowSubclass",w.BOOL,w.HWND,callback,c.c_size_t,c.c_size_t)
detach=api(common,"RemoveWindowSubclass",w.BOOL,w.HWND,callback,c.c_size_t)
forward=api(common,"DefSubclassProc",PTR,w.HWND,w.UINT,w.WPARAM,w.LPARAM)
accept=api(S,"DragAcceptFiles",None,w.HWND,w.BOOL)
query=api(S,"DragQueryFileW",w.UINT,w.HANDLE,w.UINT,w.LPWSTR,w.UINT)
finish=api(S,"DragFinish",None,w.HANDLE)


class Drop:
    def __init__(self,root):
        self.queue=deque()
        self.proc=callback(self.receive)
        root.update_idletasks()
        self.hwnd=parent(root.winfo_id(),2)
        if not self.hwnd or not attach(self.hwnd,self.proc,1,0):
            raise OSError("Windows 拖放不可用")
        accept(self.hwnd,True)

    def receive(self,hwnd,msg,wp,lp,sub,ref):
        if msg==0x233:
            try:
                paths=[]
                for index in range(query(wp,0xffffffff,None,0)):
                    buf=c.create_unicode_buffer(query(wp,index,None,0)+1)
                    if query(wp,index,buf,len(buf)):
                        paths.append(buf.value)
                self.queue.append(paths)
            finally:
                finish(wp)
            return 0
        if msg==0x82:
            detach(hwnd,self.proc,1)
            self.hwnd=None
        return forward(hwnd,msg,wp,lp)

    def close(self):
        if self.hwnd:
            accept(self.hwnd,False)
            detach(self.hwnd,self.proc,1)
            self.hwnd=None
