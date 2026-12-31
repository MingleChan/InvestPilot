import json,tempfile,time,unittest
from pathlib import Path
from datetime import datetime,timedelta
from investpilot.data.domain import now,CST,stamp
from investpilot.data.store import Store
from investpilot.server.application import Service
from investpilot.monitor.monitor import DEFAULT,quiet,SCHEDULE
from backup_fixture import previous_backup
backup = previous_backup(5)
I='SSE:699999:stock';J='CNFUND:999999:fund'
class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.dir=Path(self.tmp.name)/'data';self.s=Service(Store(self.dir/'evidence.sqlite3'))
        self.m=self.s.monitor;self.addCleanup(self.m.stop);self.t=now();self.m.clock_fn=lambda:self.t
    def call(self,name,**req):
        c,r=self.s.dispatch('POST','/api/monitor/'+name,{},dict(host='localhost',**{'x-investpilot-token':self.s.token,'content-type':'application/json'}),json.dumps(req).encode(),{'localhost'})
        self.assertEqual(c,200,r);return r
    def quote(self,px,from_='QA',d=None):
        self.s.store.ingest({'records':[dict(instrument=I,kind='quote',date=d or self.t.astimezone(CST).date().isoformat(),source=from_,source_ref='file:QA.json',published_at=stamp(self.t),data=dict(close=str(px),adjustment='unadjusted',suspended=False))],'authorized':True},self.t)
    def watch(self,**kw):
        return self.call('watch',instrument=I,kind='price_above',threshold=10,**kw)['watches'][0]
    def state(self):return self.m.state()
    def run_at(self):return self.call('run')
    def test_defaults_and_auth(self):
        self.assertFalse(self.state()['settings']['enabled']);self.assertEqual(len(self.state()['schedule']),10)
        self.assertEqual(self.s.dispatch('POST','/api/monitor/run',{},dict(host='localhost'),b'{}',{'localhost'})[0],403)
        self.assertEqual([x['state'] for x in self.state()['channel_states']][1:],['unconfigured']*3)
    def test_dedup_quiet_and_read(self):
        self.watch();self.quote(11);q=self.run_at();self.assertEqual(len(q['events']),1);eid=q['events'][0]['id']
        self.t+=timedelta(seconds=1);q=self.run_at();self.assertEqual(len(q['events']),1)
        q=self.call('event-action',id=eid,action='read');self.assertEqual(q['events'][0]['state'],'read')
        self.assertEqual(len(self.call('digest',period='daily')['events']),1)
    def test_conflict_no_price_trigger(self):
        self.watch();self.quote(11,from_='One');self.quote(9,from_='Two');q=self.run_at()
        self.assertEqual([x['kind'] for x in q['events']],['conflict'])
    def test_conflict_does_not_hide_announcement(self):
        self.call('watch',instrument=I,kind='evidence')
        self.quote(11,from_='One');self.quote(9,from_='Two')
        self.s.store.ingest({'authorized':True,'records':[dict(instrument=I,kind='announcement',date=self.t.astimezone(CST).date().isoformat(),source='QA',source_ref='file:QA.json',event_id='QA announcement',published_at=stamp(self.t),data=dict(title='Synthetic announcement',document_ref='file:announcement.json'))]},self.t)
        self.assertEqual({x['kind'] for x in self.run_at()['events']},{'conflict','announcement'})
    def test_hysteresis(self):
        self.watch(hysteresis=.02,cooldown_minutes=1)
        self.t-=timedelta(days=8)
        self.quote(11);self.run_at()
        # One source version per business day: advance business date to exercise independently.
        self.t+=timedelta(days=1);self.quote(9.9);self.run_at()
        self.t+=timedelta(days=1);self.quote(10.1);self.assertEqual(len(self.run_at()['events']),1)
        self.t+=timedelta(days=1);self.quote(9);self.run_at()
        self.t+=timedelta(days=1);self.quote(11);self.assertEqual(len(self.run_at()['events']),2)
    def test_cross_midnight_quiet(self):
        cfg=DEFAULT;day=self.t.astimezone(CST).date()
        for h,m,v in ((23,0,True),(1,0,True),(7,29,True),(7,30,False),(12,0,False)):
            self.assertEqual(quiet(cfg,datetime.combine(day,datetime.min.time(),CST).replace(hour=h,minute=m)),v)
    def test_real_timer_and_idempotence(self):
        self.t=datetime.combine(self.t.astimezone(CST).date(),datetime.min.time(),CST).replace(hour=7,minute=30)
        self.call('settings',**dict(DEFAULT,enabled=True));self.m.start()
        for _ in range(40):
            if self.state()['runs']:break
            time.sleep(.05)
        self.assertEqual(len(self.state()['runs']),1);self.assertEqual(self.state()['runs'][0]['job'],'overnight')
        self.m.stop();self.m.start();time.sleep(1.1);self.assertEqual(len(self.state()['runs']),1)
    def test_missing_calendar_and_manual(self):
        self.call('settings',**dict(DEFAULT,enabled=True));self.t=self.t.astimezone(CST).replace(hour=9,minute=25);self.m.tick(self.t)
        self.assertEqual(self.state()['runs'][0]['status'],'blocked');self.assertEqual(self.run_at()['runs'][0]['status'],'complete')
    def test_fund_r4_evidence(self):
        r=dict(instrument=J,kind='nav',date=self.t.astimezone(CST).date().isoformat(),available_at=stamp(self.t-timedelta(seconds=1)),source_ref='file:QA.json',data=dict(unit_nav=1))
        # clock moved after import
        self.s.funds.store.ingest({'records':[r]},True);p=self.s.funds.store.ingest({'records':[r]},True);self.s.funds.store.ingest({'records':[r],'digest':p['digest'],'authorized':True},False)
        self.t=now();self.call('watch',instrument=J,kind='evidence');self.assertFalse(self.run_at()['events'])
    def test_backup(self):
        self.watch();self.run_at();p=Path(self.tmp.name);backup('backup',self.dir,p/'copy');backup('restore',p/'copy',p/'restored')
        m=Service(Store(p/'restored'/'evidence.sqlite3')).monitor;self.assertEqual(len(m.state()['events']),1)
if __name__=='__main__':unittest.main()
