import tempfile,unittest,json,copy
from datetime import date,timedelta
from pathlib import Path
from investpilot.server.application import Service
from investpilot.data.store import Store
from investpilot.strategies.engine import request,simulate
from investpilot.strategies.service import example
from backup_fixture import previous_backup
backup = previous_backup(7)
I='SSE:599999:etf';J='SZSE:159999:etf'
def fixture():
    r=example();r.update(strategy='mean_reversion',capital=1002,start='2020-01-01',end='2020-01-06',split='2020-01-04',params=dict(lookback=2,threshold=.05,weight=1),costs=dict(commission=0,min_commission=2,sell_tax=0,slippage=0,participation=1))
    r['dataset']['rows']=[dict(instrument=I,date=(date(2020,1,1)+timedelta(days=n)).isoformat(),available_at=(date(2020,1,1)+timedelta(days=n)).isoformat()+'T20:00:00+08:00',source_ref='file:synthetic-test.json',session=True,open=o,close=c,volume=1000,suspended=False,buy_allowed=True,sell_allowed=True,corporate_actions='none',lot_size=100,settlement='T+1') for n,(o,c) in enumerate([(10,10),(10,10),(10,8),(10,12),(11,11),(11,11)])]
    return r
class StrategiesTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.d=Path(self.t.name)/'data';self.s=Service(Store(self.d/'evidence.sqlite3'))
    def raw(self,n,r):return self.s.dispatch('POST','/api/strategies/'+n,{},dict(host='localhost',**{'content-type':'application/json','x-investpilot-token':self.s.token}),json.dumps(r).encode(),{'localhost'})
    def call(self,n,r):
        c,x=self.raw(n,r);self.assertEqual(c,200,x);return x
    def runq(self,q):
        p=self.call('preview',q);return self.call('run',dict(p['request'],digest=p['digest'],authorized=True))['report']
    def test_exact_96(self):
        q=fixture();s=simulate(request(q))
        self.assertEqual([(t['signal_date'],t['date'],t['side'],t['shares'],t['price']) for t in s['trades']],[('2020-01-03','2020-01-04','buy',100,10),('2020-01-04','2020-01-05','sell',100,11)])
        self.assertAlmostEqual(s['equity'][-1]['value'],1098);self.assertEqual(s['metrics']['fees'],4)
    def test_calendar_and_actions_and_time(self):
        for change in ('gap','actions','settlement','future','early'):
            q=fixture();rs=q['dataset']['rows']
            if change=='gap':rs.pop()
            elif change=='actions':rs[3]['corporate_actions']='split'
            elif change=='settlement':rs[3]['settlement']='T+0'
            elif change=='future':rs[3]['available_at']='2099-01-01T20:00:00Z'
            elif change=='early':rs[3]['available_at']='2020-01-04T09:00:00+08:00'
            self.assertEqual(self.raw('preview',q)[0],422)
    def test_limits_and_zero_volume(self):
        for change in ('zero','limit','suspended','late'):
            q=fixture();r=q['dataset']['rows'][3]
            if change=='zero':r['volume']=0
            elif change=='limit':r['buy_allowed']=False
            elif change=='late':r['available_at']='2020-01-05T20:00:00+08:00'
            else:r.update(open=None,close=None,volume=0,suspended=True,buy_allowed=False,sell_allowed=False)
            s=simulate(request(q));self.assertFalse(any(t['date']=='2020-01-04' for t in s['trades']));self.assertTrue(s['skips'])
    def test_late_signal_never_backfilled(self):
        q=fixture();q['dataset']['rows'][2]['available_at']='2020-01-04T20:00:00+08:00'
        self.assertFalse(simulate(request(q))['trades'])
    def test_strategy_ids_and_distinct_runs(self):
        for name in ('grid','mean_reversion','trend_pullback','dual_ma','bollinger'):
            q=example();q['strategy']=name;x=self.runq(q);self.assertEqual(x['status'],'research_only');self.assertEqual(x['dataset_mode'],'synthetic')
        q=example();q['strategy']='momentum';q['instruments'].append(J)
        q['dataset']['rows']+= [dict(r,instrument=J) for r in q['dataset']['rows']]
        self.assertEqual(self.runq(q)['strategy'],'momentum')
    def test_benchmark_buys_only_once(self):
        q=fixture();q['benchmark']=I;r=self.runq(q)
        self.assertEqual(len(r['benchmark']['trades']),1);self.assertEqual(r['benchmark']['trades'][0]['date'],'2020-01-02')
    def test_buy_hold_does_not_add_after_price_collapses(self):
        q=fixture();q['capital']=10000;q['benchmark']=I
        # Buy 900 shares at the first eligible opening of 10, spend 9002,
        # then the share price collapses to 1. Remaining cash would allow
        # hundreds of shares, but a constant initial holding may not rebalance.
        for r,v in zip(q['dataset']['rows'],[10,10,1,1,2,3]):
            r.update(open=v,close=v,volume=10000)
        result=self.runq(q)['benchmark'];self.assertEqual(len(result['trades']),1)
        self.assertEqual(result['trades'][0]['shares'],900)
        self.assertEqual(result['equity'][-1]['positions'][I],900)
        self.assertAlmostEqual(result['equity'][-1]['value'],3698)
    def test_fixed_parameter_oos_and_digest(self):
        q=fixture();p=self.call('preview',q)
        self.assertEqual(self.raw('run',dict(p['request'],digest=p['digest'],authorized=False))[0],422)
        self.assertEqual(self.raw('run',dict(p['request'],capital=2000,digest=p['digest'],authorized=True))[0],422)
        x=self.call('run',dict(p['request'],digest=p['digest'],authorized=True))['report'];y=self.runq(dict(p['request']))
        self.assertEqual(x['result_digest'],y['result_digest']);self.assertEqual(x['test']['parameters'],x['train']['parameters']);self.assertEqual(len(x['sensitivity']),2)
        self.assertEqual(self.call('report',dict(id=x['id']))['report'],x)
    def test_retrospective_forward_rejected(self):
        q=fixture();r=self.runq(q);z=example();z.update(strategy=q['strategy'],capital=q['capital'],params=q['params'],costs=q['costs'],seed=q['seed'],mode='forward',reference_id=r['id'])
        self.assertEqual(self.raw('preview',z)[0],422)
    def test_stale_ending_mark_no_claimed_pnl(self):
        q=fixture()
        for x in q['dataset']['rows'][4:]:x.update(open=None,close=None,suspended=True,volume=0,buy_allowed=False,sell_allowed=False)
        s=simulate(request(q));self.assertIsNone(s['metrics']['cumulative_return']);self.assertIsNone(s['metrics']['maximum_drawdown']);self.assertEqual(s['metrics']['valuation_status'],'stale_ending_mark')
    def test_backup(self):
        r=self.runq(fixture());p=Path(self.t.name);backup('backup',self.d,p/'copy');backup('restore',p/'copy',p/'restore')
        other=Service(Store(p/'restore'/'evidence.sqlite3'));self.assertEqual(other.strategies.read(r['id']),r)
if __name__=='__main__':unittest.main()
