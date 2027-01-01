"""Latency test: real Tk/Win32 window, simulated exact menu-state events, no user input."""
import statistics,time,tkinter as tk
from panel import Panel
import win_anchor as w
w.dpi_awareness();root=tk.Tk();app=Panel(root,smoke=True,demo=True);root.update();app.tick_anchor();root.update()
l,t,r,b=app.target_rect;button=app.uia_result;menu=(l+70,b-235,l+500,button[1]-4);hot=app.hotspot_rect;pt=((hot[0]+hot[2])//2,(hot[1]+hot[3])//2)
def visible():return bool(w.U.IsWindowVisible(app.hwnd))
def tick():
    app.hover_tick(point=pt,schedule=False)
    root.after(40,tick)
root.after(40,tick)
def run_state(opened,offset):
    # Arrive at varied positions inside 40ms poll interval.
    end=time.perf_counter()+offset/1000
    while time.perf_counter()<end:root.update();time.sleep(.001)
    start=time.perf_counter()
    app.uia_results.put((app.uia_key,{'button':button,'expanded':opened,'menu':menu if opened else None}))
    while time.perf_counter()-start<1.5:
        root.update()
        if visible()==opened:return (time.perf_counter()-start)*1000
        time.sleep(.001)
    raise AssertionError('visibility transition failed')
opens=[];closes=[]
for i,off in enumerate([0,4,8,12,16,20,24,28,32,36]):
    o=run_state(True,off);c=run_state(False,36-off)
    opens.append(o);closes.append(c)
    print(f'cycle {i+1}: open={o:.1f}ms close={c:.1f}ms',flush=True)
def summary(label,a):
    print(f'{label}: median={statistics.median(a):.1f}ms p95={statistics.quantiles(a,n=20,method="inclusive")[18]:.1f}ms max={max(a):.1f}ms')
summary('show',opens);summary('hide',closes)
app.close()
