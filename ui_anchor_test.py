"""Real HWND exercise with disposable test target. Never moves/minimizes Codex."""
import time,tkinter as tk
import win_anchor as w
from panel import Panel,SHORT
from overlay_geometry import anchor
w.dpi_awareness()
root=tk.Tk();root.withdraw()
target=tk.Toplevel(root);target.title('UsagePanel test target');target.geometry('900x700+60+70')
target.overrideredirect(True);target.update_idletasks()
th=w.root_hwnd(target.winfo_id());other=tk.Toplevel(root);other.overrideredirect(True);other.geometry('100x100+1200+40');other.update_idletasks();oh=w.root_hwnd(other.winfo_id())
# Verify true system can find actual Codex, but leave it untouched.
real=w.enum_codex();print('actual Codex window detected:',len(real)>0,flush=True)
state={'fg':th}
w.is_codex=lambda x:bool(x==th)
w.enum_codex=lambda:[th]
w.foreground=lambda:state['fg']
app=Panel(root,smoke=True,demo=True);app.persist_layout=lambda:None;app.set_trigger_mode('chip_hover');app.smoke=False
# No live scanner; drive only our own UI and target, avoid interacting other apps.
app.scanner.close=lambda:None
# prevent scheduled recurring calls while testing
root.after=lambda *args:None
def tick():
    app.tick_anchor();root.update_idletasks()
def geom(h):
    r=w.rect(h);return r[0],r[1],r[2]-r[0],r[3]-r[1]
def expect(name,condition):
    if not condition:raise AssertionError(name+' '+str(geom(app.hwnd)))
    print('PASS',name,flush=True)
try:
    app.last_search=0;tick();r=w.rect(th)
    expect('attached to test target',geom(app.hwnd)[:2]==anchor(r,*app.dimensions()))
    # Move only dummy target, no real user windows.
    target.geometry('900x700+170+110');target.update_idletasks();tick()
    expect('follows move',geom(app.hwnd)[:2]==anchor(w.rect(th),*app.dimensions()))
    state['fg']=oh;tick();expect('inactive other window hides',not bool(w.U.IsWindowVisible(app.hwnd)))
    state['fg']=th;tick();expect('return shows',bool(w.U.IsWindowVisible(app.hwnd)))
    # Force minimize only this disposable target via native API.
    w.U.ShowWindow(th,6);tick();expect('target minimize hides',not bool(w.U.IsWindowVisible(app.hwnd)))
    w.U.ShowWindow(th,4);tick();expect('target restored shows',bool(w.U.IsWindowVisible(app.hwnd)))
    app.toggle(True);tick();expect('expanded height and anchored bottom',geom(app.hwnd)[3]>=500 and geom(app.hwnd)[:2]==anchor(w.rect(th),*app.dimensions()))
    state['fg']=oh;tick();expect('expanded hover hides and collapses on switch',not app.expanded and not bool(w.U.IsWindowVisible(app.hwnd)))
    state['fg']=th;tick();expect('return shows compact trigger only',not app.expanded and bool(w.U.IsWindowVisible(app.hwnd)))
    app.toggle(True);tick();w.U.ShowWindow(th,6);tick();expect('expanded hover hides and collapses on minimize',not app.expanded and not bool(w.U.IsWindowVisible(app.hwnd)))
    w.U.ShowWindow(th,4);tick();app.toggle(True);tick()
    app.set_range('today');expect('today synthetic rows',len(app.last_report)>0)
    app.set_range('last7');expect('seven-day synthetic rows',len(app.last_report)>0)
    app.set_range('custom');app.from_v.set('2025-03-05');app.until_v.set('2025-03-05');app.apply_custom();expect('custom synthetic rows',len(app.last_report)>0)
    if app.last_report:app.select_model(app.last_report[0]['model']);expect('row selection exact detail',',' in app.detail.cget('text'))
    app.toggle(False);tick();expect('collapse',geom(app.hwnd)[3]==SHORT)
finally:
    try:target.destroy();other.destroy()
    except tk.TclError:pass
    app.close()
print('UI HWND exercise complete, no background process',flush=True)
