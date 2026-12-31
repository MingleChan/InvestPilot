"""Immutable local decision and review records."""
from threading import Lock
import sqlite3,json
from .audit import *
FILE='review-r8.sqlite3'
def journal_record(req):
    shape(req,'instrument reason horizon_days expected_return_source max_loss_fraction invalidation exit','report_id benchmark check parent_id')
    i=identity(req['instrument']);h=req['horizon_days']
    if type(h) is not int or not 1<=h<=3650:raise Invalid('持有期限1–3650日')
    return dict(instrument=i,horizon_days=h,max_loss_fraction=frac(req['max_loss_fraction']),**{k:text(req[k],k,2000) for k in ('reason','expected_return_source','invalidation','exit')},**{k:req[k] for k in ('report_id','benchmark','check','parent_id') if req.get(k) is not None})
class Review:
    def __init__(self,market_store,assets,funds,monitor,lab,strategies):
        self.market_store=market_store;self.ledger=assets.ledger;self.funds=funds.store;self.monitor=monitor;self.lab=lab;self.strategies=strategies;self.path=market_store.path.with_name(FILE);self.lock=Lock();self.cached={}
        with closing(self.conn()) as c,c:
            if c.execute('pragma user_version').fetchone()[0] not in (0,1):raise Invalid('复盘数据库版本不兼容')
            c.executescript("""pragma journal_mode=WAL;create table if not exists records(id text primary key,kind text not null,at text not null,body text not null,sha text not null);create table if not exists weekly(slot text primary key,report_id text not null);pragma user_version=1;""")
    def conn(self):
        c=sqlite3.connect(self.path,timeout=5);c.row_factory=sqlite3.Row;return c
    def list_kind(self,k):
        with closing(self.conn()) as c:return [json.loads(r['body']) for r in c.execute('select body from records where kind=? order by at desc',(k,))]
    def get(self,id_,kind):
        if not isinstance(id_,str):raise Invalid('记录标识无效')
        with closing(self.conn()) as c:r=c.execute('select body,sha from records where id=? and kind=?',(id_,kind)).fetchone()
        if not r:raise Invalid('记录不存在')
        v=json.loads(r['body'])
        if hashof(v)!=r['sha']:raise Invalid('记录完整性异常')
        return v
    def save(self,k,v):
        at=stamp(now());v=dict(v,created_at=at);v['id']=hashof(v)
        with closing(self.conn()) as c,c:c.execute('insert into records values(?,?,?,?,?)',(v['id'],k,at,json.dumps(v,ensure_ascii=False,allow_nan=False),hashof(v)))
        return v
    def weekly(self,t,slot):
        # Invoked by the enabled R5 scheduler. No R5 read/lock from this path.
        dt=t.astimezone(CST)
        if dt.weekday()!=5 or dt.strftime('%H:%M')!='10:00' or slot!=dt.date().isoformat()+'T10:00':raise Invalid('无效每周触发时段')
        with closing(self.conn()) as c,c:
            c.execute('begin immediate');old=c.execute('select report_id from weekly where slot=?',(slot,)).fetchone()
            if old:return old['report_id']
            v=dict(health(self,stamp(t)),schedule_slot=slot,created_at=stamp(now()));v['id']=hashof(v)
            c.execute('insert into records values(?,?,?,?,?)',(v['id'],'health',v['created_at'],json.dumps(v,ensure_ascii=False,allow_nan=False),hashof(v)))
            c.execute('insert into weekly values(?,?)',(slot,v['id']))
            return v['id']
    def preview(self,rec):
        q=journal_record(rec);i=q['instrument'];st=stamp(now());r=None;par=None
        if q.get('report_id'):
            r=self.lab.dispatch('POST','report',{},dict(id=q['report_id']))['report']
            if r['instrument']!=i or r['created_at']>st:raise Invalid('研究报告不属于本证券或该时点')
        if q.get('parent_id'):
            par=self.get(q['parent_id'],'journal')
            if par['record']['instrument']!=i:raise Invalid('修订不能更换标的')
        if q.get('benchmark'):
            identity(q['benchmark'])
            if q['benchmark']==i:raise Invalid('基准应为不同标的')
        snap=None;bm=None
        if 'check' in q:
            ch=check_request(dict(q['check'],as_of=st))
            if ch['instrument']!=i:raise Invalid('冷静检查标的不同')
            snap=precheck(self,ch)
        else:_,_,sm=assets(self,st);snap=dict(as_of=st,positions=sm['positions'],nav=sm['nav'],warning='未执行六项冷静检查')
        if q.get('benchmark'):
            bh,bref=quote(self,q['benchmark'],clock(st).astimezone(CST).date().isoformat(),st)
            if bh is not None:bm=dict(instrument=q['benchmark'],value=fmt(bh),evidence=bref)
        value=dict(record=q,as_of=st,snapshot=snap,benchmark_baseline=bm,research_report=r,previous_id=par['id'] if par else None)
        dig=hashof(value)
        with self.lock:
            self.cached={k:v for k,v in self.cached.items() if clock(v['as_of'])+timedelta(minutes=15)>now()}
            if len(self.cached)>=20:self.cached.pop(next(iter(self.cached)))
            self.cached[dig]=value
        return dict(digest=dig,**value)
    def scorecard(self,st):
        out=[];dt=clock(st).astimezone(CST).date()
        for r in self.lab.all():
            if clock(r['created_at'])>clock(st):continue
            i=r['instrument'];start=clock(r['created_at']).astimezone(CST).date()
            initial=[e for e in r['evidence'] if e.get('key')==('unit_nav' if i.endswith(':fund') else 'CLOSE') and e['date']==start.isoformat() and e['value'] is not None]
            unique={D(str(e['value'])) for e in initial};x=next(iter(unique)) if len(unique)==1 else None
            # A benchmark can be selected only in a same-date frozen journal with
            # baseline exact-date data, not chosen after seeing horizon performance.
            preset=[j for j in self.list_kind('journal') if j['record'].get('report_id')==r['id'] and j.get('benchmark_baseline') and clock(j['created_at']).astimezone(CST).date()==start and clock(j['created_at'])<=clock(st)]
            benchmark=preset[-1]['benchmark_baseline'] if preset and len({j['benchmark_baseline']['instrument'] for j in preset})==1 else None
            hh=[]
            for n in (30,90,180,365):
                target=start+timedelta(days=n);row=dict(days=n,start=start.isoformat(),target=target.isoformat(),status='not_due' if target>dt else 'unknown',result=None,benchmark=None,evidence=None,basis='价格/单位净值变动（非总回报，未计公司行动）')
                if target<=dt and x and x>0:
                    z,e=quote(self,i,target.isoformat(),st)
                    if z is not None:
                        row.update(status='observed',result=float(z/x-1),evidence=dict(baseline=initial,endpoint=e))
                        if benchmark:
                            b0=D(benchmark['value']);b1,br=quote(self,benchmark['instrument'],target.isoformat(),st)
                            if b0>0 and b1 is not None:
                                rt=float(b1/b0-1);row['benchmark']=dict(instrument=benchmark['instrument'],result=rt,relative=row['result']-rt,basis='同区间价格/净值变动，非总回报',evidence=[benchmark['evidence'],br])
                hh.append(row)
            out.append(dict(id=r['id'],instrument=i,created_at=r['created_at'],as_of=r['as_of'],horizons=hh,original_model=r['model'],risk_warning='没有独立有效/误报/漏报标签；不计算判断正确率。'))
        comparisons=[]
        for run in self.strategies.dispatch('GET','state',{}, {})['runs']:
            if run['created_at']>st or run['mode']!='forward':continue
            r=self.strategies.read(run['id']);ref=r['request'].get('reference_id')
            if not ref:continue
            old=self.strategies.read(ref)
            comparisons.append(dict(id=r['id'],reference_id=ref,mode='forward',status='observed_research_only',historical=old['metrics'],forward=r['metrics'],warning='不同历史区间；不比较评级，不证明策略可实盘应用。'))
        return dict(rows=out,strategies=comparisons,as_of=st,warnings=['仅使用冻结报告的原始同日价格及事后授权的精确目标日资料；无匹配则未知。仅原判断当日已冻结的关联决策基准参与；没有则未知，不事后挑选。','收益、风险预测准确率、后续经营/估值偏差及实盘胜率无独立标签，不生成。'])
    def dispatch(self,method,name,params,req):
        if method=='GET' and name=='state':
            ids={i:dict(instrument=i,name=i) for i in self.market_store.instruments()}
            for e in self.lab.state()['instruments']:ids[e['instrument']]=e
            return dict(instruments=list(ids.values()),journals=[dict(id=r['id'],created_at=r['created_at'],**{k:r['record'][k] for k in ('instrument','reason','horizon_days')}) for r in self.list_kind('journal')],checks=[],reviews=self.list_kind('review')[:20],health_history=self.list_kind('health')[:20],reports=self.lab.state()['reports'],settings=dict(local_only=True))
        if method!='POST':raise Invalid('无效复盘操作')
        if name=='check':return precheck(self,req)
        if name=='journal-preview':shape(req,'record');return self.preview(req['record'])
        if name=='journal-save':
            shape(req,'record digest authorized');dig=req['digest']
            if not isinstance(dig,str) or req['authorized'] is not True:raise Invalid('确认无效')
            with self.lock:
                v=self.cached.get(dig)
                if not v or clock(v['as_of'])+timedelta(minutes=15)<=now() or journal_record(req['record'])!=v['record']:raise Invalid('预览失效或内容改变；需重新预览')
                del self.cached[dig]
            return dict(journal=self.save('journal',dict(v,digest=dig)))
        if name=='journal':shape(req,'id');return dict(journal=self.get(req['id'],'journal'))
        if name=='review':
            shape(req,'start end','as_of');st=cutoff(req.get('as_of'));return dict(review=self.save('review',retrospective(self,req['start'],req['end'],st)))
        if name=='health':shape(req,'','as_of');return self.save('health',health(self,cutoff(req.get('as_of'))))
        if name=='review-original':shape(req,'id');return dict(review=self.get(req['id'],'review'))
        if name=='health-original':shape(req,'id');return dict(health=self.get(req['id'],'health'))
        if name=='scorecard':shape(req,'','as_of');return self.scorecard(cutoff(req.get('as_of')))
        raise Invalid('未知复盘接口')
