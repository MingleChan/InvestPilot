"""Synthetic independent arithmetic examples, no external market data."""
import json, tempfile, unittest
from pathlib import Path
from datetime import date,timedelta
from investpilot.data.domain import Invalid
from investpilot.server.application import Service
from investpilot.data.store import Store as EvidenceStore
from backup_fixture import previous_backup
backup = previous_backup(4)
I='CNFUND:990001:fund';J='SSE:519999:etf';K='CNFUND:990003:fund';S='SSE:699999:stock';T='SZSE:099999:stock'
def row(k,d,data,i=I,a=None,src='file:authorized-QA.json'):
    return dict(instrument=i,kind=k,date=d,available_at=a or (d+'T20:00:00+08:00'),source_ref=src,data=data)
def profile(i=I,category='active',**kw):
    return row('profile','2020-01-01',dict(name='QA fixture',category=category,benchmark='independent index',peer_group='同口径测试',**kw),i)
def nav(d,x,i=I,**kw):return row('nav',d,dict(unit_nav=x,**kw),i)
class FundsTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)/'data';self.s=Service(EvidenceStore(self.folder/'evidence.sqlite3'))
        self.h={'host':'localhost','content-type':'application/json','x-investpilot-token':self.s.token}
    def req(self,n,body=None,h=None):
        return self.s.dispatch('POST' if body is not None else 'GET','/api/funds/'+n,{},h or self.h,json.dumps(body or {}).encode(),{'localhost'})
    def call(self,n,**body):
        c,r=self.req(n,body);self.assertEqual(c,200,r);return r
    def put(self,*rr):
        p=self.call('preview',records=rr);return self.call('import',records=rr,authorized=True,digest=p['digest'])
    def test_empty_and_local_only(self):
        self.assertEqual(self.req('catalog')[1]['instruments'],[])
        self.assertEqual(self.req('preview',{'records':[]},dict(self.h,origin='https://other.invalid'))[0],403)
        self.assertEqual(self.req('preview',{'records':[]},dict(self.h,**{'x-investpilot-token':'wrong'}))[0],403)
    def test_atomic_preview_dedup(self):
        r=profile();q=self.call('preview',records=[r]);self.assertEqual(self.req('catalog')[1]['instruments'],[])
        self.assertEqual(self.req('import',dict(records=[r],digest=q['digest'],authorized=False))[0],422)
        self.assertEqual(self.req('import',dict(records=[dict(r,source_ref='file:other')],digest=q['digest'],authorized=True))[0],422)
        self.assertEqual(self.put(r)['inserted'],1);self.assertEqual(self.put(r)['inserted'],0)
        self.assertEqual(self.req('preview',dict(records=[r,dict(r,data=dict(r['data'],name='different'))]))[0],422)
    def test_history_and_invalid(self):
        r=profile();self.put(r)
        self.assertIsNone(self.call('report',instrument=I,as_of='2020-01-05T00:00:00+08:00')['profile'])
        for change in ({'instrument':'990001'},{'currency':'USD'},{'available_at':'2020-01-01'},
                       {'available_at':'2019-01-01T00:00:00Z'},{'date':'2020-02-30'},{'source_ref':'file:/home/user/private.csv'}):
            self.assertEqual(self.req('preview',dict(records=[dict(r,**change)]))[0],422)
    def test_known19_no_renorm(self):
        self.put(row('portfolio','2020-01-01',{'holdings':[dict(instrument=S,weight=.15)]}),
                 row('portfolio','2020-03-01',{'holdings':[dict(instrument=S,weight=.1)]},J),
                 row('portfolio','2020-06-01',{'holdings':[dict(instrument=S,weight=.2)]},K))
        q=self.call('overlap',portfolio=[dict(instrument=j,weight=w) for j,w in ((S,.1),(I,.2),(J,.2),(K,.2))])
        self.assertAlmostEqual(q['known'][0]['weight'],.19);self.assertAlmostEqual(q['unknown_weight'],.81)
        self.assertEqual(len(q['known'][0]['components']),4);self.assertEqual(len(q['disclosures']),3);self.assertEqual(len(q['warnings']),2)
    def test_weights_fail_loud(self):
        self.assertEqual(self.req('overlap',dict(portfolio=[dict(instrument=I,weight=.6),dict(instrument=J,weight=.5)]))[0],422)
        self.assertEqual(self.req('overlap',dict(portfolio=[dict(instrument=I,weight=0),dict(instrument=I,weight=.2)]))[0],422)
        self.assertEqual(self.req('preview',dict(records=[row('portfolio','2020-01-01',{'holdings':[dict(instrument=J,weight=.2)]})]))[0],422)
    def test_nav_basis_not_assumed(self):
        self.put(nav('2020-01-01',1),nav('2020-01-02',.5))
        self.assertIsNone(self.call('report',instrument=I)['metrics']['cumulative_return'])
    def test_returns_and_recovery(self):
        self.put(profile(),*[nav('2020-01-0'+str(idx+1),v,total_return_index=v) for idx,v in enumerate([1,1.1,.88,1.1])],
                 *[row('benchmark','2020-01-0'+str(idx+1),{'level':v}) for idx,v in enumerate([1,1.05,.95,1.02])])
        m=self.call('report',instrument=I)['metrics'];self.assertAlmostEqual(m['cumulative_return'],.1)
        self.assertAlmostEqual(m['maximum_drawdown'],.2);self.assertEqual(m['recovery_days'],2)
        self.assertAlmostEqual(m['excess_return'],.08);self.assertGreater(m['tracking_error'],0);self.assertIsNone(m['annualized_return'])
    def test_no_benchmark_join_across_renaming(self):
        self.put(profile(),row('profile','2020-01-02',dict(name='QA',category='active',benchmark='other')),
                 *[nav('2020-01-0'+str(n),n,total_return_index=n) for n in (1,2,3)],
                 *[row('benchmark','2020-01-0'+str(n),dict(level=n)) for n in (1,2,3)])
        self.assertIsNone(self.call('report',instrument=I)['metrics']['tracking_error'])
    def test_revision_and_conflicts(self):
        r=nav('2020-01-01',10,shares_basis='unchanged');self.put(r)
        self.put(dict(r,available_at='2020-01-03T00:00:00Z',data=dict(unit_nav=11,shares_basis='unchanged')),
                 nav('2020-01-02',22,shares_basis='unchanged'))
        self.assertAlmostEqual(self.call('report',instrument=I)['metrics']['cumulative_return'],1)
        self.put(dict(r,source_ref='file:second-source'))
        self.assertIsNone(self.call('report',instrument=I)['metrics']['basis'])
    def test_active_etf_and_events(self):
        def h(d,w,kind,manager,style,scale):return row('portfolio',d,dict(holdings=[dict(instrument=S,weight=w)],industries={'testing':w},manager=manager,style=style,aum_cny=scale),kind)
        self.put(profile(),profile(J,'index'),h('2020-01-01',.1,I,'one','value',100),h('2020-02-01',.2,I,'two','small',140),h('2020-01-01',.3,J,'three','large',200))
        c=self.call('compare',instrument=I,other=J)
        self.assertAlmostEqual(c['exposure']['disclosed_stock_overlap'],.2)
        self.assertAlmostEqual(c['exposure']['disclosed_industry_overlap'],.2)
        self.assertEqual({k['kind'] for k in c['left']['events']},{'manager','style','industries','aum_cny'})
        self.assertIsNone(c['metrics']['left_return'])
    def prep(self):
        rows=[profile(),row('fees','2020-01-01',dict(subscription=.01)),row('valuation','2020-01-01',dict(percentile=.9))]
        for n in range(34):
            d=(date(2020,1,1)+timedelta(days=n)).isoformat();rows.extend([nav(d,10,shares_basis='unchanged'),row('trade',d,dict(open=True))])
        self.put(*rows)
    def sim(self,s='fixed',**kw):
        p=dict(instrument=I,start='2020-01-01',end='2020-02-03',amount=100,strategy=s);p.update(kw)
        return self.call('scenario',**p)
    def test_fixed_cost_no_double_count(self):
        self.prep();q=self.sim();self.assertEqual(q['orders'][0]['execution_date'],'2020-01-02')
        self.assertAlmostEqual(q['units'],200/1.01/10);self.assertAlmostEqual(q['cash'],0);self.assertAlmostEqual(q['fees'],200-200/1.01)
        self.assertAlmostEqual(q['value'],200/1.01);self.assertEqual(q['stages'][0]['regime'],'区间波动')
    def test_valuation_later_correction_ignored(self):
        self.prep();self.put(row('valuation','2020-01-01',dict(percentile=.05),a='2020-03-01T10:00:00+08:00'))
        q=self.sim('valuation');self.assertEqual([o['budget'] for o in q['orders']],[50,50]);self.assertAlmostEqual(q['cash'],100)
    def test_target_execution_vintage(self):
        self.prep();q=self.sim('target',target_weight=.5)
        self.put(row('nav','2020-01-02',dict(unit_nav=50,shares_basis='unchanged'),a='2020-03-01T20:00:00+08:00'))
        q2=self.sim('target',target_weight=.5)
        self.assertEqual([o['budget'] for o in q['orders']],[o['budget'] for o in q2['orders']]);self.assertEqual(q2['orders'][0]['unit_nav'],10)
    def test_cannot_execute_or_assert(self):
        self.put(row('fees','2020-01-01',dict(subscription=0)),nav('2020-01-03',2,shares_basis='unchanged'))
        q=self.sim();self.assertEqual(q['unfilled'],2);self.assertEqual(q['value'],q['cash'])
        self.assertEqual(self.sim(instrument=J)['unfilled'],2)
    def test_backup_and_restore(self):
        self.put(profile(),nav('2020-01-01',1));p=Path(self.tmp.name);backup('backup',self.folder,p/'backup');backup('restore',p/'backup',p/'restored')
        a=Service(EvidenceStore(p/'restored'/'evidence.sqlite3'));res=a.funds.dispatch('GET','catalog',{},{});self.assertEqual(res['instruments'][0]['instrument'],I)
        with self.assertRaises(ValueError):backup('restore',p/'backup',p/'restored')
if __name__=='__main__':unittest.main()
