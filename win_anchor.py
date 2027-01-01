"""Minimal Win32 reader: process path, HWND, rect, foreground and iconic state only."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path

U=C.windll.user32; K=C.windll.kernel32
U.GetForegroundWindow.restype=W.HWND
U.GetAncestor.argtypes=[W.HWND,W.UINT];U.GetAncestor.restype=W.HWND
U.GetWindowThreadProcessId.argtypes=[W.HWND,C.POINTER(W.DWORD)]
K.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD];K.OpenProcess.restype=W.HANDLE
K.QueryFullProcessImageNameW.argtypes=[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)];K.QueryFullProcessImageNameW.restype=W.BOOL
K.CloseHandle.argtypes=[W.HANDLE]
U.GetWindowRect.argtypes=[W.HWND,C.POINTER(W.RECT)];U.GetWindowRect.restype=W.BOOL
U.GetParent.argtypes=[W.HWND];U.GetParent.restype=W.HWND
U.IsWindow.argtypes=[W.HWND];U.IsWindowVisible.argtypes=[W.HWND];U.IsIconic.argtypes=[W.HWND]
U.GetWindowLongPtrW.argtypes=[W.HWND,C.c_int];U.GetWindowLongPtrW.restype=C.c_ssize_t
U.SetWindowLongPtrW.argtypes=[W.HWND,C.c_int,C.c_ssize_t];U.SetWindowLongPtrW.restype=C.c_ssize_t
U.ShowWindow.argtypes=[W.HWND,C.c_int]
U.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT];U.SetWindowPos.restype=W.BOOL
TOPMOST=C.c_void_p(-1)
SWP_NOACTIVATE=0x10;SWP_SHOWWINDOW=0x40
WS_EX_NOACTIVATE=0x08000000;WS_EX_TOOLWINDOW=0x80;WS_EX_APPWINDOW=0x40000
def dpi_awareness():
    try:U.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    except (AttributeError,OSError):pass
def root_hwnd(hwnd):return U.GetAncestor(hwnd,2) or hwnd
def foreground():return root_hwnd(U.GetForegroundWindow())
def process_path(hwnd):
    if not hwnd:return ''
    pid=W.DWORD();U.GetWindowThreadProcessId(hwnd,C.byref(pid))
    h=K.OpenProcess(0x1000,False,pid.value)
    if not h:return ''
    try:
        buf=C.create_unicode_buffer(2048);size=W.DWORD(len(buf))
        return buf.value if K.QueryFullProcessImageNameW(h,0,buf,C.byref(size)) else ''
    finally:K.CloseHandle(h)
def is_codex(hwnd):
    p=process_path(hwnd).lower()
    return p.endswith('\\codex.exe') or (p.endswith('\\chatgpt.exe') and 'openai.codex' in p)
def rect(hwnd):
    r=W.RECT()
    if not U.GetWindowRect(hwnd,C.byref(r)):return None
    return(r.left,r.top,r.right,r.bottom)
def iconic(hwnd):return bool(U.IsIconic(hwnd))
def enum_codex():
    found=[]
    proc=C.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
    @proc
    def cb(h,_):
        if (U.IsWindowVisible(h) or iconic(h)) and is_codex(h):
            r=rect(h)
            if r and (iconic(h) or (r[2]-r[0]>=480 and r[3]-r[1]>=300)):found.append(h)
        return True
    U.EnumWindows(cb,0)
    return found
def work_area():
    r=W.RECT()
    if U.SystemParametersInfoW(0x0030,0,C.byref(r),0):return (r.left,r.top,r.right,r.bottom)
    return (0,0,U.GetSystemMetrics(0),U.GetSystemMetrics(1))
def position(hwnd,x,y,w,h,expanded):
    style=U.GetWindowLongPtrW(hwnd,-20)
    style=(style|WS_EX_TOOLWINDOW)&~WS_EX_APPWINDOW
    if expanded:style &=~WS_EX_NOACTIVATE
    else:style |=WS_EX_NOACTIVATE
    U.SetWindowLongPtrW(hwnd,-20,style)
    U.SetWindowPos(hwnd,TOPMOST,x,y,w,h,SWP_NOACTIVATE|SWP_SHOWWINDOW)
def hide(hwnd):U.ShowWindow(hwnd,0)

def monitor_work_area(hwnd):
    class MONITORINFO(C.Structure):
        _fields_=[('cbSize',W.DWORD),('rcMonitor',W.RECT),('rcWork',W.RECT),('dwFlags',W.DWORD)]
    U.MonitorFromWindow.argtypes=[W.HWND,W.DWORD];U.MonitorFromWindow.restype=W.HANDLE
    U.GetMonitorInfoW.argtypes=[W.HANDLE,C.POINTER(MONITORINFO)];U.GetMonitorInfoW.restype=W.BOOL
    handle=U.MonitorFromWindow(hwnd,2)
    m=MONITORINFO();m.cbSize=C.sizeof(MONITORINFO)
    if handle and U.GetMonitorInfoW(handle,C.byref(m)):
        return (m.rcWork.left,m.rcWork.top,m.rcWork.right,m.rcWork.bottom)
    return work_area()

def cursor_pos():
    point=W.POINT()
    if U.GetCursorPos(C.byref(point)):return (point.x,point.y)
    return None

def window_dpi(hwnd):
    try:
        U.GetDpiForWindow.argtypes=[W.HWND];U.GetDpiForWindow.restype=W.UINT
        return U.GetDpiForWindow(hwnd) or 96
    except (AttributeError,OSError):return 96
