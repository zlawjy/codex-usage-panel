import unittest, tempfile, pathlib, json, datetime as dt, sys
try:
    from usage import Store, source_files, quota_view, periods, cache_percent
except ImportError:
    Store=None
UTC=dt.timezone.utc
T=dt.datetime(2025,3,5,1,10,tzinfo=UTC).timestamp()
def usage(i,c,o,r=0):
    return dict(input_tokens=i,cached_input_tokens=c,output_tokens=o,reasoning_output_tokens=r,total_tokens=i+o,cache_write_input_tokens=0)
def row(typ,payload,ts=T):
    return json.dumps({'timestamp':dt.datetime.fromtimestamp(ts,UTC).isoformat(),'ordinal':20,'type':typ,'payload':payload},separators=(',',':'))+'\n'
def meta(session):return row('session_meta',{'id':session,'base_instructions':'SECRET-NEVER-STORE'})
def turn(turn_id,model,ts=T):return row('turn_context',{'turn_id':turn_id,'model':model,'other_context':'SECRET-NEVER-STORE'},ts)
def token(total=None,last=None,ts=T,rate=None):
    return row('event_msg',{'type':'token_count','info':{'total_token_usage':total,'last_token_usage':last},'rate_limits':rate},ts)
def quota(week=5,reset=T+604800,five=None):
    return {'limit_id':'codex','primary':{'window_minutes':10080,'used_percent':week,'resets_at':reset},'secondary':five}
@unittest.skipIf(Store is None,'implementation not present')
class UsageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.dir=pathlib.Path(self.tmp.name); self.db=Store(self.dir/'index.db');self.addCleanup(self.db.close)
    def test_aggregate_deltas_duplicates_models(self):
        f=self.dir/'rollout-a.jsonl'; f.write_text(meta('s1')+turn('a','A')+token(usage(100,60,10,3),usage(100,60,10,3))+token(usage(100,60,10,3),usage(100,60,10,3),T+1)+turn('b','B',T+2)+token(usage(150,90,25,5),usage(50,30,15,2),T+3),encoding='utf-8')
        self.db.scan_file(f); report=self.db.report(T-1,T+10)
        self.assertEqual([(r['model'],r['input'],r['cached'],r['output'],r['reasoning']) for r in report],[('A',100,60,10,3),('B',50,30,15,2)])
        self.assertEqual(cache_percent(90,150),60.0)
    def test_weighted_cache_rate_not_mean(self):
        f=self.dir/'rollout-weighted.jsonl'
        f.write_text(meta('s1')+turn('a','A')+token(usage(100,90,5),usage(100,90,5))+turn('b','B',T+2)+token(usage(1000,180,20),usage(900,90,15),T+3),encoding='utf8')
        rows=self.db.scan_file(f); rows=self.db.report(T-1,T+10)
        self.assertEqual(cache_percent(sum(r['cached'] for r in rows),sum(r['input'] for r in rows)),18.0)
        self.assertEqual([cache_percent(r['cached'],r['input']) for r in rows],[10.0,90.0])
    def test_incremental_keeps_turn_state_and_waits_partial(self):
        f=self.dir/'rollout-b.jsonl'; txt=meta('s1')+turn('a','A')+token(usage(100,60,10),usage(100,60,10))
        f.write_text(txt,encoding='utf-8'); self.db.scan_file(f)
        y=token(usage(160,80,20),usage(60,20,10),T+1)
        with f.open('a',encoding='utf-8') as h:h.write(y[:40])
        self.db.scan_file(f); self.assertEqual(self.db.report(T-1,T+10)[0]['input'],100)
        with f.open('a',encoding='utf-8') as h:h.write(y[40:])
        self.db.scan_file(f);self.db.scan_file(f); self.assertEqual(self.db.report(T-1,T+10)[0]['input'],160)
    def test_copied_history_global_event_identity(self):
        f=self.dir/'rollout-a.jsonl'; g=self.dir/'rollout-copy.jsonl'
        shared=turn('a','A')+token(usage(100,50,10),usage(100,50,10))
        f.write_text(meta('s1')+shared,encoding='utf-8');g.write_text(meta('s2')+shared+turn('b','B',T+1)+token(usage(130,70,12),usage(30,20,2),T+2),encoding='utf-8')
        self.db.scan_file(f);self.db.scan_file(g);self.assertEqual(sum(r['input'] for r in self.db.report(T-1,T+10)),130)
    def test_reset_and_missing_fields(self):
        f=self.dir/'rollout.jsonl'
        f.write_text(meta('s1')+turn('a','A')+token(usage(100,50,10),usage(10,5,1))+turn('b','B',T+2)+token(usage(10,8,1),usage(10,8,1),T+2)+token(None,usage(5,1,1),T+3)+token(None,None,T+4),encoding='utf-8')
        self.db.scan_file(f);self.assertEqual(sum(r['input'] for r in self.db.report(T-1,T+10)),25)
        self.assertEqual(cache_percent(0,0),None)
    def test_quota_independently_refreshes_even_duplicate_usage(self):
        f=self.dir/'rollout.jsonl'
        f.write_text(meta('s1')+turn('a','A')+token(usage(100,50,10),usage(100,50,10),T,quota())+token(usage(100,50,10),usage(100,50,10),T+1,quota(7)),encoding='utf-8')
        self.db.scan_file(f);v=quota_view(self.db.latest_quota(),T+2)
        self.assertEqual(v['week']['used'],7);self.assertEqual(v['week']['remaining'],93)
        self.assertIsNone(v['five'])
        v=quota_view(self.db.latest_quota(),T+604801);self.assertIsNone(v['week']['remaining'])
        self.assertEqual(self.db.report(T-1,T+10)[0]['input'],100)
    def test_quota_and_calendar_ranges_separate(self):
        v=quota_view({'ts':T,'week':{'used_percent':10,'resets_at':T+604800,'window_minutes':10080}},T+2)
        p=periods(T+24,v,UTC); self.assertEqual(p['quota'][0],T)
        self.assertNotEqual(p['calendar_week'][0],p['quota'][0])
        self.assertEqual(p['today'][0],dt.datetime(2025,3,5,tzinfo=UTC).timestamp())
    def test_raw_and_archive_not_duplicate(self):
        root=self.dir; (root/'sessions').mkdir(); (root/'archived_sessions').mkdir()
        for d in ['sessions','archived_sessions']:(root/d/'rollout-same.jsonl').write_text('')
        (root/'sessions'/'rollout-same.jsonl.zst').write_bytes(b'')
        paths=source_files(root,0); self.assertEqual(len(paths),1);self.assertEqual(paths[0].parent.name,'sessions');self.assertEqual(paths[0].suffix,'.jsonl')
    def test_private_text_never_persisted(self):
        f=self.dir/'rollout.jsonl'
        f.write_text(meta('s1')+turn('a','A')+row('response_item',{'role':'user','content':[{'text':'SECRET-NEVER-STORE'}]})+token(usage(100,50,10),usage(100,50,10)),encoding='utf-8')
        self.db.scan_file(f); self.assertNotIn(b'SECRET-NEVER-STORE',(self.dir/'index.db').read_bytes())
if __name__=='__main__':
    if Store is None:raise SystemExit('RED: usage module not implemented')
    unittest.main(verbosity=2)

