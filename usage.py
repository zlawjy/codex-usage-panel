"""Read-only Codex usage metadata index (offline; never opens auth.json)."""
import datetime as dt
import hashlib
import json
import pathlib
import re
import sqlite3
import time
from typing import Optional

UTC=dt.timezone.utc
FIELDS=('input_tokens','cached_input_tokens','output_tokens','reasoning_output_tokens','cache_write_input_tokens')
WINDOWS={'week':10080,'five':300}
TYPE_RE=re.compile(rb'^\s*\{\s*"timestamp"\s*:\s*"[^"]+"\s*,\s*(?:"ordinal"\s*:\s*\d+\s*,\s*)?"type"\s*:\s*"(session_meta|turn_context|event_msg)"')
TOKEN_RE=re.compile(rb'"payload"\s*:\s*\{\s*"type"\s*:\s*"token_count"')
# Only inspect metadata fields explicitly; never deserialize session/turn metadata objects.
MODE_RE=re.compile(rb'"model"\s*:\s*"([A-Za-z0-9_.:/-]{1,120})"')
TURN_RE=re.compile(rb'"turn_id"\s*:\s*"([A-Za-z0-9_-]{1,100})"')
SESSION_RE=re.compile(rb'"id"\s*:\s*"([A-Za-z0-9_-]{1,100})"')
def numeric(v):
    return v if isinstance(v,(int,float)) and not isinstance(v,bool) and v>=0 else None
def epoch(text):
    try: return dt.datetime.fromisoformat(text.replace('Z','+00:00')).timestamp()
    except (ValueError, TypeError, AttributeError): return None
def vector(d):
    if not isinstance(d,dict):return None
    if not any(numeric(d.get(k)) is not None for k in FIELDS):return None
    return tuple(int(numeric(d.get(k)) or 0) for k in FIELDS)
def cache_percent(cached,inp):
    return round(100*cached/inp,2) if inp else None
def digest(s):return hashlib.sha256(s.encode('utf-8')).hexdigest()
def source_files(root,earliest):
    """Pick one representative per rollout basename (active + raw preferred)."""
    selected={}
    for sub in ('archived_sessions','sessions'):
        for path in (pathlib.Path(root)/sub).rglob('*.jsonl*'):
            if not path.name.endswith(('.jsonl','.jsonl.zst')):continue
            try: st=path.stat()
            except OSError:continue
            if st.st_mtime<earliest: continue
            name=path.name.removesuffix('.zst')
            rank=(sub=='sessions',path.name.endswith('.jsonl'),st.st_mtime)
            if name not in selected or rank>selected[name][0]:selected[name]=(rank,path)
    return [p for _,p in sorted(selected.values(),key=lambda v:v[0][2],reverse=True)]
def normalized_quota(value,ts):
    if not isinstance(value,dict) or value.get('limit_id') not in (None,'codex'):return None
    result={'ts':ts}
    for candidate in ('primary','secondary'):
        w=value.get(candidate)
        if not isinstance(w,dict):continue
        for label,mins in WINDOWS.items():
            if w.get('window_minutes')==mins and numeric(w.get('used_percent')) is not None:
                r=numeric(w.get('resets_at'))
                result[label]={'used_percent':float(w['used_percent']),'resets_at':r,'window_minutes':mins}
    return result if len(result)>1 else None
def quota_view(snap,now,stale_seconds=1200):
    out={'ts':snap.get('ts') if snap else None,'week':None,'five':None,'stale':True}
    if not snap:return out
    out['stale']=now-snap['ts']>stale_seconds
    for name,mins in WINDOWS.items():
        d=snap.get(name)
        if not d:continue
        used=d['used_percent']; reset=d.get('resets_at')
        expired=reset is None or now>=reset
        out[name]={'used':used if not expired else None,'remaining':max(0,100-used) if not expired else None,
                   'last_used':used,'reset':reset,'window_minutes':mins,'expired':expired}
    return out
def periods(now,quota,tz=None):
    local=dt.datetime.fromtimestamp(now,tz)
    day=local.replace(hour=0,minute=0,second=0,microsecond=0)
    week=day-dt.timedelta(days=day.weekday())
    result={'today':(day.timestamp(),now),'calendar_week':(week.timestamp(),now),'last7':(now-7*86400,now)}
    w=quota.get('week') if quota else None
    if w and not w['expired'] and w['reset'] is not None:
        result['quota']=(w['reset']-w['window_minutes']*60,now)
    return result
class Store:
    def __init__(self,path):
        self.conn=sqlite3.connect(str(path),timeout=5)
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.execute('PRAGMA synchronous=NORMAL')
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS events(k TEXT PRIMARY KEY,ts REAL NOT NULL,session TEXT NOT NULL,model TEXT NOT NULL,inp INTEGER NOT NULL,cached INTEGER NOT NULL,out INTEGER NOT NULL,reason INTEGER NOT NULL,cache_write INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS evt_time ON events(ts);
        CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY,offset INTEGER NOT NULL,size INTEGER NOT NULL,mtime REAL NOT NULL,state TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS quota(k TEXT PRIMARY KEY,ts REAL NOT NULL,data TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS quota_time ON quota(ts);
        """)
    def close(self):self.conn.close()
    def latest_quota(self):
        row=self.conn.execute('SELECT data FROM quota ORDER BY ts DESC LIMIT 1').fetchone()
        return json.loads(row[0]) if row else None
    def scan_file(self,path,stop=None):
        path=pathlib.Path(path)
        st=path.stat(); key=str(path); compressed=path.name.endswith('.zst')
        old=self.conn.execute('SELECT offset,size,mtime,state FROM files WHERE path=?',(key,)).fetchone()
        if old and st.st_size==old[1] and st.st_mtime==old[2]:return 0
        state={'session':digest(path.name.removesuffix('.zst')),'model':'未记录模型','turn':None,'prev':None}
        offset=0
        if not compressed and old and st.st_size>=old[0] and st.st_size>=old[1]:
            offset=old[0];state=json.loads(old[3])
        if compressed:
            from compression import zstd
            f=zstd.open(path,'rb')
        else:f=path.open('rb')
        count=0
        try:
            if offset:f.seek(offset)
            while True:
                if stop and stop():break
                raw=f.readline()
                if not raw: break
                if not raw.endswith(b'\n'):break
                offset+=len(raw)
                m=TYPE_RE.match(raw[:256])
                if not m:continue
                kind=m.group(1)
                if kind==b'session_meta':
                    s=SESSION_RE.search(raw[:1024])
                    if s:state['session']=digest(s.group(1).decode('ascii'))
                    continue
                if kind==b'turn_context':
                    s=MODE_RE.search(raw)
                    state['model']=s.group(1).decode('ascii') if s else '未记录模型'
                    a=TURN_RE.search(raw)
                    state['turn']=a.group(1).decode('ascii') if a else None
                    continue
                # Reject everything except token_count; no prompt/message payload decoding.
                if not TOKEN_RE.search(raw[:512]):continue
                try:d=json.loads(raw)
                except (UnicodeDecodeError,ValueError):continue
                if d.get('type')!='event_msg':continue
                payload=d.get('payload',{})
                if payload.get('type')!='token_count':continue
                ts=epoch(d.get('timestamp'))
                if ts is None:continue
                q=normalized_quota(payload.get('rate_limits'),ts)
                if q:
                    qtext=json.dumps(q,separators=(',',':'))
                    self.conn.execute('INSERT OR IGNORE INTO quota VALUES(?,?,?)',(digest(qtext),ts,qtext))
                info=payload.get('info') or {};total=vector(info.get('total_token_usage'));last=vector(info.get('last_token_usage'))
                prev=tuple(state['prev']) if state.get('prev') is not None else None
                delta=None
                if total is not None:
                    if prev is not None and total==prev:continue
                    if prev is not None and all(a>=b for a,b in zip(total,prev)):
                        delta=tuple(a-b for a,b in zip(total,prev))
                    elif last is not None:delta=last
                    elif prev is None:delta=total
                    # reset with no last is ambiguous; skip rather than invent consumption.
                    state['prev']=list(total)
                elif last is not None:
                    delta=last
                    # Subsequent cumulative totals shouldn't double count explicit last.
                    if prev is not None:state['prev']=[a+b for a,b in zip(prev,last)]
                if not delta or not any(delta):continue
                inp,cached,out,reason,write=delta
                # Raw recorded model; never infer a server-side routing alias.
                identity=state['turn'] or state['session']
                event_key=digest(json.dumps([identity,ts,list(total) if total is not None else None,list(delta)],separators=(',',':')))
                cur=self.conn.execute('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?,?)',(event_key,ts,state['session'],state['model'],inp,cached,out,reason,write))
                count+=cur.rowcount
            # A compressed or partial file may be rescanned; event uniqueness prevents double-counting.
            done_size=st.st_size
            done_mtime=st.st_mtime
            if stop and stop():
                if compressed: return count # do not checkpoint interrupted compressed scan
                done_size=offset;done_mtime=0
            elif not compressed and offset<st.st_size:
                done_size=offset;done_mtime=0
            self.conn.execute('INSERT OR REPLACE INTO files VALUES(?,?,?,?,?)',(key,offset,done_size,done_mtime,json.dumps(state,separators=(',',':'))))
            self.conn.commit()
        finally:f.close()
        return count
    def report(self,start,end):
        rows=self.conn.execute('SELECT model,SUM(inp),SUM(cached),SUM(out),SUM(reason),SUM(cache_write),COUNT(*) FROM events WHERE ts>=? AND ts<=? GROUP BY model ORDER BY SUM(inp)+SUM(out) DESC,model',(start,end))
        return [dict(zip(('model','input','cached','output','reasoning','cache_write','requests'),r)) for r in rows]
    def stats(self):
        r=self.conn.execute('SELECT COUNT(*),MIN(ts),MAX(ts) FROM events').fetchone()
        return {'events':r[0],'oldest':r[1],'latest':r[2],'files':self.conn.execute('SELECT COUNT(*) FROM files').fetchone()[0]}
