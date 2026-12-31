"""Deterministic contract tests. Synthetic inputs; nothing here certifies a live data source."""
import unittest,tempfile,datetime as dt,json
from pathlib import Path
from unittest.mock import patch
from investpilot.data.domain import *
from investpilot.data.store import Store
from investpilot.server.application import Service
from investpilot.data.providers import result,record
from investpilot.data.sse import lookup
class EvidenceTests(unittest.TestCase):
    I='SSE:600000:stock'; T=dt.datetime(2025,7,1,9,tzinfo=UTC)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.db=Store(Path(self.tmp.name)/'data.db')
    def row(self,k='quote',**x):
        row=dict(source='手工测试专用，不是行情',source_ref='file:fixture.json',instrument=self.I,kind=k,date='2025-06-30',data=dict(close='10.123456',volume='0',suspended=False,adjustment='unadjusted'));row.update(x);return row
    def put(self,*r,after=0):return self.db.ingest(dict(authorized=True,records=list(r)),self.T+timedelta(seconds=after))
    def state(self,k='quote',i=None,d='2025-06-30',after=30):
        return self.db.read(i or self.I,k,d,stamp(self.T+timedelta(seconds=after)))
    def test_exact_original(self):
        r=self.row();self.put(r);x=self.state()['latest'];self.assertEqual(x['data']['close'],'10.123456');self.assertEqual(x['original'],r['data']);self.assertEqual(x['data']['units'],'CNY/股；成交量：股')
    def test_same_code_different_types_do_not_mix(self):
        i='SZSE:000001:stock';j='CNFUND:000001:fund';self.put(self.row(instrument=i),self.row('nav',instrument=j,data={'nav':'1.234'}))
        self.assertEqual(self.state(i=i)['latest']['data']['close'],'10.123456');self.assertEqual(self.state('nav',j)['latest']['data']['nav'],'1.234')
    def test_invalid_symbols_unpublished_and_units(self):
        for change in [dict(instrument='X:600000:stock'),dict(instrument='SSE:6:stock'),dict(published_at='2025-07-01'),dict(published_at='2025-09-01T12:00:00Z'),dict(source_ref='javascript:prompt(1)'),dict(mode='network'),dict(fetched_at='2025-01-01T00:00:00Z'),dict(data={'close':0,'adjustment':'unadjusted','suspended':False}),dict(data={'close':'1.00','adjustment':'unadjusted','suspended':True,'volume':1}),dict(data={'close':'NaN','adjustment':'unadjusted','suspended':False})]:
            with self.subTest(change=change),self.assertRaises(Invalid):self.put(self.row(**change))
        self.assertIsNone(self.state()['latest'])
    def test_schema_unknown_atomic(self):
        with self.assertRaises(Invalid):self.db.ingest(dict(authorized=True,schema_version=999,records=[self.row()]),self.T)
        with self.assertRaises(Invalid):self.put(self.row(),self.row('disclosure'))
        self.assertIsNone(self.state()['latest'])
    def test_dedupe_on_restart(self):
        self.assertEqual(self.put(self.row())['inserted'],1);self.db=Store(self.db.path);self.assertEqual(self.put(self.row(),after=10)['duplicates'],1);self.assertEqual(len(self.state()['history']),1);self.assertEqual(len(self.state()['attempts']),2)
    def test_revisions_asof(self):
        p=dict(metric='净利润',unit='万元',basis='合并累计',value='-45')
        r=self.row('financial',data=p,published_date='2025-07-01');self.put(r)
        self.put(dict(r,data={**p,'value':'-15'}),after=20)
        self.assertIsNone(self.state('financial',after=-1)['latest'])
        self.assertEqual(self.state('financial',after=10)['latest']['data']['value'],'-45')
        x=self.state('financial');self.assertEqual(x['latest']['data']['value'],'-15');self.assertEqual(len(x['revisions']),2)
        self.assertEqual(x['latest']['published_date'],'2025-07-01');self.assertIsNone(x['latest']['published_at'])
    def test_announcements_same_title_different_id(self):
        v=dict(title='同题不同公告',document_ref='file:notice.pdf')
        r=self.row('announcement',event_id='x',data=v);self.put(r,r,dict(r,event_id='y'))
        self.assertEqual(len(self.state('announcement')['history']),2)
    def test_fund_disclosure_not_real_time_holdings(self):
        i='CNFUND:000001:fund';r=self.row('disclosure',instrument=i,event_id='filing1',data=dict(title='测试报告',document_ref='file:a.pdf',coverage='前十，不完整',period_end='2025-03-31'))
        self.put(r);self.assertEqual(self.state('disclosure',i)['latest']['data']['period_end'],'2025-03-31');self.assertIsNone(self.state('disclosure',i,d='2025-04-01')['latest'])
    def test_zero_volume_is_not_suspension(self):
        self.put(self.row());self.assertEqual(self.state()['status'],'available')
    def test_suspended_and_last_usable(self):
        self.put(self.row(date='2025-06-29'));self.put(self.row(data={'close':'10.123456','preclose':'10.123456','volume':'0','suspended':True,'adjustment':'unadjusted'}))
        s=self.state();self.assertEqual(s['status'],'suspended');self.assertEqual(s['last_valid']['date'],'2025-06-29')
    def test_old_nav_is_stale(self):
        i='CNFUND:000001:fund';self.put(self.row('nav',instrument=i,data={'nav':'1.5','accumulated_nav':'1.1'}));self.assertEqual(self.state('nav',i,'2025-07-01')['status'],'stale')
    def test_calendar_does_not_guess_open(self):
        self.put(self.row('calendar',data={'is_open':False}));self.assertEqual(self.state()['status'],'closed');self.assertEqual(self.state(d='2025-06-28')['status'],'unknown')
    def test_future_announced_calendar_not_future_quote(self):
        d='2027-01-01';self.put(self.row('calendar',date=d,data={'is_open':False},published_date='2025-07-01'))
        self.assertEqual(self.state('calendar',d=d)['status'],'closed')
        with self.assertRaises(Invalid):self.state(d=d)
    def test_failure_does_not_wipe_cache(self):
        self.put(self.row());self.db.apply([],[(self.I,'quote','2025-06-30','baostock','network','error','链路断开')],stamp(self.T+timedelta(seconds=10)))
        s=self.state();self.assertEqual(s['status'],'error');self.assertEqual(s['last_valid']['data']['close'],'10.123456')
        self.put(self.row(),after=20);s=self.state();self.assertEqual(s['status'],'available');self.assertEqual(s['source_issues'][0]['provider'],'baostock')
    def test_no_order_api(self):
        s=Service(self.db);status,_=s.dispatch('POST','/api/data/order',{},dict(host='localhost:7777'),b'',['localhost:7777']);self.assertEqual(status,404)
    def test_cors_rebind_and_token(self):
        service=Service(self.db);h={'host':'127.0.0.1:1','content-type':'application/json'};hosts=[h['host']]
        def call(h):return service.dispatch('POST','/api/data/import',{},h,b'{}',hosts)[0]
        self.assertEqual(call(h),403);self.assertEqual(call(dict(h,host='attacker.test')),403);self.assertEqual(call(dict(h,origin='https://different.test')),403);h['x-investpilot-token']=service.token;self.assertEqual(call(h),422)
    def test_official_parser_outside_is_unknown(self):
        raw='2026年休市安排：10月1日（星期四）至10月7日（星期三）休市，10月8日（星期四）起照常开市。'.encode()
        self.assertIs(lookup(raw,date(2026,10,2)),False);self.assertIs(lookup(raw,date(2026,10,8)),True);self.assertIsNone(lookup(raw,date(2026,10,9)))


    def test_network_reactivation_and_file_replay_diff(self):
        r=self.row()
        for n,value in enumerate(('10','11','10')):
            t=stamp(self.T+timedelta(seconds=n*10));m=normalized(dict(r,data={**r['data'],'close':value}),t,'network','baostock');self.db.apply([m],[],t)
        self.assertEqual([self.state(after=n)['latest']['data']['close'] for n in (1,11,21)],['10','11','10'])
        for n,value in enumerate(('10','11','10')):
            self.put(dict(r,data={**r['data'],'close':value}),after=30+n*10)
        self.assertEqual(self.state(after=52)['latest']['data']['close'],'11')
    def test_ak_requires_supported_namespace(self):
        from investpilot.data.providers import capabilities,ak
        self.assertNotIn('akshare',capabilities('SZSE:510300:etf','quote'))
        with self.assertRaises(Invalid):ak(None,'SZSE:510300:etf','quote','2025-06-30')
        self.assertIn('akshare',capabilities('SSE:510300:etf','quote'))
