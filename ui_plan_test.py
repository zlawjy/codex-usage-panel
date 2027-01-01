import tkinter as tk,time
from panel import Panel,DEMO_NOW
import win_anchor as w
w.dpi_awareness();root=tk.Tk();app=Panel(root,smoke=True,demo=True);root.update()
app.tick_anchor();app.set_trigger_mode('chip_manual');app.toggle(True);root.update()
assert app.plan_label.cget('text')=='Plus'
assert not app.quota_frames['five'].winfo_ismapped()
assert app.quota_frames['week'].grid_info()['columnspan']==3
print('PASS explicit Plus label; absent 5h hidden, week full width')
app.account['plan']='Pro';app.account['limits']['five']={'used':21,'remaining':79,'reset':int(DEMO_NOW+18000)}
app.refresh_data(schedule=False);root.update()
assert app.plan_label.cget('text')=='Pro' and not app.quota_frames['five'].winfo_ismapped()
app.toggle_five();root.update()
assert app.quota_frames['five'].winfo_ismapped() and app.quota_frames['week'].grid_info()['columnspan']==1
app.toggle_five();root.update();assert not app.quota_frames['five'].winfo_ismapped()
print('PASS real 5h returned but optional by default; toggle shows and hides')
app.account={'error':'not_available'}
app.refresh_data(schedule=False);root.update()
assert app.plan_label.cget('text')=='' and not app.quota_frames['five'].winfo_ismapped()
assert app.quota_labels['week'][0].cget('text')=='未知'
print('PASS unavailable plan and limits unknown, 5h hidden')
app.close()

