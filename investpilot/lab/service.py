"""Local immutable reports. Preview requires an identical snapshot before saving."""
from contextlib import closing
from threading import Lock
from datetime import timedelta
import sqlite3,json
from .research import *
from . import model
FILE='research-r6.sqlite3'
class ResearchLab:
    def __init__(self,market_store,stock,funds,transport=None):
        self.market_store=market_store;self.stock=stock;self.funds=funds;self.path=market_store.path.with_name(FILE);self.lock=Lock();self.previews={};self.transport=transport or model.call
        with closing(self.conn()) as c,c:
            if c.execute('pragma user_version').fetchone()[0] not in (0,1):raise Invalid('研究报告数据库版本不兼容')
            c.executescript("""pragma journal_mode=WAL;create table if not exists reports(id text primary key,at text not null,body text not null,sha text not null);pragma user_version=1;""")
    def conn(self):
        c=sqlite3.connect(self.path,timeout=5);c.row_factory=sqlite3.Row;return c
    def all(self):
        with closing(self.conn()) as c:
            return [json.loads(x[0]) for x in c.execute('select body from reports order by at desc,rowid desc')]
    def preview(self,req):
        rr=request(req);ev,flags=gather(self,rr['instrument'],rr['as_of']);rep=report(rr,ev,flags);p=model.payload(rr,ev)
        digest=hashof([rr,ev,rep,p]);out=dict(digest=digest,evidence=ev,report=rep,external_payload=p,as_of=rr['as_of'],request=rr)
        with self.lock:
            self.previews={k:v for k,v in self.previews.items() if clock(v[0])+timedelta(minutes=15)>now()}
            if len(self.previews)>=32:self.previews.pop(next(iter(self.previews)))
            self.previews[digest]=(stamp(now()),out)
        return out
    def state(self):
        t=stamp(now());known={i:dict(instrument=i,name=i) for i in self.market_store.instruments()}
        for x in self.stock.universe(t):known[x['instrument']]=dict(instrument=x['instrument'],name=x['name'])
        b=Book(self.funds.rows(t),t)
        for i in {k[0] for k in b.keys}:
            p=b.latest(i,'profile');known[i]=dict(instrument=i,name=p['data']['name'] if p else i)
        return dict(instruments=list(known.values()),roles=[dict(id=k,label=v) for k,v in ROLE_NAMES.items()],reports=[{k:r[k] for k in ('id','instrument','question','created_at','as_of','mode','model')} for r in self.all()[:200]],model=model.config())
    def dispatch(self,method,name,params,req):
        if method=='GET' and name=='state':return self.state()
        if method!='POST':raise Invalid('研究接口无效')
        if name=='preview':
            shape(req,'instrument question mode','roles as_of');return self.preview(req)
        if name=='research':
            shape(req,'instrument question mode digest external','roles as_of authorized')
            dig=req['digest'];external=req['external']
            if not isinstance(dig,str) or type(external) is not bool:raise Invalid('确认无效')
            with self.lock:
                orig=self.previews.get(dig)
                if not orig or clock(orig[0])+timedelta(minutes=15)<=now():raise Invalid('预览已失效；重新预览')
                pre=orig[1]
                rr=request(dict(req,as_of=req.get('as_of') or pre['as_of']))
                if rr!=pre['request']:raise Invalid('问题、角色或截面已变更，重新预览')
                if external and (req.get('authorized') is not True or not model.config()['available'] or pre['external_payload']['model']!=model.config()['model']):raise Invalid('外部模型未配置、未明确授权或配置已变更')
                del self.previews[dig]
            base=pre['report'];at=stamp(now());info=dict(provider='local',version=ENGINE,status='local')
            op=[];error=None
            if external:
                try:
                    raw=self.transport(pre['external_payload']);op,actual=model.opinions(raw,pre['external_payload']);info=dict(provider='openai',version=actual,status='opinions',requested=pre['external_payload']['model'])
                except Exception:
                    info=dict(provider='openai',version=ENGINE,status='failed',requested=pre['external_payload']['model']);error='模型请求或引用校验失败；仅保留本地可核验报告。未写入模型原始错误或密钥。'
            res=dict(instrument=rr['instrument'],question=rr['question'],mode=rr['mode'],as_of=rr['as_of'],created_at=at,
                     requested_roles=rr['roles'],digest=dig,evidence=pre['evidence'],**{k:v for k,v in base.items() if k!='model'},model=info,model_opinions=op,external_error=error,external_payload=pre['external_payload'] if external else None,engine=ENGINE)
            res['id']=hashof(res)
            with closing(self.conn()) as c,c:c.execute('insert into reports values(?,?,?,?)',(res['id'],at,json.dumps(res,ensure_ascii=False,allow_nan=False),hashof(res)))
            return dict(report=res)
        if name=='report':
            shape(req,'id')
            with closing(self.conn()) as c:r=c.execute('select body,sha from reports where id=?',(req['id'],)).fetchone()
            if not r:raise Invalid('报告不存在')
            x=json.loads(r['body'])
            if hashof(x)!=r['sha']:raise Invalid('报告完整性异常')
            return dict(report=x)
        if name=='scorecard':
            shape(req)
            rows=[];today=now().astimezone(CST).date()
            for r in self.all():
                origin=clock(r['created_at']).astimezone(CST).date()
                rows.append(dict(id=r['id'],instrument=r['instrument'],created_at=r['created_at'],as_of=r['as_of'],horizons=[dict(days=n,status='not_due' if today<origin+timedelta(days=n) else 'unknown',result=None) for n in (30,90,180,365)]))
            return dict(rows=rows,warnings=['历史判断保留原文、证据与版本。当前不计算后验相对收益、风险预警或策略胜率；复盘评估需独立可比数据。'])
        raise Invalid('未知研究接口')
