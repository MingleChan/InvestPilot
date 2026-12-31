"""Local-only authorized evidence. Append revisions, time-travel by both availability AND ingestion."""
import json, sqlite3
from contextlib import closing
from investpilot.data.domain import Invalid, obj, identity, day, clock, stamp, now, CST, text, source_ref, hashof
from .rules import METRICS, finite
def stock(v):
    v=identity(v)
    if not v.endswith(':stock'):raise Invalid('仅支持沪深 A 股股票标识，不自动转换 ETF 或基金')
    return v
def shape(x,allowed):
    obj(x)
    if set(x)-set(allowed.split()):raise Invalid('未识别字段：'+','.join(sorted(set(x)-set(allowed.split())))[:100])
    return x
def provenance(x,at):
    d=day(x.get('date'));a=clock(x.get('available_at'));s=text(x.get('source'),'source',140);r=source_ref(x.get('source_ref'))
    if d>a.astimezone(CST).date() or a>at:raise Invalid('业务日、可得时间、当前时间不一致')
    if any(c in (s+' '+r).lower() for c in ('akshare','akfamily','baostock.academic')):raise Invalid('学术专用来源不可导入到个人投资研究')
    return {'date':d.isoformat(),'available_at':stamp(a),'source':s,'source_ref':r}
def measurement(k,value,u,basis):
    m=METRICS[k];v=finite(value)
    if u!=m['unit']:raise Invalid(k+' 需要单位 '+m['unit'])
    if m['lo'] is not None and v<m['lo'] or m['hi'] is not None and v>m['hi'] or k in ('SHARES','OPEN','LOW','HIGH','CLOSE') and v<=0 or k in ('VOLUME','SHARES','DIVIDEND_YEARS') and not v.is_integer():raise Invalid(k+' 超出有效范围')
    basis=text(basis,'basis',200)
    if k in ('OPEN','HIGH','LOW','CLOSE') and any(v in basis.lower() for v in ('前复权','后复权','forward-adjusted','backward-adjusted','qfq','hfq')):raise Invalid(k+' 必须为未复权价格，所填口径相冲突')
    if k=='FCFE_PS' and any(v in basis.upper() for v in ('FCFF','企业自由现金流')):raise Invalid('股权现金流 FCFE 不能用企业现金流 FCFF 代替')
    if k=='EPS_TTM' and any(v in basis.upper() for v in ('预测EPS','远期EPS','FORWARD EPS')):raise Invalid('滚动已披露 EPS 不接受预测 EPS')
    return v,basis
def cutoff(v):
    d=clock(v) if v is not None else now()
    if d>now():raise Invalid('研究时点不能在未来')
    return stamp(d)
class ResearchStore:
    def __init__(self,market_store):
        self.market_store=market_store;self.path=market_store.path.with_name('research-r3.sqlite3')
        with closing(self.conn()) as db,db:
            if db.execute('pragma user_version').fetchone()[0] not in (0,1):raise Invalid('研究仓版本不兼容')
            db.executescript("""
                CREATE TABLE IF NOT EXISTS evidence(n INTEGER PRIMARY KEY,i TEXT NOT NULL,k TEXT NOT NULL,d TEXT NOT NULL,a TEXT NOT NULL,seen TEXT NOT NULL,version TEXT NOT NULL,body TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS ev_scope ON evidence(i,k,d,seen,n);
                CREATE TABLE IF NOT EXISTS notes(n INTEGER PRIMARY KEY,i TEXT NOT NULL,at TEXT NOT NULL,body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS valuations(n INTEGER PRIMARY KEY,i TEXT NOT NULL,at TEXT NOT NULL,version TEXT NOT NULL,body TEXT NOT NULL);
                PRAGMA user_version=1;
            """)
    def conn(self):
        db=sqlite3.connect(self.path,timeout=4);db.row_factory=sqlite3.Row;return db
    def import_(self,req,preview=False):
        shape(req,'authorized records schema_version')
        if type(req.get('schema_version',1))!=int or req.get('schema_version',1)!=1:raise Invalid('不支持的文件版本')
        if not preview and req.get('authorized') is not True:raise Invalid('先确认有权将该文件用于本地个人研究')
        rows=req.get('records')
        if not isinstance(rows,list) or not 1<=len(rows)<=200:raise Invalid('单批需要 1–200 个证券档案')
        at=now();seen=stamp(at);allrows=[];distinct=set()
        def add(i,k,v):
            key=(i,k,v['date'],v['source'] if not k.startswith('@') else '')
            if key in distinct:raise Invalid('批次同标的同指标同日存在重复或冲突；请逐项核对')
            distinct.add(key);allrows.append((i,k,v['date'],v['available_at'],seen,hashof(v),json.dumps(v,ensure_ascii=False)))
        for row in rows:
            shape(row,'instrument name industry business moat facts announcements source source_ref available_at date use_r1_manual use_manual_evidence')
            i=stock(row.get('instrument'));p=provenance(row,at)
            # New import templates use business names. Keep the normalized storage key
            # stable so reimporting the same profile does not create another version.
            flags = [row[key] for key in ('use_manual_evidence', 'use_r1_manual') if key in row]
            if any(type(flag) is not bool for flag in flags) or len(set(flags)) > 1:
                raise Invalid('数据引用授权必须是明确且一致的布尔值')
            consent = flags[0] if flags else False
            prof=dict(instrument=i,name=text(row.get('name'),'name',100),industry=text(row.get('industry'),'industry',80),use_r1_manual=consent,**p)
            for k in ('business','moat'):prof[k]=text(row[k],k,1500) if row.get(k) else ''
            add(i,'@profile',prof)
            facts=row.get('facts',[]);anns=row.get('announcements',[])
            if not isinstance(facts,list) or not isinstance(anns,list) or len(facts)+len(anns)>5000:raise Invalid('facts/announcements 需为有界数组')
            for f in facts:
                shape(f,'key value unit date available_at source source_ref basis');k=f.get('key')
                if not isinstance(k,str) or k not in METRICS:raise Invalid('未知研究指标：'+str(k)[:40])
                u=f.get('unit');v,basis=measurement(k,f.get('value'),u,f.get('basis'))
                pr=provenance(f,at)
                add(i,k,dict(key=k,value=v,unit=u,basis=basis,**pr))
            for a in anns:
                shape(a,'id title date available_at source source_ref');q=provenance(a,at);ident=text(a.get('id'),'公告id',120)
                add(i,'@news:'+ident,dict(id=ident,title=text(a.get('title'),'公告标题',350),**q))
        if preview:return dict(received=len(rows),evidence=len(allrows),inserted=0,duplicates=0)
        new=dup=0
        with closing(self.conn()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            for row in allrows:
                prev=db.execute("select version from evidence where i=? and k=? and d=? and (substr(k,1,1)='@' or json_extract(body,'$.source')=?) order by n desc limit 1",(*row[:3],json.loads(row[-1])['source'])).fetchone()
                if prev and prev[0]==row[5]:dup+=1;continue
                db.execute('insert into evidence(i,k,d,a,seen,version,body) values(?,?,?,?,?,?,?)',row);new+=1
        return dict(received=len(rows),inserted=new,duplicates=dup)
    def universe(self,st):
        with closing(self.conn()) as db:
            return [dict(instrument=r['i'],name=r['name'],industry=r['industry']) for r in db.execute("""select i,json_extract(body,'$.name') name,json_extract(body,'$.industry') industry from (select *,row_number() over(partition by i order by d desc,n desc) rank from evidence where k='@profile' and seen<=? and a<=?) where rank=1 order by i""",(st,st))]
    def read(self,i,st):
        stock(i)
        with closing(self.conn()) as db,db:
            db.execute('BEGIN')
            rows=[(r['k'],dict(json.loads(r['body']),version=r['version'],recorded_at=r['seen'])) for r in db.execute("""select * from (select *,row_number() over(partition by k,d,case when substr(k,1,1)='@' then '' else json_extract(body,'$.source') end order by n desc) rank from evidence where i=? and a<=? and seen<=?) where rank=1 order by d desc,k""",(i,st,st))]
            note=db.execute('select body from notes where i=? and at<=? order by n desc limit 1',(i,st)).fetchone()
        prof=next((v for k,v in rows if k=='@profile'),None)
        if not prof:raise Invalid('该证券没有此时点可见的已授权档案')
        hist=[v for k,v in rows if not k.startswith('@')];anns=[v for k,v in rows if k.startswith('@news:')]
        if prof['use_r1_manual']:
            truncated=[];rejected=[]
            for kind in ('quote','financial','announcement'):
                state=self.market_store.read(i,kind,as_of=st,provider='local-import')
                if state['truncated']:truncated.append(kind)
                for e in state['history']:
                    if e['mode']!='user_file' or 'akshare' in (e['source']+' '+e['source_ref']).lower():continue
                    v=e['data'];p={k:e[k] for k in ('date','available_at','source','source_ref','version')};p['recorded_at']=e['fetched_at']
                    if kind=='announcement':
                        anns.append(dict(title=v['title'],id=e['id'],**p));continue
                    fs={}
                    if kind=='quote' and v['adjustment']=='unadjusted' and not v['suspended']:fs={k.upper():(v[k],METRICS[k.upper()]['unit'],'R1 未复权日线') for k in ('open','low','high','close','volume') if k in v}
                    elif kind=='financial' and v['metric'] in METRICS and v['unit']==METRICS[v['metric']]['unit']:fs={v['metric']:(v['value'],v['unit'],v['basis'])}
                    for k,(val,u,b) in fs.items():
                        try:n,b=measurement(k,val,u,b)
                        except Invalid as err:
                            rejected.append(dict(key=k,date=p['date'],source=p['source'],source_ref=p['source_ref'],reason=str(err)));continue
                        hist.append(dict(key=k,value=n,unit=u,basis=b,**p))
            prof['r1_history_truncated']=truncated;prof['r1_rejected']=rejected
        hist.sort(key=lambda v:(v['date'],v['available_at']),reverse=True)
        from collections import defaultdict
        grouped=defaultdict(list)
        for f in hist:grouped[f['key'],f['date']].append(f)
        usable=[];blocked=set();metrics={};conflicts=[]
        for (k,d),fs in grouped.items():
            if len({(f['value'],f['unit'],f['basis']) for f in fs})>1:
                conflicts.append(dict(key=k,date=d,evidence=fs))
                if k not in metrics:blocked.add(k)
            else:
                usable.append(fs[0])
                if k not in blocked:metrics.setdefault(k,fs[0])
        prof['conflicts']=conflicts;hist=usable
        return prof,hist,metrics,sorted(anns,key=lambda v:v['date'],reverse=True),json.loads(note[0]) if note else dict(thesis='',watch='',exit='')
    def save_valuation(self,i,snapshot,scenario):
        ver=hashof(dict(instrument=i,method=snapshot['method'],scenarios=scenario,input_versions=[(f['key'],f['version']) for f in snapshot['inputs']],profile_version=snapshot['profile_version'],engine='v1'))
        at=stamp(now());snapshot=dict(snapshot,version=ver,created_at=at,requested_scenarios=scenario)
        with closing(self.conn()) as db,db:
            db.execute('insert into valuations(i,at,version,body) values(?,?,?,?)',(i,at,ver,json.dumps(snapshot,ensure_ascii=False)))
        return snapshot
    def valuations(self,i,st):
        with closing(self.conn()) as db:return [json.loads(r[0]) for r in db.execute('select body from valuations where i=? and at<=? order by n desc limit 20',(i,st))]
    def save_note(self,x):
        shape(x,'instrument thesis watch exit');i=stock(x.get('instrument'));self.read(i,cutoff(None))
        note={}
        for k in ('thesis','watch','exit'):
            t=x.get(k,'')
            if not isinstance(t,str) or len(t)>2000 or any(ord(c)<32 and c not in '\r\n\t' for c in t):raise Invalid('笔记不是有效文本或超长')
            note[k]=t.strip()
        with closing(self.conn()) as db,db:db.execute('insert into notes(i,at,body) values(?,?,?)',(i,stamp(now()),json.dumps(note,ensure_ascii=False)))
        return {'plan':note}
