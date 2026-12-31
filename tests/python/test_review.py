import json,tempfile,unittest
from pathlib import Path
from datetime import timedelta
from investpilot.server.application import Service
from investpilot.data.store import Store
from investpilot.data.domain import stamp,now,CST
from investpilot.backup.snapshots import transfer as backup
from backup_fixture import previous_backup
old_backup = previous_backup(7)
I='SSE:699999:stock';J='SSE:599999:etf'
class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.d=Path(self.t.name)/'data';self.s=Service(Store(self.d/'evidence.sqlite3'))
        self.rec=dict(instrument=I,reason='QA reason',horizon_days=30,expected_return_source='QA assumption',max_loss_fraction=.1,invalidation='QA invalidation',exit='QA exit')
    def raw(self,n,r):return self.s.dispatch('POST','/api/review/'+n,{},dict(host='localhost',**{'content-type':'application/json','x-investpilot-token':self.s.token}),json.dumps(r).encode(),{'localhost'})
    def call(self,n,**req):
        c,r=self.raw(n,req);self.assertEqual(c,200,r);return r
    def ledger(self,*raw):
        rs=[dict(account='QA',source='QA synthetic',**r) for r in raw];a=self.s.assets.ledger.batch(rs);return self.s.assets.ledger.batch(rs,a['digest'])
    def create(self,rec):
        p=self.call('journal-preview',record=rec);return self.call('journal-save',record=rec,digest=p['digest'],authorized=True)['journal']
    def test_empty_unknown(self):
        self.assertTrue(all(x['status']=='unknown' for x in self.call('health')['items']))
        q=self.call('check',instrument=I,amount=5,thresholds={'max_weight':.2,'max_related_weight':.1,'recent_rise':.2})
        self.assertTrue(all(x['status']=='unknown' for x in q['checks']));self.assertEqual(len(q['checks']),6)
    def test_journal_immutable_parent_and_auth(self):
        p=self.call('journal-preview',record=self.rec)
        self.assertEqual(self.raw('journal-save',dict(record=self.rec,digest=p['digest'],authorized=False))[0],422)
        self.assertEqual(self.raw('journal-save',dict(record=dict(self.rec,reason='changed'),digest=p['digest'],authorized=True))[0],422)
        r=self.create(self.rec);z=self.create(dict(self.rec,reason='revision',parent_id=r['id']))
        self.assertEqual(z['previous_id'],r['id']);self.assertEqual(self.call('journal',id=r['id'])['journal'],r)
        self.assertEqual(self.raw('journal-preview',dict(record=dict(self.rec,instrument=J,parent_id=r['id'])))[0],422)
    def test_journal_embedded_check_unknown_user_answers(self):
        q=dict(instrument=I,amount=10,thresholds={'max_weight':.2,'max_related_weight':.2,'recent_rise':.1})
        z=self.create(dict(self.rec,check=q));checks={e['id']:e for e in z['snapshot']['checks']}
        self.assertEqual(checks['news']['status'],'unknown');self.assertEqual(checks['plan']['status'],'unknown')
    def example(self,more=()):
        self.ledger(dict(type='cash_open',date='2020-01-01',amount='1000'),
          dict(type='buy',date='2020-01-01',instrument=I,qty='50',price='10',fee='0',industry='QA sector'),
          dict(type='mark',date='2020-01-01',instrument=I,price='10'),
          dict(type='benchmark',date='2020-01-01',price='100'),
          dict(type='sell',date='2020-01-02',instrument=I,qty='25',price='11',fee='5'),
          dict(type='mark',date='2020-01-03',instrument=I,price='12'),
          dict(type='benchmark',date='2020-01-03',price='110'),*more)
    def test_exact_no_action_comparison(self):
        self.example()
        r=self.call('review',start='2020-01-01',end='2020-01-03')['review']
        self.assertEqual(float(r['actual']['end']),1070);self.assertEqual(float(r['no_action']['end']),1100)
        self.assertAlmostEqual(float(r['benchmark']['return_']),.1)
        self.assertEqual(float(r['fee_sensitivity']['end_without_recorded_fees']),1075)
    def test_missing_and_splits_no_invented_comparison(self):
        self.example();r=self.call('review',start='2020-01-01',end='2020-01-04')['review'];self.assertIsNone(r['actual']['end']);self.assertIsNone(r['no_action']['end'])
        self.ledger(dict(type='split',date='2020-01-02',instrument=I,ratio='2'))
        r=self.call('review',start='2020-01-01',end='2020-01-03')['review'];self.assertIsNone(r['no_action']['end'])
    def test_offsetting_flows_not_return(self):
        self.example((dict(type='deposit',date='2020-01-02',amount='100'),dict(type='withdraw',date='2020-01-03',amount='100')))
        r=self.call('review',start='2020-01-01',end='2020-01-03')['review'];self.assertIsNone(r['actual']['return_']);self.assertIsNone(r['benchmark']);self.assertEqual(float(r['actual']['net_change']),70)
    def test_new_opening_wealth_not_investment_gain(self):
        self.example()
        self.ledger(dict(type='opening',date='2020-01-02',instrument=J,qty='2'),dict(type='mark',date='2020-01-03',instrument=J,price='100'))
        r=self.call('review',start='2020-01-01',end='2020-01-03')['review'];self.assertIsNone(r['actual']['net_change']);self.assertIsNone(r['no_action']['end'])
    def test_saved_health(self):
        h=self.call('health');self.assertEqual(self.call('health-original',id=h['id'])['health'],h)
    def test_health_and_precheck_exact(self):
        dt=now().astimezone(CST).date().isoformat()
        self.ledger(dict(type='cash_open',date=dt,amount='1000'),dict(type='buy',date=dt,instrument=I,qty='20',price='10',industry='QA sector'),dict(type='mark',date=dt,instrument=I,price='10'))
        r={x['id']:x for x in self.call('health')['items']};self.assertAlmostEqual(r['cash']['value'],.8);self.assertAlmostEqual(r['single']['value'],.2);self.assertAlmostEqual(r['industry']['value'],.2)
        q=self.call('check',instrument=I,amount=300,thresholds={'max_weight':.4,'max_related_weight':.1,'recent_rise':.15},news_only=True,plan_conflict=False)
        by={x['id']:x for x in q['checks']};self.assertAlmostEqual(by['weight']['value'],.5);self.assertEqual(by['weight']['status'],'flag');self.assertEqual(by['news']['status'],'flag');self.assertEqual(by['plan']['status'],'clear')
    def test_scorecard_not_due_no_accuracy(self):
        p=self.s.lab.preview(dict(instrument=I,question='QA',mode='quick'));r=self.s.lab.dispatch('POST','research',{},dict(p['request'],digest=p['digest'],external=False))['report']
        rows=self.call('scorecard')['rows'];self.assertEqual(rows[0]['id'],r['id']);self.assertTrue(all(x['status']=='not_due' and x['result'] is None for x in rows[0]['horizons']))
    def test_enabled_real_weekly_worker_no_duplicate(self):
        import time
        from datetime import datetime
        d=now().astimezone(CST);d=(d-timedelta(days=(d.weekday()-5)%7+7)).replace(hour=10,minute=0,second=1)
        m=self.s.monitor;m.clock_fn=lambda:d
        m.tick();self.assertFalse(self.s.review.list_kind('health'))
        m.dispatch('POST','settings',{},dict(enabled=True,local_notifications=True,quiet_start='22:00',quiet_end='07:30'))
        m.start();self.addCleanup(m.stop)
        for _ in range(40):
            if self.s.review.list_kind('health'):break
            time.sleep(.05)
        self.assertEqual(len(self.s.review.list_kind('health')),1)
        m.stop();m.start();time.sleep(1.1)
        self.assertEqual(len(self.s.review.list_kind('health')),1)
        self.assertIn('本周健康快照',m.state()['runs'][0]['detail'])
    def test_weekly_failure_logged(self):
        d=now().astimezone(CST);d=(d-timedelta(days=(d.weekday()-5)%7+7)).replace(hour=10,minute=0,second=1)
        m=self.s.monitor;m.clock_fn=lambda:d
        m.dispatch('POST','settings',{},dict(enabled=True,local_notifications=False,quiet_start='22:00',quiet_end='07:30'))
        m.weekly_health=lambda *args:(_ for _ in ()).throw(RuntimeError('QA'))
        m.tick()
        self.assertEqual(m.state()['runs'][0]['status'],'failed');self.assertFalse(self.s.review.list_kind('health'))
    def test_eight_backup_and_older_upgrade(self):
        j=self.create(self.rec);p=Path(self.t.name)
        backup('backup',self.d,p/'backup');backup('restore',p/'backup',p/'restored')
        a=Service(Store(p/'restored'/'evidence.sqlite3'));self.assertEqual(a.review.get(j['id'],'journal'),j)
        with self.assertRaises(ValueError):backup('restore',p/'backup',p/'restored')
        old_backup('backup',self.d,p/'old');old_backup('restore',p/'old',p/'older_restored')
        a=Service(Store(p/'older_restored'/'evidence.sqlite3'));self.assertFalse(a.review.list_kind('journal'));self.assertTrue((p/'older_restored'/'review-r8.sqlite3').is_file())
if __name__=='__main__':unittest.main()
