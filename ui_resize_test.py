import pathlib,time,tkinter as tk
from panel import Panel,MIN_W,MIN_H,SHORT,write_png_owned_window
from overlay_geometry import resize_box
import win_anchor as w
w.dpi_awareness()
root=tk.Tk();app=Panel(root,smoke=True,demo=True);root.update()
time.sleep(.15);root.update()
root.after=lambda *args:None
app.set_trigger_mode('chip_hover');app.rect=(0,0,1600,1000)
app.toggle(True);root.update()
def check(name,cond):
    if not cond:raise AssertionError(name)
    print('PASS',name,flush=True)
def move(edge,dx,dy):
    f=app.resize_edges[edge];root.update()
    old=app.last_geom
    x=f.winfo_rootx()+max(1,f.winfo_width()//2);y=f.winfo_rooty()+max(1,f.winfo_height()//2)
    f.event_generate('<ButtonPress-1>',x=1,y=1,rootx=x,rooty=y)
    f.event_generate('<B1-Motion>',x=1,y=1,rootx=x+dx,rooty=y+dy)
    f.event_generate('<ButtonRelease-1>',x=1,y=1,rootx=x+dx,rooty=y+dy);root.update()
    return old,app.last_geom
def reset():
    app.expand_size=(500,600);app.dx=300;app.dy=-100;app.reposition(force=True);root.update()
for e,dx,dy in [('n',0,-30),('s',0,30),('w',-30,0),('e',30,0),('nw',-30,-30),('ne',30,-30),('sw',-30,30),('se',30,30)]:
    reset();old,new=move(e,dx,dy)
    check(e+' native Tk hit area and exact move',new==resize_box(old,e,dx,dy,app.rect,(MIN_W,MIN_H+app.extra_height())))
    check(e+' cursor exists',bool(app.resize_edges[e].cget('cursor')))
reset();move('se',-1000,-1000);check('minimum dimensions',app.expand_size==(MIN_W,MIN_H))
out=pathlib.Path('evidence/resize');out.mkdir(parents=True,exist_ok=True)
def shot(name):
    root.update_idletasks();r=w.rect(app.hwnd);write_png_owned_window(app.hwnd,out/name,r[2]-r[0],r[3]-r[1])
shot('minimum-dark.png')
app.switch_scope();root.update();shot('minimum-account.png')
app.set_theme('light');root.update();shot('minimum-light.png')
app.switch_scope();reset();move('se',300,100);check('larger dimensions',app.expand_size==(800,700))
shot('large-light.png')
expected=app.expand_size;app.toggle(False);root.update();check('compact size unchanged',app.last_geom[3]==SHORT)
app.toggle(True);root.update();check('expanded size retained',app.expand_size==expected and app.last_geom[2:]==app.dimensions())
app.set_theme('dark');root.update();check('theme after resize',app.theme=='dark');app.close()
print('UI resize exercise complete')
