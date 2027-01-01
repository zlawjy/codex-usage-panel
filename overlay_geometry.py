def anchor(rect,width,height,dx=0,dy=0):
    l,t,r,b=rect
    x=max(l+4,min(l+14+dx,r-width-4))
    y=max(t+4,min(b-51-height+dy,b-height-4))
    return int(x),int(y)
def classify(target_exists,active,minimized,overlay_active):
    if not target_exists:return 'fallback'
    if minimized:return 'hide'
    return 'show' if active or overlay_active else 'hide'

# Keep the native Codex profile footer free: the workspace is the Codex
# rectangle clipped to its actual monitor work area.
def resize_box(start,edge,dx,dy,bounds,min_size=(430,480)):
    x,y,w,h=start
    l,t,r,b=bounds
    l+=4;t+=4;r-=4;b-=51
    minw=min(min_size[0],max(1,r-l));minh=min(min_size[1],max(1,b-t))
    # Clamp the start first; preserve the opposite edge for each drag.
    x=max(l,min(x,r-minw));y=max(t,min(y,b-minh))
    right=max(x+minw,min(x+w,r));bottom=max(y+minh,min(y+h,b))
    if 'w' in edge:x=max(l,min(x+dx,right-minw))
    elif 'e' in edge:right=max(x+minw,min(right+dx,r))
    if 'n' in edge:y=max(t,min(y+dy,bottom-minh))
    elif 's' in edge:bottom=max(y+minh,min(bottom+dy,b))
    return int(x),int(y),int(right-x),int(bottom-y)

def safe_rect(window,monitor):
    l,t,r,b=window;ml,mt,mr,mb=monitor
    result=(max(l,ml),max(t,mt),min(r,mr),min(b,mb))
    return result if result[2]>result[0] and result[3]>result[1] else monitor

class HoverPolicy:
    """Deterministic pointer dwell, no global hooks or native UI interception."""
    def __init__(self):
        self.enter=None;self.leave=None;self.suppressed=False
    def reset(self):
        self.enter=None;self.leave=None
    def dismiss(self):
        self.reset();self.suppressed=True
    def decide(self,now,inside,expanded,pinned=False,busy=False,active=True):
        if not active:
            self.reset()
            return 'none'
        if self.suppressed:
            if not inside:self.suppressed=False
            self.reset()
            return 'none'
        if pinned or busy:
            self.reset()
            return 'none'
        if inside:
            self.leave=None
            if expanded:self.enter=None;return 'none'
            if self.enter is None:self.enter=now
            if now-self.enter>=.30:
                self.reset();return 'open'
        else:
            self.enter=None
            if not expanded:self.leave=None;return 'none'
            if self.leave is None:self.leave=now
            if now-self.leave>=.50:
                self.reset();return 'close'
        return 'none'

def native_hotspot(rect,dpi=96,calibration=None):
    """Approximate lower-left profile/quota region; never overlays this area."""
    l,t,r,b=rect;scale=max(.5,min(4,dpi/96))
    if calibration:
        cx,cy=calibration
        left=l+round((cx-65)*scale);right=l+round((cx+65)*scale)
        top=b-round((cy+20)*scale);bottom=b-round((cy-20)*scale)
    else:
        left=l+round(8*scale);right=l+round(248*scale)
        top=b-round(50*scale);bottom=b-round(3*scale)
    left=max(l,min(left,r-1));right=max(left+1,min(right,r))
    top=max(t,min(top,b-1));bottom=max(top+1,min(bottom,b))
    return left,top,right,bottom

def panel_above_hotspot(rect,hotspot):
    # anchor() already reserves 51 pixels; move its effective bottom so the
    # popover ends at least six pixels above the native hotspot.
    l,t,r,b=rect
    return l,t,r,min(b,max(t+55,hotspot[1]+45))

def in_rect(point,rect):
    return bool(point and rect and rect[0]<=point[0]<rect[2] and rect[1]<=point[1]<rect[3])

def exact_button_hotspot(button,window,dpi=96):
    """Center of the confirmed accessible round usage button, not account row."""
    l,t,r,b=button;wl,wt,wr,wb=window
    inset=max(2,round(10*max(.5,min(4,dpi/96))))
    dx=min(inset,max(0,(r-l)//4));dy=min(inset,max(0,(b-t)//4))
    region=(max(wl,l+dx),max(wt,t+dy),min(wr,r-dx),min(wb,b-dy))
    return region if region[2]>region[0] and region[3]>region[1] else None
