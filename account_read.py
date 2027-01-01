"""Official Codex CLI app-server read-only account usage; no credentials handled."""
import datetime as dt, json, os, pathlib, queue, subprocess, threading, time, shutil
def codex_binary():
    direct=shutil.which('codex.exe')
    if direct:return pathlib.Path(direct)
    root=pathlib.Path(os.environ.get('APPDATA',''))/'npm/node_modules/@openai/codex/node_modules'
    paths=list(root.glob('@openai/codex-win32-*/vendor/*/bin/codex.exe'))
    return paths[0] if paths else None
def sanitize_usage(response):
    s=response.get('summary') or {}
    def valid(v):return v if isinstance(v,int) and not isinstance(v,bool) and v>=0 else None
    buckets={}
    for row in response.get('dailyUsageBuckets') or []:
        try:d=dt.date.fromisoformat(row['startDate'])
        except (TypeError,ValueError,KeyError):continue
        n=valid(row.get('tokens'))
        if n is not None:buckets[d.isoformat()]=n
    return {'lifetime':valid(s.get('lifetimeTokens')),'peak':valid(s.get('peakDailyTokens')),'daily':buckets}
def codex_limit_snapshot(response):
    return (response.get('rateLimitsByLimitId') or {}).get('codex') or response.get('rateLimits') or {}
def sanitize_plan_type(response):
    # Only official explicit planType; no account identifiers or inferred tiers.
    value=codex_limit_snapshot(response).get('planType')
    return {'plus':'Plus','pro':'Pro','prolite':'Pro Lite','promax':'Pro Max','free':'Free','go':'Go','business':'Business','team':'Team','enterprise':'Enterprise','edu':'Edu'}.get(value) if isinstance(value,str) else None
def sanitize_limits(response):
    raw=codex_limit_snapshot(response)
    result={}
    for x in ('primary','secondary'):
        r=raw.get(x) or {};d=r.get('windowDurationMins');used=r.get('usedPercent');at=r.get('resetsAt')
        if isinstance(used,int) and 0<=used<=100 and d in (300,10080):
            result['week' if d==10080 else 'five']={'used':used,'remaining':100-used,'reset':at if isinstance(at,int) else None}
    return result
def read_account(timeout=12):
    exe=codex_binary()
    if not exe:return {'error':'cli_missing'}
    env=os.environ.copy()
    p=subprocess.Popen([str(exe),'app-server','--listen','stdio://'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        encoding='utf-8',errors='replace',text=True,bufsize=1,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env=env)
    q=queue.Queue()
    def reader():
        for line in p.stdout:
            try:x=json.loads(line)
            except (TypeError,ValueError):continue
            if isinstance(x,dict) and 'id' in x:q.put(x)
        q.put(None)
    t=threading.Thread(target=reader,daemon=True);t.start()
    deadline=time.monotonic()+timeout
    def send(m):p.stdin.write(json.dumps(m,separators=(',',':'))+'\n');p.stdin.flush()
    def ask(i,method,params):
        send({'jsonrpc':'2.0','id':i,'method':method,'params':params})
        while time.monotonic()<deadline:
            x=q.get(timeout=max(.05,deadline-time.monotonic()))
            if x is None:raise EOFError
            if x.get('id')==i:
                if 'error' in x:return None
                return x.get('result')
        raise TimeoutError
    data={}
    try:
        if ask(1,'initialize',{'clientInfo':{'name':'codex-usage-panel','title':'Local Usage Panel','version':'2.0'},'capabilities':{'experimentalApi':True,'explicitGatewayOauth':True}}) is None:return {'error':'initialize_failed'}
        send({'jsonrpc':'2.0','method':'initialized'})
        usage=ask(2,'account/usage/read',{})
        if usage is not None:data['usage']=sanitize_usage(usage)
        limits=ask(3,'account/rateLimits/read',{})
        if limits is not None:
            data['limits']=sanitize_limits(limits)
            data['plan']=sanitize_plan_type(limits)
        if not data:data['error']='no_usage_available'
    except (OSError,EOFError,TimeoutError,queue.Empty):data['error']='not_available'
    finally:
        try:p.stdin.close()
        except OSError:pass
        try:p.wait(timeout=2)
        except subprocess.TimeoutExpired:p.terminate()
        try:p.wait(timeout=2)
        except subprocess.TimeoutExpired:p.kill();p.wait()
        t.join(timeout=1)
    data['fetched']=time.time()
    return data
if __name__=='__main__':
    print(json.dumps(read_account(),ensure_ascii=False))
