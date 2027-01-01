import pathlib,time,tkinter as tk
import win_anchor as w
from panel import Panel,write_png_owned_window
w.dpi_awareness();root=tk.Tk();app=Panel(root,smoke=True,demo=True);root.update()
app.tick_anchor();app.set_trigger_mode('chip_hover');app.hover_policy.suppressed=False;root.update();root.after=lambda *args:None
def check(label,condition):
    if not condition:raise AssertionError(label)
    print('PASS',label,flush=True)
def sample(t,p):
    app.hover_tick(t,p,False);root.update()
def chip_point():return (app.chip.winfo_rootx()+45,app.chip.winfo_rooty()+16)
def click_chip():
    app.chip.event_generate('<ButtonPress-1>',x=45,y=16);app.chip.event_generate('<ButtonRelease-1>',x=45,y=16);root.update()
pt=chip_point();sample(0,pt);sample(.29,pt);check('no early open',not app.expanded)
sample(.31,pt);check('hover opens after dwell',app.expanded and not app.pinned)
pt2=chip_point();check('trigger stays in place',abs(pt2[0]-pt[0])<=2 and abs(pt2[1]-pt[1])<=4)
x,y,wid,hei=app.last_geom;panel_pt=(x+80,y+80)
sample(.4,panel_pt);sample(1.1,panel_pt);check('mouse transfers into panel without collapse',app.expanded)
sample(1.2,(0,0));sample(1.6,panel_pt);sample(2,panel_pt);check('reenter before timeout cancels close',app.expanded)
click_chip();check('click trigger pins',app.pinned)
sample(3,(0,0));sample(4,(0,0));check('pinned ignores leaving',app.expanded)
click_chip();check('second click unpins',not app.pinned)
# Hold resize guard while the pointer is outside.
app.resize_drag=('test',0,0,app.last_geom,app.rect);sample(5,(0,0));sample(6,(0,0));check('resize guard prevents auto-close',app.expanded)
app.resize_drag=None;sample(7,(0,0));sample(7.49,(0,0));check('no early close',app.expanded)
sample(7.51,(0,0));check('auto close after leave delay',not app.expanded)
# Fixed/old mode still works, no dwell.
app.toggle_hover_mode();pt=chip_point();sample(8,pt);sample(9,pt);check('manual mode does not auto-open',not app.expanded)
click_chip();check('manual click opens',app.expanded)
app.dismiss();check('manual close collapses',not app.expanded)
app.toggle_hover_mode();app.hover_policy.reset();app.hover_policy.suppressed=False;pt=chip_point()
sample(10,pt);sample(10.31,pt);check('hover restored',app.expanded)
app.set_theme('light');root.update();check('theme preserves hover state',app.expanded and app.theme=='light')
out=pathlib.Path('evidence/hover');out.mkdir(parents=True,exist_ok=True)
def shot(name):
    root.update_idletasks();r=w.rect(app.hwnd);write_png_owned_window(app.hwnd,out/name,r[2]-r[0],r[3]-r[1])
shot('hover-expanded.png')
click_chip();shot('pinned-expanded.png');app.dismiss();root.update();shot('collapsed.png')
app.close()
print('UI hover exercise complete')
