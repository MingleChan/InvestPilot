import json,tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
from investpilot.data.domain import now,stamp,CST
from investpilot.server.application import Service
from investpilot.data.store import Store
from backup_fixture import previous_backup
backup = previous_backup(6)
from investpilot.lab import model
I='SSE:699999:stock';J='CNFUND:990099:fund'
class LabTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.dir=Path(self.tmp.name)/'data';self.s=Service(Store(self.dir/'evidence.sqlite3'));self.q=dict(question='私人持仓信息不应发送：PE_TTM',instrument=I,mode='deep')
    def raw(self,n,req):
        return self.s.dispatch('POST','/api/lab/'+n,{},dict(host='localhost',**{'content-type':'application/json','x-investpilot-token':self.s.token}),json.dumps(req).encode(),{'localhost'})
    def call(self,n,**req):
        c,r=self.raw(n,req);self.assertEqual(c,200,r);return r
    def preview(self,**kw):return self.call('preview',**dict(self.q,**kw))
    def save(self,p,external=False,**kw):return self.call('research',**dict(p['request'],digest=p['digest'],external=external,**kw))['report']
    def seed(self):
        d='2020-01-02';a='2020-01-03T00:00:00Z';src=dict(date=d,available_at=a,source='QA',source_ref='file:private-QA.json')
        self.s.research.store.import_({'authorized':True,'records':[dict(instrument=I,name='PRIVATE NAME QA',industry='PRIVATE INDUSTRY',business='PRIVATE BUSINESS',use_r1_manual=True,**src,facts=[dict(key=k,value=v,unit=u,basis='QA basis',**src) for k,v,u in [('NET_PROFIT',100,'CNY'),('PE_TTM',12,'倍'),('PROFIT_GROWTH',-5,'%')]])]})
    def test_empty(self):
        p=self.preview();self.assertEqual(len(p['report']['sections']),6);self.assertEqual(len(p['report']['roles']),10);self.assertEqual(p['evidence'],[])
        self.assertEqual(p['report']['model'],'local-evidence-v1')
    def test_fact_provenance_and_inference(self):
        self.seed();p=self.preview();ev={e['id'] for e in p['evidence']};self.assertTrue(ev)
        for r in p['report']['sections']+p['report']['roles']:
            for x in r['items']:
                self.assertTrue(set(x['evidence_ids'])<=ev)
                if x['type'] in ('fact','inference'):self.assertTrue(x['evidence_ids'])
        self.assertTrue(p['report']['sections'][0]['items'][0]['type']=='inference');self.assertTrue(p['report']['sections'][1]['items'][0]['type']=='inference')
    def test_quick_query(self):
        self.seed();p=self.preview(mode='quick');self.assertEqual(len(p['report']['answer']),1);self.assertIn('市盈率',p['report']['answer'][0]['text'])
    def test_historical_scope(self):
        self.seed();self.assertFalse(self.preview(as_of='2021-01-01T00:00:00Z')['evidence']);self.assertFalse(self.preview(instrument=J)['evidence'])
    def test_privacy(self):
        self.seed();p=self.preview();s=json.dumps(p['external_payload'],ensure_ascii=False)
        for v in ('私人持仓','private-QA.json','PRIVATE INDUSTRY','PRIVATE NAME','PRIVATE BUSINESS','QA basis'):self.assertNotIn(v,s)
        for e in json.loads(p['external_payload']['input'])['evidence']:self.assertEqual(set(e),{'id','key','value','date','unit'})
    def test_consent_tamper_and_replay(self):
        p=self.preview();req=dict(p['request'],digest=p['digest'],external=False)
        self.assertEqual(self.raw('research',dict(req,question='changed'))[0],422)
        self.assertEqual(self.raw('research',dict(req,external=True))[0],422)
        r=self.save(p);self.assertEqual(self.raw('research',req)[0],422);self.assertEqual(self.call('report',id=r['id'])['report'],r)
    def test_immutable_and_scorecard_backup(self):
        self.seed();r=self.save(self.preview());q=self.save(self.preview(question='另一问题'));self.assertNotEqual(r['id'],q['id'])
        self.assertEqual(self.call('report',id=r['id'])['report'],r)
        score=self.call('scorecard');self.assertTrue(all(h['status']=='not_due' and h['result'] is None for row in score['rows'] for h in row['horizons']))
        p=Path(self.tmp.name);backup('backup',self.dir,p/'copy');backup('restore',p/'copy',p/'restored')
        s=Service(Store(p/'restored'/'evidence.sqlite3'));self.assertEqual(s.lab.dispatch('POST','report',{},dict(id=r['id']))['report'],r)
    @patch.dict(os.environ,{'INVESTPILOT_OPENAI_ENABLED':'1','INVESTPILOT_OPENAI_MODEL':'test-model','OPENAI_API_KEY':'synthetic-key-only'})
    def test_mock_response_and_no_secret(self):
        self.seed();p=self.preview();eid=json.loads(p['external_payload']['input'])['evidence'][0]['id'];calls=[]
        def transport(payload):
            calls.append(payload);return dict(status='completed',model='test-pinned-version',output=[dict(type='message',role='assistant',content=[dict(type='output_text',text=json.dumps({'items':[dict(section='bull',type='inference',text='有限的研究意见',evidence_ids=[eid])]}))])])
        self.s.lab.transport=transport;r=self.save(p,True,authorized=True)
        self.assertEqual(calls,[p['external_payload']]);self.assertEqual(r['model']['status'],'opinions');self.assertNotIn('synthetic-key-only',json.dumps(r));self.assertEqual(r['evidence'],p['evidence'])
    @patch.dict(os.environ,{'INVESTPILOT_OPENAI_ENABLED':'1','INVESTPILOT_OPENAI_MODEL':'test-model','OPENAI_API_KEY':'synthetic-key-only'})
    def test_false_citation_and_failure(self):
        self.s.lab.transport=lambda p:dict(status='completed',model='test-model',output=[dict(type='message',role='assistant',content=[dict(type='output_text',text=json.dumps({'items':[dict(section='bull',type='inference',text='fake',evidence_ids=['imagined'])]}))])])
        r=self.save(self.preview(),True,authorized=True);self.assertEqual(r['model']['status'],'failed');self.assertFalse(r['model_opinions'])
        self.s.lab.transport=lambda p:(_ for _ in ()).throw(RuntimeError('synthetic-key-only'))
        r=self.save(self.preview(),True,authorized=True);self.assertEqual(r['model']['status'],'failed');self.assertNotIn('synthetic-key-only',json.dumps(r))
if __name__=='__main__':unittest.main()
