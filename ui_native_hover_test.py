import tkinter as tk, pathlib,time
import win_anchor as w
from panel import Panel,write_png_owned_window
from overlay_geometry import in_rect
w.dpi_awareness();root=tk.Tk();app=Panel(root,smoke=True,demo=True);root.update();app.tick_anchor();root.update()
root.after=lambda *args:None
def check(label,condition):
    if not condition:raise AssertionError(label)
    print('PASS',label,flush=True)
def move(t,p):app.hover_tick(t,p,False);root.update()
check('default native mode no visible overlay',app.native_mode and app.hidden and not bool(w.U.IsWindowVisible(app.hwnd)))
hot=app.hotspot_rect;point=((hot[0]+hot[2])//2,(hot[1]+hot[3])//2)
name_pt=(app.target_rect[0]+45,app.target_rect[3]-20)
check('exact synthetic button excludes name region',not in_rect(name_pt,hot) and hot[0]>app.target_rect[0]+200)
move(-2,name_pt);move(-1,name_pt);check('name hover never opens',not app.expanded)
move(-4,point);move(-3,point);check('closed native menu does not open overlay on hover',not app.expanded and not bool(w.U.IsWindowVisible(app.hwnd)))
# Simulate native button accessibility Expanded and exact Menu bounds, not a user click.
button=app.uia_result;l,t,r,b=app.target_rect
menu=(l+70,b-235,l+500,button[1]-4)
app.uia_results.put((app.uia_key,{'button':button,'expanded':True,'menu':menu}));app.poll_button_location()
move(0,point);check('actual menu state opens immediately',app.expanded and bool(w.U.IsWindowVisible(app.hwnd)))
x,y,width,height=app.last_geom;check('popup bounds disjoint above native menu',y+height<=menu[1]-6)
check('popup does not overlap original button',y+height<button[1])
check('native-linked popup remains NOACTIVATE for mouse controls',bool(w.U.GetWindowLongPtrW(app.hwnd,-20)&w.WS_EX_NOACTIVATE))
check('no compact chip in native popup',not app.compact.winfo_ismapped())
panel_pt=(x+30,y+30)
menu_pt=((menu[0]+menu[2])//2,(menu[1]+menu[3])//2)
move(.4,menu_pt);move(.65,panel_pt);move(1.3,panel_pt);check('gap crossing succeeds and stays open',app.expanded)
app.pin_btn.invoke();root.update();check('pin button fixes',app.pinned)
move(2,(0,0));move(3,(0,0));check('pinned popup stays',app.expanded)
app.pin_btn.invoke();root.update();check('unpin',not app.pinned)
app.resize_drag=('test',0,0,app.last_geom,app.rect)
move(3.1,(0,0));move(4,(0,0));check('resize inhibits auto-hide',app.expanded)
app.resize_drag=None;move(4.1,(0,0));move(4.21,(0,0))
check('leaving both makes whole window invisible',not app.expanded and not bool(w.U.IsWindowVisible(app.hwnd)))
# Native mode never opens when target inactive, even if pointer is in hotspot.
app.target_active=False;move(5,point);move(6,point);check('inactive target never opens',not app.expanded)
app.target_active=True;move(7,point);move(7.31,point);check('active target opens again',app.expanded)
app.set_theme('light');root.update();check('theme retains open popup',app.expanded and app.theme=='light')
out=pathlib.Path('evidence/native-hover');out.mkdir(parents=True,exist_ok=True)
r=w.rect(app.hwnd);write_png_owned_window(app.hwnd,out/'native-popover-light.png',r[2]-r[0],r[3]-r[1])
app.pin_btn.invoke();root.update()
app.uia_results.put((app.uia_key,{'button':button,'expanded':False,'menu':None}));app.poll_button_location();root.update()
check('native menu closes even if custom pinned',not app.expanded and not bool(w.U.IsWindowVisible(app.hwnd)))
app.dismiss();root.update();check('dismiss hides entire overlay',not bool(w.U.IsWindowVisible(app.hwnd)))
app.set_trigger_mode('chip_hover');root.update();check('optional old trigger still available',bool(w.U.IsWindowVisible(app.hwnd)))
app.set_trigger_mode('native');root.update();check('returning native mode no visible overlay',not bool(w.U.IsWindowVisible(app.hwnd)))
app.close()
