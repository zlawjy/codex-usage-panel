"""Codex Usage Panel. Local numeric metadata only; no external traffic."""
import argparse,datetime as dt, pathlib, queue, threading, time, tkinter as tk
from tkinter import ttk
from usage import Store,source_files,quota_view,periods,cache_percent
from account_read import read_account
from overlay_geometry import anchor,classify,resize_box,safe_rect,HoverPolicy,native_hotspot,panel_above_hotspot,in_rect,exact_button_hotspot
from uia_locate import UsageStateClient
import win_anchor as win
import ctypes as C
from ctypes import wintypes as W
import json, pathlib, struct, zlib
import winreg

HERE=pathlib.Path(__file__).resolve().parent
DB=HERE/'usage-index.sqlite3'
HOME=pathlib.Path.home()/'.codex'
BG='#212121';CARD='#2c2c2c';EDGE='#3d3d3d';FG='#f2f2f2';MUTED='#a8a8a8';ACCENT='#b8c4b6';WARN='#e5bc7d';BLUE='#b4c0d2'
DARK=(BG,CARD,EDGE,FG,MUTED,ACCENT,WARN,BLUE)
LIGHT=('#ffffff','#f2f2f2','#e6e6e6','#232323','#696969','#718875','#976a32','#4e7295')
def system_theme():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
            return 'light' if winreg.QueryValueEx(key,'AppsUseLightTheme')[0] else 'dark'
    except OSError:return 'dark'
def codex_theme(hwnd):
    if hwnd:
        v=C.c_int()
        for attr in (20,19):
            if C.windll.dwmapi.DwmGetWindowAttribute(hwnd,attr,C.byref(v),4)==0:return ('dark' if v.value else 'light'),'Codex 窗口外观'
    return system_theme(),'Windows 系统主题'
FONT=('Microsoft YaHei UI',-14); SMALL=('Microsoft YaHei UI',-12)
WIDE=500; NARROW=194; HEIGHT=600; SHORT=32
MIN_W=430; MIN_H=480; MAX_W=8192; MAX_H=8192
PREFS=HERE/'panel-layout.json'
def short(n):
    if n>=1e9:return f'{n/1e9:.2f}B'
    if n>=1e6:return f'{n/1e6:.2f}M'
    if n>=1e3:return f'{n/1e3:.1f}K'
    return str(n)
def fmt_ts(ts):
    if ts is None:return '未知'
    return dt.datetime.fromtimestamp(ts).strftime('%m-%d %H:%M')
def pct(n):return '未知' if n is None else f'{n:g}%'
def model_name(s):
    return {'codex-auto-review':'自动审核（别名）','未记录模型':'未记录模型'}.get(s,s)
def write_png_owned_window(hwnd,path,w,h):
    """PrintWindow only our own HWND; never captures desktop or other apps."""
    G=C.windll.gdi32;U=C.windll.user32
    U.GetDC.argtypes=[W.HWND];U.GetDC.restype=W.HDC
    G.CreateCompatibleDC.argtypes=[W.HDC];G.CreateCompatibleDC.restype=W.HDC
    G.CreateCompatibleBitmap.argtypes=[W.HDC,C.c_int,C.c_int];G.CreateCompatibleBitmap.restype=W.HBITMAP
    G.SelectObject.argtypes=[W.HDC,W.HGDIOBJ];G.SelectObject.restype=W.HGDIOBJ
    G.DeleteObject.argtypes=[W.HGDIOBJ];G.DeleteDC.argtypes=[W.HDC]
    U.ReleaseDC.argtypes=[W.HWND,W.HDC]
    U.PrintWindow.argtypes=[W.HWND,W.HDC,W.UINT];U.PrintWindow.restype=W.BOOL
    class BIH(C.Structure):
        _fields_=[('size',W.DWORD),('width',W.LONG),('height',W.LONG),('planes',W.WORD),('bitCount',W.WORD),('compression',W.DWORD),('sizeImage',W.DWORD),('xPM',W.LONG),('yPM',W.LONG),('clrUsed',W.DWORD),('clrImportant',W.DWORD)]
    UDC=U.GetDC(hwnd);mem=G.CreateCompatibleDC(UDC);bmp=G.CreateCompatibleBitmap(UDC,w,h)
    if not mem or not bmp:raise OSError('GDI allocation failed')
    old=G.SelectObject(mem,bmp)
    try:
        if not U.PrintWindow(hwnd,mem,2):
            if not U.PrintWindow(hwnd,mem,0):raise OSError('PrintWindow failed')
        # Deselect the bitmap before GetDIBits.
        G.SelectObject(mem,old)
        bi=BIH(C.sizeof(BIH),w,-h,1,32,0,w*h*4,0,0,0,0)
        buf=(C.c_ubyte*(w*h*4))()
        G.GetDIBits.argtypes=[W.HDC,W.HBITMAP,W.UINT,W.UINT,C.c_void_p,C.c_void_p,W.UINT];G.GetDIBits.restype=C.c_int
        if G.GetDIBits(mem,bmp,0,h,buf,C.byref(bi),0)!=h:raise OSError('GetDIBits failed')
        raw=bytes(buf)
        if len(set(raw[::4]))<=2:raise OSError('empty window capture')
        rgb=bytearray(w*h*3)
        rgb[0::3]=raw[2::4];rgb[1::3]=raw[1::4];rgb[2::3]=raw[0::4]
        data=b''.join(b'\0'+bytes(rgb[i*w*3:(i+1)*w*3]) for i in range(h))
        def chunk(name,payload):
            return struct.pack('>I',len(payload))+name+payload+struct.pack('>I',zlib.crc32(name+payload)&0xffffffff)
        pathlib.Path(path).write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(data,6))+chunk(b'IEND',b''))
    finally:
        G.SelectObject(mem,old);G.DeleteObject(bmp);G.DeleteDC(mem);U.ReleaseDC(hwnd,UDC)

def round_window(hwnd,w,h,r):
    g=C.windll.gdi32;u=C.windll.user32
    g.CreateRoundRectRgn.argtypes=[C.c_int]*6;g.CreateRoundRectRgn.restype=W.HRGN
    u.SetWindowRgn.argtypes=[W.HWND,W.HRGN,W.BOOL];u.SetWindowRgn.restype=C.c_int
    region=g.CreateRoundRectRgn(0,0,w+1,h+1,r,r)
    if region and not u.SetWindowRgn(hwnd,region,True):g.DeleteObject(region)

class Scanner:
    def __init__(self):
        self.stop=threading.Event();self.wake=threading.Event();self.minimum=None;self.status=('等待扫描',0,0,0);self.thread=threading.Thread(target=self.loop,name='metadata-index')
    def start(self):self.thread.start()
    def request(self,minimum=None):
        self.minimum=minimum;self.wake.set()
    def close(self):
        self.stop.set();self.wake.set();self.thread.join(timeout=4)
    def loop(self):
        store=Store(DB)
        try:
            while not self.stop.is_set():
                cutoff=min(self.minimum or time.time(),time.time()-8*86400)
                files=source_files(HOME,cutoff);n=len(files);errors=0
                self.status=('索引中',0,n,0)
                for i,f in enumerate(files,1):
                    if self.stop.is_set():break
                    try:store.scan_file(f,self.stop.is_set)
                    except (OSError,ValueError,EOFError):errors+=1
                    self.status=('索引中',i,n,errors)
                self.status=('已更新',n,n,errors)
                if self.stop.is_set():break
                self.wake.wait(30);self.wake.clear()
        finally:store.close()

DEMO_NOW=dt.datetime(2025,3,5,12).timestamp()
def load_size(path=PREFS):
    try:
        obj=json.loads(path.read_text(encoding='utf8'))
        w,h=obj.get('width'),obj.get('height')
        if type(w) is int and type(h) is int:return (max(MIN_W,min(MAX_W,w)),max(MIN_H,min(MAX_H,h)))
    except (OSError,ValueError,TypeError):pass
    return (WIDE,HEIGHT)
def load_hover_mode(path=PREFS):
    try:
        obj=json.loads(path.read_text(encoding='utf8'));value=obj.get('hover_mode')
        return value if type(value) is bool else True
    except (OSError,ValueError,TypeError):return True
def load_trigger(path=PREFS):
    try:
        obj=json.loads(path.read_text(encoding='utf8'))
        mode=obj.get('trigger_mode','native')
        if mode not in ('native','chip_hover','chip_manual'):mode='native'
        c=obj.get('hotspot_calibration')
        cal=tuple(c) if isinstance(c,list) and len(c)==2 and all(type(v) is int and 0<=v<=1600 for v in c) else None
        return mode,cal
    except (OSError,ValueError,TypeError):return 'native',None
def save_size(size,path=PREFS,hover_mode=None,trigger_mode=None,calibration=None):
    tmp=path.with_suffix('.tmp')
    try:
        old_mode,old_cal=load_trigger(path)
        mode=old_mode if trigger_mode is None else trigger_mode
        cal=old_cal if trigger_mode is None else calibration
        tmp.write_text(json.dumps({'width':int(size[0]),'height':int(size[1]),'hover_mode':load_hover_mode(path) if hover_mode is None else bool(hover_mode),'trigger_mode':mode,'hotspot_calibration':list(cal) if cal else None})+'\n',encoding='utf8')
        tmp.replace(path)
    except OSError:pass
def demo_account():
    now=DEMO_NOW
    today=dt.date(2025,3,5)
    return {'usage':{'lifetime':123456789,'peak':18000000,'daily':{(today-dt.timedelta(days=i+1)).isoformat():n for i,n in enumerate([12000000,9000000,18000000,5500000,7000000,1200000,8000000])}},'limits':{'week':{'used':32,'remaining':68,'reset':int(now+4*86400)}},'fetched':now,'plan':'Plus'}
class DemoStore:
    def close(self):pass
    def stats(self):return {'files':0}
    def latest_quota(self):return None
    def report(self,*args):
        return [{'model':'example-model-a','input':9500000,'cached':8500000,'output':150000,'reasoning':30000},{'model':'example-model-b','input':2300000,'cached':805000,'output':42000,'reasoning':8000},{'model':'example-model-c','input':800000,'cached':100000,'output':27000,'reasoning':2000}]
class Panel:
    def __init__(self,root,smoke=False,demo=False):
        self.root=root;self.smoke=smoke;self.demo=demo;self.expanded=False;self.dx=0;self.dy=0;self.target=None;self.hidden=False
        self.rect=None;self.last_geom=None;self.expand_size=(WIDE,HEIGHT) if smoke else load_size();self.resize_drag=None;self.resize_edges={};self.trigger_mode,self.hotspot_calibration=('native',None) if smoke else load_trigger();self.hover_mode=self.trigger_mode!='chip_manual';self.native_mode=self.trigger_mode=='native';self.target_rect=None;self.hotspot_rect=None;self.exclusion_rect=None;self.target_active=False;self.calibrating=False;self.uia_result=None;self.native_menu_rect=None;self.native_menu_open=False;self.uia_watch_until=0;self.native_leave_since=None;self.uia_client=UsageStateClient();self.uia_key=None;self.uia_last_attempt=0;self.uia_last_good=0;self.uia_worker=None;self.uia_results=queue.Queue();self.hover_policy=HoverPolicy();self.pinned=False;self.drag_active=False;self.menu_open=False;self.show_five_requested=False;self.five_visible=False;self.last_search=0;self.all_targets=[];self.last_report=[];self.latest=None;self.range='quota';self.custom=None
        self.db=DemoStore() if demo else Store(DB);self.scanner=Scanner()
        root.title('Codex 本机用量');root.configure(bg=EDGE);root.overrideredirect(True)
        root.attributes('-topmost',True)
        try:root.attributes('-toolwindow',True)
        except tk.TclError:pass
        root.geometry(f'{NARROW}x{SHORT}+40+40')
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.body=tk.Frame(root,bg=BG);self.body.pack(fill='both',expand=True,padx=1,pady=1)
        self.compact=tk.Frame(self.body,bg=BG)
        self.compact.pack(fill='both',expand=True)
        self.chip=tk.Canvas(self.compact,bg=BG,highlightthickness=0,cursor='hand2',width=NARROW,height=SHORT)
        self.chip.pack(fill='both',expand=True)
        self.chip_hover=False
        self.chip.bind('<Configure>',lambda e:self.draw_chip())
        self.chip.bind('<Enter>',lambda e:self.set_chip_hover(True))
        self.chip.bind('<Leave>',lambda e:self.set_chip_hover(False))
        self.chip.bind('<ButtonPress-1>',self.drag_start)
        self.chip.bind('<B1-Motion>',self.drag_move)
        self.chip.bind('<ButtonRelease-1>',self.compact_click)
        self.chip.bind('<Button-3>',self.context_menu)
        self.selected_model=None
        self.rendered_rows=None
        self.account=demo_account() if demo else None;self.account_mode=False;self.account_worker=None;self.account_results=queue.Queue();self.account_attempt=0;self.theme_mode='auto';self.theme='dark';self.theme_source='Codex 窗口外观';self.last_theme_check=0
        self.build_expanded()
        self.build_resize_edges()
        root.update_idletasks()
        self.hwnd=win.root_hwnd(root.winfo_id())
        if not smoke:
            style=win.U.GetWindowLongPtrW(self.hwnd,-20);win.U.SetWindowLongPtrW(self.hwnd,-20,style|win.WS_EX_NOACTIVATE|win.WS_EX_TOOLWINDOW)
            if self.native_mode:win.hide(self.hwnd);self.hidden=True
        if self.native_mode:
            self.compact.pack_forget();self.large.pack(fill='both',expand=True)
            self.tabs[self.range].configure(bg=CARD,fg=FG)
            self.root.geometry(f'{self.expand_size[0]}x{self.expand_size[1]}+40+40')
            self.responsive_layout(self.expand_size[0]);self.show_resize_edges();self.root.update_idletasks();round_window(self.hwnd,*self.expand_size,26);win.hide(self.hwnd);self.hidden=True
        self.root.bind('<Escape>',lambda e:self.toggle(False) if self.expanded else None)
        self.root.after(100,self.tick_anchor)
        if not smoke:
            self.uia_client.warmup()
            self.root.after(100,self.hover_tick)
        self.root.after(50,self.refresh_data)
        if not smoke:self.scanner.start()
        else:self.scanner.status=('已更新',self.db.stats()['files'],self.db.stats()['files'],0)
    def button(self,parent,text,command,padx=8,fg=None,bg=None):
        fg=fg or FG;bg=bg or CARD
        return tk.Button(parent,text=text,command=command,bd=0,highlightthickness=0,padx=padx,pady=3,relief='flat',bg=bg,fg=fg,font=SMALL,activebackground=EDGE,activeforeground=FG,cursor='hand2')
    def label(self,parent,text='',font=FONT,bg=None,fg=None,**kw):
        bg=bg or BG;fg=fg or FG
        return tk.Label(parent,text=text,font=font,bg=bg,fg=fg,**kw)
    def set_chip_hover(self,value):
        self.chip_hover=value;self.draw_chip()
    @staticmethod
    def rounded(c,x1,y1,x2,y2,r,fill,outline=''):
        points=[x1+r,y1,x2-r,y1,x2,y1,x2,y1+r,x2,y2-r,x2,y2,x2-r,y2,x1+r,y2,x1,y2,x1,y2-r,x1,y1+r,x1,y1]
        return c.create_polygon(points,smooth=True,splinesteps=20,fill=fill,outline=outline)
    def draw_chip(self):
        c=self.chip;c.delete('all');w=max(1,c.winfo_width());h=max(1,c.winfo_height())
        week=(self.latest or {}).get('week');known=week and week['remaining'] is not None and not week['expired']
        remain=week['remaining'] if known else None;y=h/2
        self.rounded(c,1,1,w-1,h-1,10,CARD if self.chip_hover else BG,EDGE)
        c.create_oval(12,y-5,22,y+5,outline=MUTED,width=1)
        c.create_line(17,y-3,17,y,20,y+2,fill=MUTED,width=1)
        c.create_text(31,y,text='周额度',font=SMALL,fill=MUTED,anchor='w')
        c.create_text(78,y,text=pct(remain) if known else '未知',font=('Segoe UI',-15,'bold'),fill=FG,anchor='w')
        x=120;end=155
        c.create_line(x,y,end,y,width=4,fill=EDGE,capstyle='round')
        if known and remain>0:c.create_line(x,y,x+(end-x)*remain/100,y,width=4,fill=ACCENT,capstyle='round')
        c.create_text(w-16,y,text=('●' if self.expanded and self.pinned else '⌄' if self.expanded else '⌃'),font=('Segoe UI',-13),fill=FG if self.pinned else MUTED)
        if (self.latest or {}).get('stale'):c.create_oval(160,5,164,9,fill=WARN,outline='')
    def draw_scope(self):
        c=self.scope;c.delete('all');w=c.winfo_width();h=c.winfo_height()
        self.rounded(c,1,1,w-1,h-1,9,CARD)
        mid=w/2
        self.rounded(c,(mid+2 if self.account_mode else 3),3,(w-3 if self.account_mode else mid-2),h-3,7,BG,EDGE)
        c.create_text(mid/2,h/2,text='本机明细',fill=FG if not self.account_mode else MUTED,font=SMALL)
        c.create_text(mid*1.5,h/2,text='账号全端',fill=FG if self.account_mode else MUTED,font=SMALL)
    def choose_scope(self,e):
        mode=e.x>self.scope.winfo_width()/2
        if mode!=self.account_mode:self.switch_scope()
    def context_menu(self,e):
        m=tk.Menu(self.root,tearoff=False,bg=CARD,fg=FG,activebackground=EDGE,activeforeground=FG)
        m.add_command(label='展开并固定',command=self.pin_open)
        for key,label in [('native','原生用量圆按钮（隐形）'),('chip_hover','独立额度条（悬停）'),('chip_manual','独立额度条（手动）')]:
            m.add_command(label=('✓ ' if self.trigger_mode==key else '   ')+label,command=lambda k=key:self.set_trigger_mode(k))
        if self.native_mode:m.add_command(label='校准热点（3秒后取鼠标位置）',command=self.calibrate_hotspot);m.add_command(label='恢复默认热点',command=self.reset_hotspot)
        if self.expanded:m.add_command(label='取消固定' if self.pinned else '固定面板',command=self.toggle_pin)
        for key,label in [('auto','跟随窗口外观（自动）'),('dark','深色'),('light','浅色')]:
            m.add_command(label=('✓ ' if self.theme_mode==key else '   ')+label,command=lambda k=key:self.set_theme(k))
        if (self.latest or {}).get('five'):
            m.add_command(label=('✓ ' if self.show_five_requested else '   ')+'显示5小时额度',command=self.toggle_five)
        m.add_separator();m.add_command(label='退出面板',command=self.close)
        self.menu_open=True
        m.bind('<Unmap>',lambda e:setattr(self,'menu_open',False))
        m.bind('<Destroy>',lambda e:setattr(self,'menu_open',False))
        m.tk_popup(e.x_root,e.y_root)
    def set_theme(self,mode):
        self.theme_mode=mode;self.apply_theme(force=True)
    def apply_theme(self,force=False):
        global BG,CARD,EDGE,FG,MUTED,ACCENT,WARN,BLUE
        now=time.monotonic()
        if not force and now-self.last_theme_check<2:return
        self.last_theme_check=now
        theme,source=codex_theme(self.target) if self.theme_mode=='auto' else (self.theme_mode,'手动')
        self.theme_source=source
        if theme==self.theme:return
        old=(BG,CARD,EDGE,FG,MUTED,ACCENT,WARN,BLUE)
        BG,CARD,EDGE,FG,MUTED,ACCENT,WARN,BLUE=LIGHT if theme=='light' else DARK
        mapping=dict(zip(old,(BG,CARD,EDGE,FG,MUTED,ACCENT,WARN,BLUE)))
        def recolor(w):
            for attr in ('background','foreground','activebackground','activeforeground','insertbackground','highlightbackground'):
                try:
                    color=w.cget(attr)
                    if color in mapping:w.configure(**{attr:mapping[color]})
                except tk.TclError:pass
            if isinstance(w,tk.Canvas) and hasattr(w,'_ratio'):self.draw_bar(w)
            for child in w.winfo_children():recolor(child)
        recolor(self.root);self.theme=theme;self.draw_chip();self.draw_scope();self.draw_scroll();self.rendered_rows=None;self.refresh_data(schedule=False)
    def section(self,parent,text):
        l=self.label(parent,text,font=('Microsoft YaHei UI',10,'bold'),fg=FG,anchor='w');l.pack(fill='x',padx=16,pady=(9,4))
    def build_expanded(self):
        self.large=tk.Frame(self.body,bg=BG)
        title=tk.Frame(self.large,bg=BG);title.pack(fill='x',padx=16,pady=(12,5));title.bind('<Button-3>',self.context_menu)
        h=self.label(title,'用量概览',font=('Microsoft YaHei UI',-18,'bold'),anchor='w');h.pack(side='left')
        h.bind('<ButtonPress-1>',self.drag_start);h.bind('<B1-Motion>',self.drag_move);h.bind('<ButtonRelease-1>',self.drag_end);h.bind('<Button-3>',self.context_menu)
        self.plan_label=self.label(title,'',font=SMALL,fg=MUTED);self.plan_label.pack(side='left',padx=(8,0))
        self.button(title,'×',self.dismiss,fg=MUTED,bg=BG,padx=7).pack(side='right')
        self.button(title,'⌄',self.dismiss,fg=MUTED,bg=BG,padx=7).pack(side='right')
        self.button(title,'↻',self.request_refresh,fg=MUTED,bg=BG,padx=7).pack(side='right')
        self.pin_btn=self.button(title,'固定',self.toggle_pin,fg=MUTED,bg=BG,padx=7);self.pin_btn.pack(side='right')
        self.scope=tk.Canvas(self.large,bg=BG,width=196,height=30,highlightthickness=0,cursor='hand2')
        self.scope.pack(anchor='w',padx=16,pady=(0,10));self.scope.bind('<Configure>',lambda e:self.draw_scope());self.scope.bind('<Button-1>',self.choose_scope)
        self.quota_cards=tk.Frame(self.large,bg=BG);self.quota_cards.pack(fill='x',padx=16)
        self.quota_labels={}
        for col in (0,2):self.quota_cards.grid_columnconfigure(col,weight=1,uniform='cards')
        self.quota_divider=tk.Frame(self.quota_cards,bg=EDGE,width=1);self.quota_divider.grid(row=0,column=1,sticky='ns',padx=12)
        self.quota_frames={}
        for col,(name,title) in zip((0,2),[('week','周额度剩余'),('five','5 小时额度剩余')]):
            c=tk.Frame(self.quota_cards,bg=BG);c.grid(row=0,column=col,sticky='nsew');self.quota_frames[name]=c
            self.label(c,title,font=SMALL,fg=MUTED,anchor='w').pack(fill='x',pady=(0,2))
            value_slot=tk.Frame(c,bg=BG,height=42);value_slot.pack(fill='x');value_slot.pack_propagate(False)
            val=self.label(value_slot,'未知',font=('Segoe UI',-28,'bold'),fg=FG,anchor='w');val.pack(fill='both',expand=True,pady=(0,4))
            bar=tk.Canvas(c,height=5,bg=BG,highlightthickness=0);bar.pack(fill='x')
            sub=self.label(c,'等待最新报告',font=SMALL,fg=MUTED,anchor='w');sub.pack(fill='x',pady=(5,0))
            bar._ratio=0;bar.bind('<Configure>',lambda ev,b=bar:self.draw_bar(b))
            self.quota_labels[name]=(val,bar,sub)
        self.quota_frames['five'].grid_remove();self.quota_divider.grid_remove();self.quota_frames['week'].grid_configure(columnspan=3)
        self.quota_time=self.label(self.large,'官方记录：未知',font=('Microsoft YaHei UI',-11),fg=MUTED,anchor='w')
        self.quota_time.pack(fill='x',padx=16,pady=(6,9))
        tk.Frame(self.large,bg=EDGE,height=1).pack(fill='x',padx=16)
        self.local_section=self.label(self.large,'Token 统计',font=('Microsoft YaHei UI',-14,'bold'),anchor='w')
        self.local_section.pack(fill='x',padx=16,pady=(10,4))
        tabs=tk.Frame(self.large,bg=BG);tabs.pack(fill='x',padx=16);self.tabs_frame=tabs
        self.tabs={}
        for key,label in [('quota','额度周'),('today','今日'),('calendar_week','日历周'),('last7','近7天'),('custom','自定义')]:
            b=self.button(tabs,label,lambda k=key:self.set_range(k),fg=MUTED,bg=BG,padx=9);b.pack(side='left',padx=(0,3));self.tabs[key]=b
        self.custom_bar=tk.Frame(self.large,bg=BG)
        self.from_v=tk.StringVar(value=dt.date.today().isoformat());self.until_v=tk.StringVar(value=dt.date.today().isoformat())
        for title,var in [('开始',self.from_v),('结束',self.until_v)]:
            self.label(self.custom_bar,title,font=SMALL).pack(side='left',padx=(0,3))
            tk.Entry(self.custom_bar,textvariable=var,width=11,font=SMALL,bg=CARD,fg=FG,insertbackground=FG,relief='flat').pack(side='left',padx=(0,7),ipady=3)
        self.button(self.custom_bar,'应用',self.apply_custom,fg=FG).pack(side='left')
        self.summary_line=tk.Frame(self.large,bg=BG);self.summary_line.pack(fill='x',padx=16,pady=(7,0))
        self.summary_number=self.label(self.summary_line,'—',font=('Segoe UI',-23,'bold'),fg=FG,anchor='w');self.summary_number.pack(side='left')
        self.summary_unit=self.label(self.summary_line,'Token',font=SMALL,fg=MUTED);self.summary_unit.pack(side='left',padx=(7,0),pady=(5,0))
        self.total=self.label(self.large,'读取中…',anchor='w',font=SMALL,fg=MUTED)
        self.total.pack(fill='x',padx=16,pady=(0,4))
        self.model_area=tk.Frame(self.large,bg=BG);self.model_area.pack(fill='both',expand=True,padx=16)
        self.model_canvas=tk.Canvas(self.model_area,bg=BG,highlightthickness=0)
        self.model_canvas.pack(side='left',fill='both',expand=True)
        self.scroll_track=tk.Canvas(self.model_area,bg=BG,width=8,highlightthickness=0,cursor='hand2')
        self.scroll_track.pack(side='right',fill='y',padx=(3,0),before=self.model_canvas)
        self.scroll_span=(0,1)
        self.scroll_track.bind('<Configure>',lambda e:self.draw_scroll())
        self.scroll_track.bind('<Button-1>',self.scroll_position)
        self.scroll_track.bind('<B1-Motion>',self.scroll_position)
        self.model_canvas.configure(yscrollcommand=self.scroll_changed)
        self.model_rows=tk.Frame(self.model_canvas,bg=BG)
        self.model_win=self.model_canvas.create_window(0,0,anchor='nw',window=self.model_rows)
        self.model_canvas.bind('<Configure>',lambda e:self.model_canvas.itemconfigure(self.model_win,width=e.width))
        self.model_rows.bind('<Configure>',lambda e:self.model_canvas.configure(scrollregion=self.model_canvas.bbox('all')))
        self.model_canvas.bind('<MouseWheel>',lambda e:self.model_canvas.yview_scroll(-int(e.delta/120),'units'))
        self.detail=self.label(self.large,'点击模型查看精确数值。推理已计入输出。',font=SMALL,fg=MUTED,anchor='w',justify='left',wraplength=460)
        self.detail.pack(fill='x',padx=16,pady=(4,2),before=self.model_area,side='bottom')
        self.foot=self.label(self.large,'只读本机日志 · 不是账号全量 · 不联网',font=('Microsoft YaHei UI',-11),fg=MUTED,anchor='w',wraplength=460,justify='left')
        self.foot.pack(fill='x',padx=16,pady=(1,10),before=self.detail,side='bottom')
    def scroll_changed(self,first,last):
        self.scroll_span=(float(first),float(last));self.draw_scroll()
    def draw_scroll(self):
        c=self.scroll_track;c.delete('all');a,b=self.scroll_span;h=c.winfo_height()
        if b-a<.999 and h>5:
            c.create_line(4,5,4,h-5,fill=EDGE,width=2,capstyle='round')
            c.create_line(4,5+a*(h-10),4,5+b*(h-10),fill=MUTED,width=3,capstyle='round')
    def scroll_position(self,e):
        h=max(1,self.scroll_track.winfo_height());a,b=self.scroll_span
        self.model_canvas.yview_moveto(max(0,min(1-(b-a),e.y/h-(b-a)/2)))
    def toggle_five(self):
        self.show_five_requested=not self.show_five_requested
        self.update_quota_layout()
    def update_quota_layout(self):
        visible=bool(self.show_five_requested and (self.latest or {}).get('five'))
        if visible!=self.five_visible:
            self.five_visible=visible
            if visible:
                self.quota_frames['week'].grid_configure(columnspan=1)
                self.quota_frames['five'].grid();self.quota_divider.grid()
            else:
                self.quota_frames['five'].grid_remove();self.quota_divider.grid_remove()
                self.quota_frames['week'].grid_configure(columnspan=3)
        if self.expanded:self.responsive_layout(self.last_geom[2] if self.last_geom else self.dimensions()[0])
        plan=(self.account or {}).get('plan')
        self.plan_label.configure(text=plan or '')
    def request_refresh(self):
        self.scanner.request()
        self.request_account(force=True)
    def request_account(self,force=False):
        now=time.monotonic()
        if self.demo:return
        if self.account_worker and self.account_worker.is_alive():return
        if self.account_attempt and now-self.account_attempt<(30 if force else 300):return
        self.account_attempt=now
        def worker():
            try:self.account_results.put(read_account())
            except (OSError,ValueError):self.account_results.put({'error':'unavailable'})
        self.account_worker=threading.Thread(target=worker,name='account-read')
        self.account_worker.start()
    def poll_account(self):
        try:self.account=self.account_results.get_nowait()
        except queue.Empty:pass
    def switch_scope(self):
        self.account_mode=not self.account_mode;self.rendered_rows=None
        self.draw_scope()
        self.local_section.configure(text='账号全端 · 官方 Token' if self.account_mode else 'Token 统计')
        if self.account_mode:
            self.tabs_frame.pack_forget();self.custom_bar.pack_forget();self.request_account()
        else:
            self.detail.configure(text='点击模型查看精确数值。推理已计入输出。')
            self.tabs_frame.pack(fill='x',padx=16,before=self.summary_line);self.set_range(self.range)
        self.refresh_data(schedule=False)
    def render_account(self):
        data=self.account or {};usage=data.get('usage') or {}
        key=('account',repr(usage),data.get('error'))
        if key==self.rendered_rows:return
        self.rendered_rows=key
        for child in self.model_rows.winfo_children():child.destroy()
        self.model_canvas.yview_moveto(0)
        life=usage.get('lifetime')
        self.summary_number.configure(text=(f'{life:,}' if life is not None else '—'))
        self.summary_unit.configure(text='累计 Token')
        self.total.configure(text='官方账号活动 · 按服务端日期汇总')
        if not usage:
            self.label(self.model_rows,'正在读取官方账号记录…' if not data else '暂未取得官方账号记录',fg=MUTED).pack(anchor='w',pady=10)
        daily=usage.get('daily') or {}
        peak=max(daily.values(),default=1) or 1
        for day,n in sorted(daily.items(),reverse=True):
            c=tk.Canvas(self.model_rows,bg=BG,height=34,highlightthickness=0);c.pack(fill='x')
            def draw(ev=None,c=c,day=day,n=n):
                c.delete('all');w=c.winfo_width()
                c.create_text(6,12,text=day,font=SMALL,fill=MUTED,anchor='w')
                c.create_text(w-6,12,text=f'{n:,}',font=('Segoe UI',-14),fill=FG,anchor='e')
                c.create_line(7,27,w-7,27,width=3,fill=EDGE,capstyle='round')
                c.create_line(7,27,7+(w-14)*n/peak,27,width=3,fill=ACCENT,capstyle='round')
            c.bind('<Configure>',draw);c.bind('<MouseWheel>',lambda e:self.model_canvas.yview_scroll(-int(e.delta/120),'units'))
        today=(dt.date(2025,3,5) if self.demo else dt.date.today()).isoformat()
        today_text=('今日（本机日期） '+f'{daily[today]:,}' if today in daily else '今日（本机日期）：未返回／未知')
        self.detail.configure(text=today_text+' · 全端暂无模型／输入输出／缓存分项。')
        self.foot.configure(text=('虚构示例 · ' if self.demo else '官方 Codex 账号活动 · ')+fmt_ts(data.get('fetched'))+' · 与本机明细不相加')
    def official_latest(self,local,now):
        data=self.account or {};limits=data.get('limits')
        stamp=data.get('fetched')
        if not limits or not stamp or stamp<(local.get('ts') or 0):return local,'本机日志'
        result=dict(local);result['ts']=stamp;result['stale']=now-stamp>1200
        for name in ('week','five'):
            q=limits.get(name)
            if not q:result[name]=None;continue
            expired=q['reset'] is None or q['reset']<=now
            result[name]=dict(q,window_minutes=10080 if name=='week' else 300,expired=expired,last_used=q['used'])
            if expired:result[name].update(used=None,remaining=None)
        return result,'官方账号'
    def draw_bar(self,bar):
        bar.delete('all');cw=max(5,bar.winfo_width());ch=max(2,bar.winfo_height());stroke=min(5,ch)
        x=stroke/2;y=ch/2;end=cw-stroke/2
        bar.create_line(x,y,end,y,fill=EDGE,width=stroke,capstyle='round')
        if bar._ratio>0:bar.create_line(x,y,x+(end-x)*min(1,bar._ratio),y,fill=ACCENT,width=stroke,capstyle='round')
    def set_range(self,key):
        self.range=key
        for k,b in self.tabs.items():b.configure(bg=CARD if k==key else BG,fg=FG if k==key else MUTED)
        if key=='custom':self.custom_bar.pack(fill='x',padx=16,pady=(3,0),before=self.summary_line)
        else:self.custom_bar.pack_forget()
        self.reposition(force=True)
        self.refresh_data(schedule=False)
    def render_models(self,rows):
        if rows==self.rendered_rows:return
        self.rendered_rows=rows
        for child in self.model_rows.winfo_children():child.destroy()
        if not rows:self.label(self.model_rows,'该时间段没有本地记录',fg=MUTED).pack(anchor='w',pady=10)
        for r in rows:
            c=tk.Canvas(self.model_rows,bg=BG,height=54,highlightthickness=0,cursor='hand2');c.pack(fill='x')
            hit=cache_percent(r['cached'],r['input'])
            def draw(ev=None,c=c,r=r,hit=hit):
                c.delete('all');w=c.winfo_width();h=c.winfo_height()
                if getattr(c,'hover',False):self.rounded(c,0,1,w-1,h-2,8,CARD)
                c.create_text(7,14,text=model_name(r['model']),font=('Segoe UI',-14,'bold'),fill=FG,anchor='w')
                c.create_text(w-8,14,text='命中 '+pct(hit),font=SMALL,fill=MUTED,anchor='e')
                c.create_text(7,31,text=f"输入 {short(r['input'])} · 缓存 {short(r['cached'])} · 输出 {short(r['output'])} · 推理 {short(r['reasoning'])}",font=SMALL,fill=MUTED,anchor='w')
                x=9;end=w-9;y=45
                c.create_line(x,y,end,y,width=3,fill=EDGE,capstyle='round')
                if hit:c.create_line(x,y,x+(end-x)*min(1,hit/100),y,width=3,fill=ACCENT,capstyle='round')
            c.bind('<Configure>',draw)
            def hover(e,c=c,draw=draw):c.hover=e.type==tk.EventType.Enter;draw()
            c.bind('<Enter>',hover);c.bind('<Leave>',hover)
            c.bind('<Button-1>',lambda e,m=r['model']:self.select_model(m))
            c.bind('<MouseWheel>',lambda e:self.model_canvas.yview_scroll(-int(e.delta/120),'units'))
        if self.selected_model:self.select_model(self.selected_model)
    def select_model(self,m):
        self.selected_model=m
        r=next((r for r in self.last_report if r['model']==m),None)
        if r:self.detail.configure(text=f"{model_name(m)}：输入 {r['input']:,} / 缓存 {r['cached']:,} / 输出 {r['output']:,} / 推理 {r['reasoning']:,}（已计入输出）")
        else:self.detail.configure(text='点击模型查看精确数值。推理已计入输出。')
    def apply_custom(self):
        try:
            a=dt.date.fromisoformat(self.from_v.get());b=dt.date.fromisoformat(self.until_v.get())
            if b<a or (b-a).days>3660:raise ValueError
            start=dt.datetime.combine(a,dt.time.min).timestamp();end=dt.datetime.combine(b+dt.timedelta(days=1),dt.time.min).timestamp()-.001
            self.custom=(start,min(end,time.time()));self.scanner.request(start);self.refresh_data(schedule=False)
        except ValueError:self.total.configure(text='日期格式应为 YYYY-MM-DD，结束不早于开始。')
    def refresh_data(self,schedule=True):
        now=DEMO_NOW if self.demo else time.time()
        try:
            self.poll_account()
            self.latest,quota_source=self.official_latest(quota_view(self.db.latest_quota(),now),now)
            week=self.latest.get('week')
            self.update_quota_layout()
            self.draw_chip()
            for key,(val,bar,sub) in self.quota_labels.items():
                q=self.latest[key]
                if not q:
                    val.configure(text='未知',font=('Microsoft YaHei UI',-24),fg=MUTED);sub.configure(text='官方未返回该窗口');ratio=0
                elif q['expired']:
                    val.configure(text='未知',font=('Microsoft YaHei UI',-24),fg=WARN);sub.configure(text='已过期 · 上次用 '+pct(q['last_used']));ratio=0
                else:
                    val.configure(text=pct(q['remaining']),font=('Segoe UI',-28,'bold'),fg=WARN if self.latest['stale'] else FG)
                    sub.configure(text='已用 '+pct(q['used'])+'  ·  '+fmt_ts(q['reset'])+' 重置');ratio=max(0,min(1,q['remaining']/100))
                bar._ratio=ratio;self.draw_bar(bar)
            stamp=self.latest['ts'];age=' · 陈旧，非实时' if self.latest['stale'] and stamp else ''
            if stamp:age+=f' · 距今 {max(0,int((now-stamp)/60))} 分钟'
            self.quota_time.configure(text=('虚构演示 · ' if self.demo else '额度记录：')+fmt_ts(stamp)+age+' · '+quota_source)
            if self.expanded and self.account_mode:
                self.request_account();self.render_account()
            elif self.expanded or (self.native_mode and not self.account_mode and self.rendered_rows is None):
                if self.expanded:self.request_account()
                p=periods(now,self.latest)
                dates=self.custom if self.range=='custom' else p.get(self.range)
                if dates and dates[0]<=dates[1]:
                    rows=self.db.report(*dates)
                    self.last_report=rows
                    sum_in=sum(r['input'] for r in rows);sum_out=sum(r['output'] for r in rows);sum_cache=sum(r['cached'] for r in rows)
                    self.summary_number.configure(text=short(sum_in+sum_out));self.summary_unit.configure(text='Token 合计')
                    self.total.configure(text=f"输入 {short(sum_in)}  ·  输出 {short(sum_out)}  ·  缓存命中 {pct(cache_percent(sum_cache,sum_in))}")
                    self.render_models(rows)
                    label=f'{fmt_ts(dates[0])}—{fmt_ts(dates[1])}'
                else:
                    self.summary_number.configure(text='—');self.summary_unit.configure(text='Token 合计');self.total.configure(text='尚无该区间数据，额度本周需有效官方重置时间。');self.last_report=[];self.render_models([]);label='无区间'
                status,i,n,errs=self.scanner.status
                if self.smoke:status,i,n,errs=('虚构示例' if self.demo else '索引已就绪'),0,0,0
                progress=f'{status} {i}/{n}' if n else status
                if errs:progress+=f' · 跳过 {errs} 文件'
                self.foot.configure(text=f'{label} | {progress} | 仅本机记录，非全端汇总')
        except (OSError,ValueError) as e:self.total.configure(text='本地统计暂不可用：'+type(e).__name__)
        if schedule:self.root.after(2500,self.refresh_data)
    def persist_layout(self):
        if not self.smoke:save_size(self.expand_size,hover_mode=self.hover_mode,trigger_mode=self.trigger_mode,calibration=self.hotspot_calibration)
    def set_trigger_mode(self,mode):
        if mode not in ('native','chip_hover','chip_manual'):return
        if self.expanded:self.toggle(False)
        self.trigger_mode=mode;self.native_mode=mode=='native';self.hover_mode=mode!='chip_manual'
        self.pinned=False;self.hover_policy.dismiss();self.persist_layout()
        if self.target_rect:self.update_target_geometry(self.target_rect)
        if self.native_mode:
            self.compact.pack_forget();self.large.pack(fill='both',expand=True)
            win.hide(self.hwnd);self.hidden=True
        else:
            self.large.pack_forget();self.compact.pack_forget();self.compact.pack(fill='both',expand=True)
            self.show_resize_edges()
            if self.target_active:self.reposition(force=True)
        self.draw_chip()
    def toggle_hover_mode(self):
        self.set_trigger_mode('chip_manual' if self.hover_mode else 'chip_hover')
    def pin_open(self):
        self.pinned=True
        self.toggle(True)
        self.update_pin()
    def update_pin(self):
        self.pin_btn.configure(text='已固定' if self.pinned else '固定',fg=FG if self.pinned else MUTED)
        self.draw_chip()
    def toggle_pin(self):
        self.pinned=not self.pinned
        self.hover_policy.reset()
        self.update_pin()
    def dismiss(self):
        self.pinned=False
        self.hover_policy.dismiss()
        self.toggle(False);self.update_pin()
    def update_target_geometry(self,rect):
        self.target_rect=rect
        dpi=win.window_dpi(self.target) if self.target else 96
        key=(self.target,rect,dpi)
        if key!=self.uia_key:
            self.uia_key=key;self.uia_result=None;self.native_menu_rect=None;self.native_menu_open=False;self.uia_last_good=0;self.uia_last_attempt=0
        if self.smoke:
            # Deliberately synthetic accessible button; no live UI Automation in tests/demo.
            l,t,r,b=rect;self.uia_result=(l+260,b-75,l+310,b-25);self.uia_last_good=time.monotonic()
        if self.hotspot_calibration:
            self.hotspot_rect=native_hotspot(rect,dpi,self.hotspot_calibration)
        elif self.uia_result:
            self.hotspot_rect=exact_button_hotspot(self.uia_result,rect,dpi)
        else:
            self.hotspot_rect=None
        self.exclusion_rect=self.native_menu_rect if self.native_menu_open and self.native_menu_rect else None
        self.rect=panel_above_hotspot(rect,self.exclusion_rect) if self.native_mode and self.exclusion_rect else rect
    def request_button_location(self):
        if self.smoke or not self.native_mode or not self.target_active or not self.uia_key:return
        if self.uia_worker and self.uia_worker.is_alive():return
        now=time.monotonic()
        if now-self.uia_last_attempt<.035:return
        self.uia_last_attempt=now;key=self.uia_key
        def worker():
            self.uia_results.put((key,self.uia_client.query(*key)))
        self.uia_worker=threading.Thread(target=worker,name='usage-button-location')
        self.uia_worker.start()
    def poll_button_location(self):
        try:key,state=self.uia_results.get_nowait()
        except queue.Empty:return
        if key!=self.uia_key:return
        self.uia_result=state.get('button') if state else None
        self.native_menu_rect=state.get('menu') if state else None
        self.native_menu_open=bool(state and state.get('expanded') and self.native_menu_rect)
        self.uia_last_good=time.monotonic() if state else 0
        if self.target_rect:self.update_target_geometry(self.target_rect)
        if self.expanded:
            if self.native_mode and not self.native_menu_open:
                self.pinned=False;self.native_leave_since=None;self.hover_policy.reset();self.toggle(False)
            elif self.exclusion_rect:self.reposition()
    def calibrate_hotspot(self):
        if not self.native_mode or not self.target_rect or self.calibrating:return
        self.calibrating=True;self.pinned=True;self.update_pin()
        self.detail.configure(text='3秒内将鼠标移到原生额度位置，无需点击。')
        self.root.after(3000,self.finish_calibration)
    def finish_calibration(self):
        self.calibrating=False
        pt=win.cursor_pos();rect=self.target_rect
        if pt and rect:
            l,t,r,b=rect;scale=(win.window_dpi(self.target) if self.target else 96)/96
            cx=round((pt[0]-l)/scale);cy=round((b-pt[1])/scale)
            if 0<=cx<=min(1000,(r-l)/scale/2) and 0<=cy<=min(250,(b-t)/scale/3):
                self.hotspot_calibration=(cx,cy);self.persist_layout();self.update_target_geometry(rect)
                self.detail.configure(text='热点已校准。悬停原生额度附近即可展开。')
                self.reposition(force=True);return
        self.detail.configure(text='未记录：鼠标需位于 Codex 左下角。')
    def reset_hotspot(self):
        self.hotspot_calibration=None;self.persist_layout();self.uia_last_attempt=0
        if self.target_rect:self.update_target_geometry(self.target_rect);self.request_button_location();self.reposition(force=True)
    def hover_tick(self,now=None,point=None,schedule=True):
        delay=120
        if self.hover_mode:
            current=time.monotonic() if now is None else now
            pt=win.cursor_pos() if point is None else point
            self.poll_button_location()
            if self.native_mode:
                delay=70 if self.target_active else 150
                near=False
                if not self.smoke and self.target_active and self.target_rect:
                    l,t,r,b=self.target_rect;dpi=win.window_dpi(self.target) if self.target else 96;scale=dpi/96
                    near=in_rect(pt,self.uia_result) or in_rect(pt,self.hotspot_rect) or in_rect(pt,self.native_menu_rect)
                    if near:self.uia_watch_until=current+.8
                    # A slower relocation check is enough away from the button; no high-rate UIA polling there.
                    lower_region=pt and l<=pt[0]<=l+(r-l)//2 and b-round(230*scale)<=pt[1]<=b
                    if lower_region and not near and current-self.uia_last_attempt>3:self.request_button_location()
                    if self.expanded or self.native_menu_open or current<self.uia_watch_until:
                        delay=40;self.request_button_location()
                    if self.expanded and current-self.uia_last_good>3:
                        self.native_menu_open=False;self.native_menu_rect=None;self.exclusion_rect=None
                        self.pinned=False;self.toggle(False)
                g=self.last_geom
                popup_rect=(g[0],g[1],g[0]+g[2],g[1]+g[3]) if g and not self.hidden else None
                inside=in_rect(pt,self.hotspot_rect) or in_rect(pt,self.native_menu_rect) or (self.expanded and in_rect(pt,popup_rect))
                active=self.target_active and self.native_menu_open and self.native_menu_rect is not None
                busy=bool(self.resize_drag or self.drag_active or self.menu_open or self.calibrating)
                if self.hover_policy.suppressed:
                    if not inside or not active:self.hover_policy.suppressed=False
                    self.native_leave_since=None
                elif not active:
                    self.native_leave_since=None
                    if self.expanded and not self.native_menu_open:self.pinned=False;self.toggle(False)
                elif inside or self.pinned or busy:
                    self.native_leave_since=None
                    # Actual menu opened: display immediately, not the old hover dwell.
                    if not self.expanded and inside:self.toggle(True)
                elif self.expanded:
                    # Tiny grace only for traversing the 6px gap; native close itself is immediate.
                    if self.native_leave_since is None:self.native_leave_since=current
                    if current-self.native_leave_since>=.10:self.toggle(False);self.native_leave_since=None
            else:
                g=self.last_geom
                popup_rect=(g[0],g[1],g[0]+g[2],g[1]+g[3]) if g and not self.hidden else None
                inside=in_rect(pt,popup_rect)
                action=self.hover_policy.decide(current,inside,self.expanded,self.pinned,
                    bool(self.resize_drag or self.drag_active or self.menu_open or self.calibrating),self.target_active and not self.hidden)
                if action=='open':self.toggle(True)
                elif action=='close':self.toggle(False)
                delay=100
        if schedule:self.root.after(delay,self.hover_tick)
    def build_resize_edges(self):
        # Only a narrow border is reserved; core controls remain clickable.
        cursors={'n':'sb_v_double_arrow','s':'sb_v_double_arrow','w':'sb_h_double_arrow','e':'sb_h_double_arrow',
                 'nw':'size_nw_se','se':'size_nw_se','ne':'size_ne_sw','sw':'size_ne_sw'}
        for edge,cursor in cursors.items():
            try:f=tk.Frame(self.root,bg=BG,bd=0,cursor=cursor)
            except tk.TclError:f=tk.Frame(self.root,bg=BG,bd=0,cursor='sizing')
            f.bind('<ButtonPress-1>',lambda e,edge=edge:self.resize_start(e,edge))
            f.bind('<B1-Motion>',self.resize_move);f.bind('<ButtonRelease-1>',self.resize_end)
            self.resize_edges[edge]=f
    def show_resize_edges(self):
        if not self.expanded and not self.native_mode:
            for f in self.resize_edges.values():f.place_forget()
            return
        # 5px hit strips and 12px corners, subtle existing border color.
        z=5;c=10
        specs={'n':dict(x=c,y=0,relwidth=1,width=-2*c,height=z),
               's':dict(x=c,rely=1,y=-z,relwidth=1,width=-2*c,height=z),
               'w':dict(x=0,y=c,width=z,relheight=1,height=-2*c),
               'e':dict(relx=1,x=-z,y=c,width=z,relheight=1,height=-2*c),
               'nw':dict(x=0,y=0,width=c,height=c),'ne':dict(relx=1,x=-c,y=0,width=c,height=c),
               'sw':dict(x=0,rely=1,y=-c,width=c,height=c),'se':dict(relx=1,x=-c,rely=1,y=-c,width=c,height=c)}
        for edge,kw in specs.items():
            f=self.resize_edges[edge];f.place(**kw);f.lift()
    def resize_start(self,e,edge):
        if not self.expanded or not self.last_geom or not self.rect:return
        self.resize_drag=(edge,e.x_root,e.y_root,self.last_geom,self.rect)
    def resize_move(self,e):
        if not self.resize_drag:return
        edge,mx,my,initial,rect=self.resize_drag
        custom_extra=self.extra_height()
        x,y,w,h=resize_box(initial,edge,e.x_root-mx,e.y_root-my,rect,(MIN_W,MIN_H+custom_extra))
        self.expand_size=(max(MIN_W,w),max(MIN_H,h-custom_extra))
        base_x=((self.exclusion_rect[0]+self.exclusion_rect[2])//2-w//2) if self.native_mode and self.exclusion_rect else rect[0]+14
        self.dx=x-base_x;self.dy=y-(rect[3]-51-h)
        self.reposition(force=True)
    def resize_end(self,e=None):
        if self.resize_drag:
            self.resize_drag=None
            self.persist_layout()
    def responsive_layout(self,width):
        usable=max(160,width-40)
        self.detail.configure(wraplength=usable)
        self.foot.configure(wraplength=usable)
        self.total.configure(wraplength=usable,justify='left')
        self.quota_time.configure(wraplength=usable,justify='left')
        for val,bar,sub in self.quota_labels.values():sub.configure(wraplength=max(90,(usable-25)//2) if self.five_visible else usable,justify='left')
    def drag_start(self,e):
        self.drag=(e.x_root,e.y_root,self.dx,self.dy);self.dragged=False;self.drag_active=True
    def drag_move(self,e):
        x,y,dx,dy=self.drag
        if abs(e.x_root-x)+abs(e.y_root-y)>3:self.dragged=True
        if self.dragged:
            self.dx=dx+e.x_root-x;self.dy=dy+e.y_root-y;self.reposition(force=True)
    def drag_end(self,e=None):self.drag_active=False
    def compact_click(self,e):
        self.drag_active=False
        if not getattr(self,'dragged',False):
            if self.expanded:self.toggle_pin() if self.hover_mode else self.dismiss()
            else:self.pin_open()
    def toggle(self,expanded):
        if self.expanded==expanded:return
        self.expanded=expanded
        if self.native_mode:
            if not expanded:
                # Hide immediately; leave all widgets laid out for the next open.
                win.hide(self.hwnd);self.hidden=True;self.update_pin()
                return
            self.compact.pack_forget()
            if not self.large.winfo_manager():self.large.pack(fill='both',expand=True)
            if not all(f.winfo_manager()=='place' for f in self.resize_edges.values()):self.show_resize_edges()
            self.reposition(force=True);self.update_pin()
            self.request_account()
            self.root.after(25,lambda:self.refresh_data(schedule=False) if self.expanded else None)
            return
        if expanded:
            self.compact.pack_forget()
            if self.hover_mode:self.compact.pack(side='bottom',anchor='w',pady=(2,0))
            self.large.pack(fill='both',expand=True);self.request_account()
            if not self.account_mode:self.set_range(self.range)
        else:self.large.pack_forget();self.compact.pack_forget();self.compact.pack(fill='both',expand=True)
        self.show_resize_edges();self.root.update_idletasks();self.reposition(force=True);self.update_pin()
        self.refresh_data(schedule=False)
    def dimensions(self):
        return (self.expand_size[0],self.expand_size[1]+self.extra_height()) if self.expanded else (NARROW,SHORT)
    def extra_height(self):
        return (27 if self.range=='custom' and not self.account_mode else 0)+(SHORT+4 if self.hover_mode and not self.native_mode else 0)
    def reposition(self,force=False):
        if self.native_mode and (not self.expanded or not self.native_menu_open or not self.exclusion_rect):
            if not self.hidden:win.hide(self.hwnd);self.hidden=True
            return
        if not self.rect:return
        w,h=self.dimensions();l,t,r,b=self.rect
        w=min(w,max(NARROW,r-l-8));h=min(h,max(SHORT,b-t-55))
        x,y=anchor(self.rect,w,h,self.dx,self.dy)
        if self.native_mode and self.exclusion_rect:
            x=max(l+4,min(r-w-4,(self.exclusion_rect[0]+self.exclusion_rect[2])//2-w//2+self.dx))
            y=max(t+4,min(y,self.exclusion_rect[1]-6-h))
        g=(x,y,w,h)
        if g!=self.last_geom or force or self.hidden:
            oldsize=(self.root.winfo_width(),self.root.winfo_height())
            size_changed=oldsize!=(w,h)
            # A hidden native popover already has its child hierarchy and size.
            # Only recalculate layout/rounding when the dimensions actually change.
            if size_changed or not self.native_mode:
                self.root.geometry(f'{w}x{h}+{x}+{y}')
                if self.expanded:self.responsive_layout(w)
                self.root.update_idletasks()
            win.position(self.hwnd,x,y,w,h,self.expanded and not self.native_mode)
            if size_changed or not self.native_mode:round_window(self.hwnd,w,h,26 if self.expanded else 20)
            self.last_geom=g;self.hidden=False
    def tick_anchor(self):
        if self.smoke:
            self.target_active=True;self.update_target_geometry((40,40,900,830));self.reposition();return
        fg=win.foreground();own=fg==self.hwnd
        now=time.monotonic()
        if win.is_codex(fg):
            if self.target and self.target!=fg and self.expanded:self.dismiss()
            self.target=fg
        if now-self.last_search>2:
            self.all_targets=win.enum_codex();self.last_search=now
        if self.target not in self.all_targets and not win.is_codex(self.target):self.target=self.all_targets[0] if self.all_targets else None
        target=self.target
        self.apply_theme()
        exists=bool(target and win.U.IsWindow(target))
        state=classify(exists,fg==target,win.iconic(target) if exists else False,own)
        self.target_active=bool(exists and not win.iconic(target) and (fg==target or own))
        if self.native_mode and not exists:state='hide'
        if state=='hide':
            if self.expanded and self.hover_mode and not self.pinned:self.toggle(False)
            if not self.hidden:win.hide(self.hwnd);self.hidden=True
            self.hover_policy.reset()
        else:
            self.update_target_geometry(safe_rect(win.rect(target),win.monitor_work_area(target)) if exists and win.rect(target) else win.work_area())
            self.poll_button_location()
            if self.native_mode and self.uia_last_attempt==0:self.request_button_location()
            self.reposition()
        self.root.after(150 if self.target_active else 300,self.tick_anchor)
    def close(self):
        if not self.smoke:self.persist_layout();self.scanner.close()
        if self.account_worker and self.account_worker.is_alive():self.account_worker.join(timeout=18)
        if self.uia_worker and self.uia_worker.is_alive():self.uia_worker.join(timeout=4)
        self.uia_client.close()
        self.db.close()
        self.root.destroy()

def main():
    p=argparse.ArgumentParser();p.add_argument('--ui-smoke',action='store_true');p.add_argument('--screenshot-dir');p.add_argument('--theme',choices=['auto','light','dark'],default='auto');p.add_argument('--demo',action='store_true',help='Synthetic screenshot demonstration only; does not read logs or query account');p.add_argument('--test-scale',type=float,default=1.0,help=argparse.SUPPRESS);p.add_argument('--trigger-mode',choices=['native','chip_hover','chip_manual'],help='Override saved trigger mode');args=p.parse_args()
    if args.demo:args.ui_smoke=True
    win.dpi_awareness()
    lock=None
    if not args.ui_smoke:
        k=C.WinDLL('kernel32',use_last_error=True)
        k.CreateMutexW.argtypes=[C.c_void_p,W.BOOL,W.LPCWSTR];k.CreateMutexW.restype=W.HANDLE
        lock=k.CreateMutexW(None,False,'Local\\CodexUsagePanel_v1')
        if not lock or C.get_last_error()==183:
            if lock:win.K.CloseHandle(lock)
            return
    root=tk.Tk();
    if args.demo and args.test_scale!=1.0:root.tk.call('tk','scaling',root.tk.call('tk','scaling')*args.test_scale)
    app=Panel(root,args.ui_smoke,args.demo)
    if args.trigger_mode:app.set_trigger_mode(args.trigger_mode)
    if args.theme!='auto':app.set_theme(args.theme)
    if args.ui_smoke:
        out=pathlib.Path(args.screenshot_dir or HERE);out.mkdir(parents=True,exist_ok=True)
        def shot(name):
            root.update_idletasks();r=win.rect(app.hwnd);write_png_owned_window(app.hwnd,out/name,r[2]-r[0],r[3]-r[1])
        def expand():
            if app.native_mode and app.target_rect:
                app.update_target_geometry((40,40,1200,1100))
                l,t,r,b=app.target_rect;app.native_menu_open=True;app.native_menu_rect=(l+70,b-275,l+500,b-78);app.update_target_geometry(app.target_rect)
            app.toggle(True);root.after(500,finish)
        def finish():
            shot('usage-expanded.png');app.switch_scope();root.after(1600,account_shot)
        def account_shot():
            app.refresh_data(schedule=False);shot('usage-account.png')
            print(json.dumps({'ui':'rendered','rows':len(app.last_report),'quota':app.latest['week'],'screenshot':'self-window PrintWindow only'},ensure_ascii=False),flush=True);app.close()
        root.after(600,expand)
    try:root.mainloop()
    finally:
        if lock:win.K.CloseHandle(lock)
if __name__=='__main__':main()
