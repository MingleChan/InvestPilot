import hmac, secrets, threading, time, os, importlib.util
from pathlib import Path
from urllib.parse import parse_qs
from investpilot.data.domain import *
from investpilot.data.store import Store
from investpilot.data.registry import REFERENCES
from investpilot.data.providers import CAPS,capabilities,fetch,BAODOC,AKDOC

MAX_BODY=1024*1024
def parse(data):
    def pairs(items):
        keys=[k for k,v in items]
        if len(set(keys))!=len(keys):raise Invalid('JSON 有重复键')
        return dict(items)
    try:return json.loads(data.decode('utf-8'),object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(Invalid('不允许 NaN/Infinity')))
    except (UnicodeError,ValueError,RecursionError) as e:raise Invalid('不是有效的 UTF-8 JSON：'+str(e)[:120])
from investpilot.paths import evidence_database as pathdb
from .routes import STATIC, canonical_api

class Service:
    def __init__(self,store=None,loader=fetch):
        self.store=store or Store(pathdb());self.loader=loader;self.token=secrets.token_urlsafe(32)
        from investpilot.assets.service import Assets
        self.assets=Assets(self.store)
        from investpilot.research.service import Research
        self.research=Research(self.store)
        from investpilot.funds.service import Funds
        self.funds=Funds(self.store)
        from investpilot.monitor.monitor import Monitor
        self.monitor=Monitor(self.store,self.funds.store)
        from investpilot.lab.service import ResearchLab
        self.lab=ResearchLab(self.store,self.research.store,self.funds.store)
        from investpilot.strategies.service import Lab
        self.strategies=Lab(self.store)
        from investpilot.review.service import Review
        self.review=Review(self.store,self.assets,self.funds,self.monitor,self.lab,self.strategies)
        self.monitor.weekly_health=self.review.weekly
        self.lock=threading.Lock();self.recent={}
    def dispatch(self,method,path,params,headers,body,hosts):
        # Enforce loopback host even for reads: hostile web pages must not read via DNS rebinding.
        host=headers.get('host','')
        if host not in hosts:return 403,{'error':'只允许本机访问'}
        if 'origin' in headers and headers['origin'] not in {'http://'+host,'https://'+host}:return 403,{'error':'不接受跨来源请求'}
        path = canonical_api(path)
        try:
            if path.startswith(('/api/assets/','/api/research/','/api/funds/','/api/monitor/','/api/lab/','/api/strategies/','/api/review/')):
                area=path.split('/')[2];name=path.split('/',3)[3];req={}
                if method=='POST':
                    if not hmac.compare_digest(headers.get('x-investpilot-token','').encode(),self.token.encode()):return 403,{'error':'本地会话已失效'}
                    if headers.get('content-type','').split(';')[0].strip().lower()!='application/json':return 415,{'error':'仅接受 JSON'}
                    if len(body)>MAX_BODY:return 413,{'error':'超过 1 MiB'}
                    req=obj(parse(body))
                answer=({'assets':self.assets,'research':self.research,'funds':self.funds,'monitor':self.monitor,'lab':self.lab,'strategies':self.strategies,'review':self.review}[area]).dispatch(method,name,params,req)
                if method=='GET' and name==('state' if area in ('assets','monitor','lab','strategies','review') else 'catalog'):answer['token']=self.token
                return 200,answer
            if method=='GET' and path=='/api/data/catalog':
                return 200,dict(token=self.token,identity_refs=REFERENCES,installed={name:(name=='sse-calendar' or importlib.util.find_spec(name) is not None) for name in CAPS},kinds=LABELS,states=STATES,capabilities=CAPS,instruments=self.store.instruments(),today=now().astimezone(CST).date().isoformat(),version=1)
            if method=='GET' and path=='/api/data/state':
                return 200,self.store.read(params.get('instrument'),params.get('kind'),params.get('date'),params.get('as_of'),params.get('provider'))
            if method=='POST' and path in ('/api/data/import','/api/data/refresh'):
                if not hmac.compare_digest(headers.get('x-investpilot-token','').encode(),self.token.encode()):return 403,{'error':'本地会话已失效，请刷新页面'}
                if headers.get('content-type','').split(';')[0].strip().lower()!='application/json':return 415,{'error':'仅接受 JSON'}
                if len(body)>MAX_BODY:return 413,{'error':'文件超过 1 MiB'}
                req=obj(parse(body))
                if path=='/api/data/import':return 200,self.store.ingest(req)
                if req.get('authorized') is not True:raise Invalid('未授权联网')
                i=req.get('instrument');k=req.get('kind');p=req.get('provider');d=req.get('date'); query(i,k)
                if p not in capabilities(i,k):raise Invalid('此品种没有该数据源；可使用授权文件')
                if p=='akshare' and req.get('academic') is not True:raise Invalid('AKShare 仅开放符合其及上游条款的学术研究；日常投资请使用已获授权的数据文件')
                if day(d)>now().astimezone(CST).date() and k!='calendar':raise Invalid('请求日不得晚于今天')
                if k=='financial' and d[5:] not in ('03-31','06-30','09-30','12-31'):raise Invalid('净利润查询请使用季度末报告期')
                if not self.lock.acquire(False):return 409,{'error':'已有更新进行中，请稍后再试'}
                try:
                    key=(p,i,k,d);t=time.monotonic()
                    self.recent={key1:v for key1,v in self.recent.items() if t-v<3}
                    if key in self.recent:return 429,{'error':'重复请求过快，请稍后重试'}
                    self.recent[key]=t
                    try:
                        r=self.loader(p,i,k,d);at=stamp(now());s=r['status'];msg=text(r['detail'],'detail',300)
                        if s not in STATES or not isinstance(r['records'],list) or len(r['records'])>LIMIT:raise Invalid('无效源端结果')
                        rr=[normalized(x,at,'network',p) for x in r['records']]
                        if any(x['instrument']!=i or x['date']!=d or x['kind'] not in (k,'calendar') for x in rr):raise Invalid('源端数据与请求不符')
                        if s=='available' and not any(x['kind']==k for x in rr):raise Invalid('成功无目标记录')
                    except Exception as e:
                        at=stamp(now());rr=[];s='error';msg='源结果校验失败（'+type(e).__name__+'），未写入未证实的数值'
                    receipt=self.store.apply(rr,[(i,k,d,p,'network',s,msg)],at)
                    return 200,dict(receipt=receipt,state=self.store.read(i,k,d))
                finally:self.lock.release()
            return 404,{'error':'没有此接口'}
        except Invalid as e:return 422,{'error':str(e)}
        except (TypeError,AttributeError,OverflowError):return 422,{'error':'字段类型错误'}

def parameters(querystring):return {k:v[-1] for k,v in parse_qs(querystring,keep_blank_values=True).items()}
