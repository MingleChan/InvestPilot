import tempfile, unittest
from pathlib import Path
from datetime import timedelta
from investpilot.data.domain import Invalid, now, stamp
from investpilot.data.store import Store
from investpilot.research.evidence import ResearchStore,cutoff
from investpilot.research.rules import METRICS,parse_rule,evaluate
ID='SSE:600000:stock'
def sample(**attrs):
    p=dict(date='2024-12-31',available_at='2025-04-01T11:00:00+08:00',source='独立合成测试夹具',source_ref='file:test.json')
    facts=[dict(key=k,value=v,unit=METRICS[k]['unit'],basis='同一测试口径',**p) for k,v in attrs.items()]
    return dict(instrument=ID,name='独立测试',industry='制造业',facts=facts,**p)
class TestResearch(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.r=ResearchStore(Store(Path(self.tmp.name)/'evidence-test.db'))
    def add(self,*rows):return self.r.import_(dict(records=list(rows),authorized=True))
    def test_rule(self):
        a,n=parse_rule('五年平均ROE高于15% 并且 五年市盈率分位低于30')
        self.assertEqual(n,'ROE_5Y_AVG > 15 AND PE_PERCENTILE_5Y < 30')
        for v,exp in ((16,None),(15,False)):
            self.assertIs(evaluate(a,{'ROE_5Y_AVG':{'value':v}},[]),exp)
        for s in ['ROE_5Y_AVG > 5 AND 1==1','ROE_5Y_AVG > 12倍','ROE_5Y_AVG > NaN','__import__("os")','五年平均ROE大于15 而且可以买']:
            with self.assertRaises(Invalid):parse_rule(s)
    def test_revision(self):
        f=sample(EPS_TTM=2);older=stamp(now());self.add(f);self.assertEqual(self.r.universe(older),[])
        self.assertEqual(self.add(f)['inserted'],0);f2=sample(EPS_TTM=3);self.add(f2)
        self.assertEqual(self.r.read(ID,cutoff(None))[2]['EPS_TTM']['value'],3)
        self.add(f);self.assertEqual(self.r.read(ID,cutoff(None))[2]['EPS_TTM']['value'],2)
    def test_atomicity(self):
        g=sample(EPS_TTM=2);g['facts'][0]['unit']='USD'
        with self.assertRaises(Invalid):self.add(sample(),g)
        self.assertEqual(self.r.universe(cutoff(None)),[])
    def test_no_implicit_rights(self):
        for k,v in [('instrument','SSE:510300:etf'),('source','AKShare 学术数据'),('available_at','2099-01-01T00:00:00Z')]:
            f=sample();f[k]=v
            with self.assertRaises(Invalid):self.add(f)
        with self.assertRaises(Invalid):self.r.import_(dict(records=[sample()],authorized=False))

class TestService(TestResearch):
    def setUp(self):
        super().setUp()
        from investpilot.research.service import Research
        self.s=Research(self.r.market_store)
    def go(self,path,req=None):
        return self.s.dispatch('POST' if req is not None else 'GET',path,{'instrument':ID},req or {})
    def test_screen(self):
        f=sample(ROE_5Y_AVG=16,OCF_TO_PROFIT_5Y=1,PE_PERCENTILE_5Y=20,REVENUE_CAGR_5Y=6);self.add(f)
        parsed=self.go('parse',dict(formula='ROE_5Y_AVG > 15 AND OCF_TO_PROFIT_5Y > 0.9 AND PE_PERCENTILE_5Y < 30 AND REVENUE_CAGR_5Y > 5'))
        req=dict(formula=parsed['normalized'],digest=parsed['digest'],confirmed=True,pool=[ID,'SZSE:000001:stock'])
        out=self.go('screen',req);self.assertEqual(out['counts'],dict(total=2,matched=1,unmatched=0,unknown=1));self.assertEqual(out['rows'][0]['scores']['confidence'],60)
        for opt in [dict(weights={}),dict(confirmed=False),dict(digest='fake'),dict(pool=['SSE:510300:etf']),dict(formula='ROE_5Y_AVG > 50')]:
            with self.assertRaises(Invalid): self.go('screen',req|opt)
        for t in self.go('catalog')['templates']:self.go('parse',{'formula':t['formula']})
    def test_scenarios(self):
        self.add(sample(EPS_TTM=2,BVPS=8,DPS=1,DIVIDEND_YEARS=4,PROFIT_GROWTH=10,FCFE_PS=4,EBITDA=100,NET_DEBT=30,SHARES=50))
        for m in self.go('catalog')['methods']:
            p=[{d['key']:d['defaults'][j] for d in m['parameters']} for j in range(3)]
            out=self.go('value',dict(instrument=ID,method=m['id'],scenarios=p))
            self.assertTrue(out['applicable'],m);self.assertTrue(out['inputs']);self.assertTrue(all(v['invalid_if'] for v in out['scenarios']))
            if m['id']=='PE':
                self.assertEqual([x['value'] for x in out['scenarios']],[16,20,24]);self.assertEqual(out['scenarios'][0]['sensitivity_delta'],2)
            if m['id']=='DCF':
                p[0]['r']=p[0]['g']
                with self.assertRaises(Invalid): self.go('value',dict(instrument=ID,method='DCF',scenarios=p))
        self.add(sample(EPS_TTM=-1))
        out=self.go('value',dict(instrument=ID,method='PE',scenarios=[dict(multiple=x) for x in (8,10,12)]));self.assertFalse(out['applicable'])
    def test_authorized_manual_data_only(self):
        t=now();f=sample();self.add(f)
        from investpilot.data.domain import normalized
        z=dict(instrument=ID,kind='quote',date='2025-01-01',source='验证用合成来源',source_ref='file:q',data=dict(close=3,suspended=False,adjustment='unadjusted'))
        self.r.market_store.ingest(dict(authorized=True,records=[z]))
        self.assertNotIn('CLOSE',self.go('detail')['metrics'])
        f['use_r1_manual']=True;self.add(f)
        self.assertEqual(self.go('detail')['metrics']['CLOSE']['value'],3)
        z['date']='2025-01-02';z['data']['close']=80
        e=normalized(z,stamp(now()),'network','akshare')
        self.r.market_store.apply([e],[],stamp(now()))
        self.assertEqual(self.go('detail')['metrics']['CLOSE']['value'],3)
        self.assertIsNone(self.go('detail')['technical']['ma20'])
    def test_plan_and_preview(self):
        f=sample(EPS_TTM=2)
        self.assertEqual(self.go('preview',dict(records=[f]))['inserted'],0)
        self.assertEqual(self.go('catalog')['instruments'],[])
        self.go('import',dict(records=[f],authorized=True));self.go('plan',dict(instrument=ID,thesis='仅笔记，非委托',watch='披露',exit='论据失效'))
        from investpilot.research.service import Research
        self.s=Research(self.r.market_store);self.assertEqual(self.go('detail')['plan']['watch'],'披露')
    def test_security(self):
        import json
        from investpilot.server.application import Service
        app=Service(self.r.market_store);headers={'host':'localhost:8785','content-type':'application/json'};hosts={'localhost:8785'}
        post=lambda a:app.dispatch('POST','/api/research/import',{},headers|a,json.dumps(dict(authorized=True,records=[sample()])).encode(),hosts)[0]
        self.assertEqual(post({}),403);self.assertEqual(post({'origin':'https://example.invalid','x-investpilot-token':app.token}),403);self.assertEqual(post({'x-investpilot-token':app.token}),200)
    def test_revision_scenarios_restart(self):
        self.add(sample(EPS_TTM=2))
        v=lambda x:self.go('value',dict(instrument=ID,method='PE',scenarios=[dict(multiple=x+y) for y in range(3)]))
        old=v(8);st=stamp(now());new=v(10)
        self.assertNotEqual(old['version'],new['version']);self.assertEqual(self.s.dispatch('GET','detail',dict(instrument=ID,as_of=st),{})['valuations'],[old])
        from investpilot.research.service import Research
        self.s=Research(self.r.market_store);self.assertEqual(self.go('detail')['valuations'],[new,old])
    def test_conflicts_fail_closed_and_restore(self):
        self.add(sample(CLOSE=10,EPS_TTM=2));q=sample(CLOSE=12)
        q['facts'][0]['source']='第二份授权合成证据';self.add(q)
        h=self.go('detail');self.assertNotIn('CLOSE',h['metrics']);self.assertEqual(len(h['conflicts'][0]['evidence']),2)
        self.assertFalse(h['technical']['bars'])
        from backup_fixture import previous_backup
        run = previous_backup(3)
        from pathlib import Path
        src=self.r.path.parent
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'backup';rest=Path(d)/'restored';run('backup',src,dest,True);run('restore',dest,rest,True)
            self.assertEqual(len(list(rest.glob('*.sqlite3'))),1)
            with self.assertRaises(ValueError):run('restore',dest,src,True)
            (dest/'backup.json').write_text('{}')
            with self.assertRaises(ValueError):run('restore',dest,Path(d)/'bad',True)
    def test_basis_and_industry(self):
        for k,v,b in [('CLOSE',20,'前复权'),('FCFE_PS',3,'FCFF'),('EPS_TTM',3,'预测EPS')]:
            f=sample(**{k:v});f['facts'][0]['basis']=b
            with self.assertRaises(Invalid):self.add(f)
        for sector,allowed in [('非金融',True),('银行',False)]:
            f=sample(FCFE_PS=5);f['industry']=sector;self.add(f)
            res=self.go('value',dict(instrument=ID,method='DCF',scenarios=[dict(growth=2,years=5,r=10,g=1)]*3))
            self.assertIs(res['applicable'],allowed)
    def test_adopted_semantics_match_direct(self):
        f=sample();f['use_r1_manual']=True;self.add(f)
        rows=[]
        for k,v,b in [('EPS_TTM',123,'预测EPS'),('FCFE_PS',3,'FCFF'),('SHARES',12.5,'实收股本'),('DIVIDEND_YEARS',2.5,'年'),('CLOSE',4,'后复权')]:
            rows.append(dict(instrument=ID,kind='financial',date='2025-01-01',source='独立会计夹具',source_ref='file:q',data=dict(metric=k,unit=METRICS[k]['unit'],value=v,basis=b)))
        self.r.market_store.ingest(dict(authorized=True,records=rows));out=self.go('detail')
        self.assertEqual(out['metrics'],{});self.assertEqual(len(out['r1_rejected']),5)
        q=self.go('value',dict(instrument=ID,method='PE',scenarios=[dict(multiple=x) for x in [8,10,12]]));self.assertFalse(q['applicable'])
