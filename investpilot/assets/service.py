from contextlib import closing
from .ledger import *
from .valuation import summary,performance
from .importers import decode
from investpilot.data.domain import clock
PROFILE={'goal','horizon','risk','capacity','drawdown','monthly','time','markets','styles','exclude','purpose'}
class Assets:
    def __init__(self,store):
        self.store=store;self.ledger=Ledger(store.path.with_name('assets-r2.sqlite3'))
    def dispatch(self,method,name,params,req):
        l=self.ledger
        if method=='GET' and name=='export':
            with closing(l.conn()) as db,db:
                db.execute('BEGIN')
                return dict(version=1,rows=l.read(db,with_cancel=True),cancelled=[dict(x) for x in db.execute('select * from cancellations')],profile=self.profile(db),exported_at=stamp(now()))
        if method=='GET' and name=='state':
            cutoff=clock(params['as_of']) if params.get('as_of') else now()
            if cutoff>now():raise Invalid('不能查询未来可得时点')
            st=stamp(cutoff);today=cutoff.astimezone(CST).date();dt=day(params['date']) if params.get('date') else today
            if dt>today:raise Invalid('不能查询未来日期')
            a=params.get('account') or None;d=dt.isoformat()
            with closing(l.conn()) as db,db:
                db.execute('BEGIN');rows=l.read(db,st);pr=self.profile(db);cancelled=[dict(x) for x in db.execute('select * from cancellations where at<=?',(st,))]
            allr=[r for r in rows if r['date']<=d];b=replay(allr);accounts=sorted({k for r in allr for k in (r['account'],r.get('to')) if k})
            if a and a not in accounts:raise Invalid('该日没有此账户')
            ev=[r for r in allr if not a or a in (r['account'],r.get('to'))];cache={};sm=summary(self.store,b,d,st,a,cache)
            rr=performance(self.store,allr,d,st,a,cache,sm)
            return dict(accounts=accounts,date=d,as_of=st,today=now().astimezone(CST).date().isoformat(),summary=sm,returns=rr,events=sorted(ev,key=lambda r:r['date'],reverse=True),types=TYPES,profile=pr,cancelled=cancelled)
        if method=='POST' and name=='decode':return decode(req)
        if method=='POST' and name=='preview':return l.batch(req.get('rows'))
        if method=='POST' and name=='confirm':
            if req.get('confirmed') is not True or not isinstance(req.get('digest'),str) or len(req['digest'])!=64:raise Invalid('须明确确认预览')
            return l.batch(req.get('rows'),req['digest'])
        if method=='POST' and name=='cancel':
            if req.get('confirmed') is not True:raise Invalid('须确认冲销')
            return l.cancel(text(req.get('id'),'id',64),req.get('reason'))
        if method=='POST' and name=='profile':
            pr=obj(req.get('profile'));pv={}
            if set(pr)-PROFILE:raise Invalid('未知档案项')
            for k,v in pr.items():
                if v in ('',None,[]):continue
                if isinstance(v,list) and k in ('markets','styles','exclude'):
                    if len(v)>40:raise Invalid('选项过多')
                    pv[k]=[text(x,k,100) for x in v]
                else:pv[k]=text(v,k,300)
            with closing(l.conn()) as db,db:db.execute('insert or replace into profile values(1,?)',(json.dumps(pv,ensure_ascii=False),))
            return dict(profile=pv)
        raise Invalid('未知资产接口')
    @staticmethod
    def profile(db):
        r=db.execute('select body from profile where n=1').fetchone();return json.loads(r[0]) if r else {}
