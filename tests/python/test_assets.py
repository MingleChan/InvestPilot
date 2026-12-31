"""Local synthetic arithmetic fixtures, not observed market data or advice."""
import tempfile,unittest,base64,json,sqlite3
from pathlib import Path
from decimal import Decimal as D
from investpilot.data.domain import Invalid,stamp,now,normalized
from investpilot.data.store import Store
from investpilot.assets.service import Assets
from investpilot.assets.ledger import Ledger
from investpilot.assets.valuation import xirr
from backup_fixture import previous_backup
run = previous_backup(2)
I='SSE:600000:stock';DT='2024-01-02';T1='2024-01-03'
def row(t,dt=DT,a='A',**kw):return dict(type=t,date=dt,account=a,source='合成测试凭据',**kw)
class AssetsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'live';self.store=Store(self.path/'evidence.sqlite3');self.service=Assets(self.store);self.ledger=self.service.ledger
    def put(self,*rr):
        p=self.ledger.batch(list(rr));return self.ledger.batch(p['rows'],p['digest'])
    def state(self,d=DT,a=None):
        return self.service.dispatch('GET','state',dict(date=d,account=a),{})
    def test_empty(self):self.assertIsNone(self.state()['summary']['nav'])
    def test_buy_sell_fee_split(self):
        self.put(row('cash_open',amount=1000),row('buy',instrument=I,qty=10,price=10,fee=1),row('mark',instrument=I,price=11))
        a=self.state()['summary'];self.assertEqual((D(a['cash']),D(a['nav']),D(a['unrealized'])),(899,1009,9))
        self.put(row('sell',T1,instrument=I,qty=4,price=13,fee=2),row('dividend',T1,instrument=I,amount=3),row('split',T1,instrument=I,ratio=2),row('mark',T1,instrument=I,price='6.5'))
        s=self.state(T1);p=s['summary']['positions'][0]
        self.assertEqual([D(x) for x in [p['qty'],p['cost'],p['pnl'],s['summary']['realized'],s['summary']['cash'],s['summary']['nav'],s['returns']['net_profit']]],list(map(D,['12','60.60','17.40','9.60','952','1030','30'])))
    def test_price_unknown_no_zero(self):
        self.put(row('opening',qty='2.5',instrument=I));self.put(row('sell',T1,qty='0.5',price=2,instrument=I))
        st=self.state(T1);self.assertIsNone(st['summary']['cash']);self.assertIsNone(st['summary']['positions'][0]['cost']);self.assertIsNone(st['returns']['twr'])
    def test_twr(self):
        self.put(row('cash_open',amount='100'),row('buy',instrument=I,qty=10,price=10),row('deposit',T1,amount=100,pre_nav=110),row('mark',T1,instrument=I,price='8.9'))
        st=self.state(T1)['returns'];self.assertEqual(D(st['twr']),D('-0.01'));self.assertEqual(D(st['net_profit']),-11)
    def test_no_anchor(self):
        self.put(row('cash_open',amount=100),row('buy',instrument=I,qty=10,price=10),row('deposit',T1,amount=100),row('mark',T1,instrument=I,price='8.9'))
        self.assertIsNone(self.state(T1)['returns']['twr'])
    def test_zero_open_is_not_performance_inception(self):
        self.put(row('cash_open','2021-01-01',amount=0),row('deposit',DT,amount=100))
        re=self.state(T1)['returns'];self.assertEqual(re['start'],DT);self.assertEqual(re['days'],1);self.assertIsNone(re['annualized'])
    def test_xirr(self):
        self.assertAlmostEqual(float(xirr([('2023-01-01',D(-100)),('2024-01-01',D(110))])[0]),.1)
        self.assertIsNone(xirr([(DT,D(-100)),(T1,D(-25))])[0]);self.assertIsNone(xirr([(DT,D(-100)),(T1,D(250)),('2024-01-04',D(-150))])[0])
    def test_transfer_between_scopes(self):
        self.put(row('cash_open',amount=200),row('transfer',T1,amount=60,to='B'))
        for ac,expect in [('A',140),('B',60),(None,200)]:
            s=self.state(T1,ac);self.assertEqual(D(s['summary']['nav']),expect);self.assertEqual(D(s['returns']['net_profit']),0)
    def test_atomic_idempotency(self):
        rows=[row('cash_open',amount=100),row('buy',instrument=I,qty=20,price=10)]
        with self.assertRaises(Invalid):self.put(*rows)
        self.assertFalse(self.state()['events']);p=self.ledger.batch(rows[:1]);self.assertFalse(self.state()['events'])
        with self.assertRaises(Invalid):self.ledger.batch([row('cash_open',amount=99)],p['digest'])
        self.ledger.batch(p['rows'],p['digest']);self.assertTrue(self.ledger.batch(p['rows'],p['digest'])['duplicate']);self.assertEqual(len(self.state()['events']),1)
    def test_cancel_respects_dependents(self):
        self.put(row('cash_open',amount=100),row('buy',instrument=I,price=10,qty=2))
        with self.assertRaises(Invalid):self.ledger.cancel(self.state()['events'][0]['id'],'测试')
        self.assertEqual(len(self.state()['events']),2)
    def test_namespace_negative_currency_future(self):
        for r in [row('buy',instrument=I,qty=1,price=1),row('split',instrument=I,ratio=0),row('cash_open',currency='USD',amount=10),row('cash_open','2999-01-01',amount=5),row('opening',instrument='600000',qty=10)]:
            with self.subTest(row=r),self.assertRaises(Invalid):self.put(r)
    def test_file_records_not_adjusted_or_network(self):
        self.put(row('cash_open',amount=50),row('buy',instrument=I,qty=5,price=10))
        def evidence(px,adjust):return dict(kind='quote',instrument=I,date=DT,source='QA',source_ref='file:qa.csv',data=dict(close=px,adjustment=adjust,suspended=False))
        self.store.ingest(dict(authorized=True,records=[evidence(888,'forward')]))
        at=stamp(now());rr=normalized(evidence(999,'unadjusted'),at,'network','akshare');self.store.apply([rr],[(I,'quote',DT,'akshare','network','available','合成测试')],at)
        self.assertIsNone(self.state()['summary']['nav'])
        self.store.ingest(dict(authorized=True,records=[evidence(12,'unadjusted')]))
        s=self.state()['summary'];self.assertEqual(D(s['nav']),60);self.assertTrue(s['positions'][0]['evidence']['version'])
        s2=self.state(T1)['summary'];self.assertIsNone(s2['nav']);self.assertEqual(s2['positions'][0]['evidence']['date'],DT)
    def test_schema_refuses(self):
        with self.ledger.conn() as db:db.execute('pragma user_version=99')
        with self.assertRaises(Invalid):Ledger(self.ledger.path)
    def test_backup_restore(self):
        self.put(row('cash_open',amount=19));root=Path(self.tmp.name);run('backup',self.path,root/'backup');run('restore',root/'backup',root/'restored')
        s=Assets(Store(root/'restored'/'evidence.sqlite3'));self.assertEqual(D(s.dispatch('GET','state',{'date':DT},{})['summary']['nav']),19)
        with self.assertRaises(ValueError):run('restore',root/'backup',self.path)
        m=root/'backup'/'backup.json';j=json.loads(m.read_text());j['files']['assets-r2.sqlite3']='0'*64;m.write_text(json.dumps(j))
        with self.assertRaises(ValueError):run('restore',root/'backup',root/'tamper')
        self.assertFalse((root/'tamper').exists())
    def test_import_preview(self):
        data='type,account,date,source,amount\ncash_open,A,2024-01-02,local,50\n'.encode()
        p=self.service.dispatch('POST','decode',{},dict(filename='test.csv',base64=base64.b64encode(data).decode()));self.assertEqual(p['rows'][0]['amount'],'50');self.assertFalse(self.state()['events'])
if __name__=='__main__':unittest.main()
