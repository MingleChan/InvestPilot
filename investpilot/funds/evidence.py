"""Explicitly authorized, append-only fund disclosures. Never acquires external data."""
from contextlib import closing
from pathlib import Path
import sqlite3, json, math
from investpilot.data.domain import Invalid,clock,now,day,stamp,CST,text,identity,source_ref,obj,hashof

FILE='funds-r4.sqlite3'
SPECS={
 'profile':('name category','benchmark peer_group'),
 'nav':('unit_nav','total_return_index shares_basis'),
 'benchmark':('level',''),
 'fees':('','management custody subscription redemption'),
 'portfolio':('holdings','industries style aum_cny manager manager_since'),
 'trade':('open',''),
 'valuation':('percentile','')}
def shape(v,required='',optional=''):
    obj(v); wanted=set(required.split()); extra=set(v)-wanted-set(optional.split())
    if extra or wanted-set(v):raise Invalid('字段缺失或未知：'+', '.join(sorted(extra|(wanted-set(v)))))
def num(v,lo=0,hi=1e15):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise Invalid('需要范围内的有限数字，不接受百分数字符串')
    return float(v)
def frac(v):return num(v,0,1)
def fund(v):
    i=identity(v)
    if i.endswith(':stock'):raise Invalid('此处须为基金或场内 ETF')
    return i
def cutoff(v):
    t=now() if v is None else clock(v)
    if t>now():raise Invalid('不能使用未来时点')
    return stamp(t)
def basket(rows,equities=False):
    if not isinstance(rows,list) or len(rows)>500:raise Invalid('无效的权重列表')
    ret={}
    for r in rows:
        shape(r,'instrument weight')
        i=identity(r['instrument'])
        if equities and not i.endswith(':stock'):raise Invalid('只接受可辨识的直接持股，其他计入未穿透部分')
        if i in ret:raise Invalid('权重列表包含重复标的')
        ret[i]=frac(r['weight'])
    if math.fsum(ret.values())>1+1e-12:raise Invalid('组合权重之和超过 100%')
    return ret
def norm(r,at):
    shape(r,'instrument kind date available_at source_ref data','currency')
    i=fund(r['instrument']);k=r['kind'];d=day(r['date']);a=clock(r['available_at'])
    if a>clock(at) or d>a.astimezone(CST).date():raise Invalid('日期/披露时间在未来或披露早于业务日')
    if r.get('currency','CNY')!='CNY':raise Invalid('只支持人民币，不会静默换算')
    if not isinstance(k,str) or k not in SPECS:raise Invalid('未知基金证据类型')
    x=dict(obj(r['data']));shape(x,*SPECS[k]);ref=source_ref(r['source_ref'])
    if k=='profile':
        if x['category'] not in ('active','index'):raise Invalid('category 仅支持 active 或 index')
        for n in ('name','benchmark','peer_group'):
            if n in x:x[n]=text(x[n],n,100)
    if k=='nav':
        for n in ('unit_nav','total_return_index'):
            if n in x:x[n]=num(x[n],1e-12)
        if 'shares_basis' in x and x['shares_basis']!='unchanged':raise Invalid('shares_basis 仅支持 unchanged：源文件确认当期无分红和拆并')
    if k=='benchmark':x['level']=num(x['level'],1e-12)
    if k=='fees':
        if not x:raise Invalid('至少填写一项费率；零费率须显式填写')
        for n in x:x[n]=frac(x[n])
    if k=='portfolio':
        x['holdings']=[dict(instrument=j,weight=w) for j,w in sorted(basket(x['holdings'],True).items())]
        if 'industries' in x:
            if not isinstance(x['industries'],dict) or len(x['industries'])>100:raise Invalid('行业权重无效')
            x['industries']={text(n,'industry',50):frac(w) for n,w in x['industries'].items()}
            if math.fsum(x['industries'].values())>1+1e-12:raise Invalid('行业权重超过 100%')
        for n in ('manager','style'):
            if n in x:x[n]=text(x[n],n,100)
        if 'manager_since' in x and ('manager' not in x or day(x['manager_since'])>d):raise Invalid('经理起任日与报告期不符')
        if 'aum_cny' in x:x['aum_cny']=num(x['aum_cny'])
    if k=='trade' and type(x['open']) is not bool:raise Invalid('open 须为布尔值')
    if k=='valuation':x['percentile']=frac(x['percentile'])
    return dict(instrument=i,kind=k,date=d.isoformat(),available_at=stamp(a),source_ref=ref,currency='CNY',data=x)

def select(rows,as_of,field='available_at'):
    # Returns a single evidence row per kind/day. Newer revisions of same source at a
    # documented later time supersede; contradictory independent sources stay unknown.
    groups={}
    for r in rows:
        if r[field]>as_of:continue
        key=(r['instrument'],r['kind'],r['date'])
        groups.setdefault(key,{})[r['source_ref']]=r
    out={};bad=set()
    for key,src in groups.items():
        vs=list(src.values())
        if len({hashof(r['data']) for r in vs})>1:bad.add(key);continue
        out[key]=max(vs,key=lambda r:(r['available_at'],r['version']))
    return out,bad

class Store:
    def __init__(self,market_store):
        self.path=Path(market_store.path).with_name(FILE)
        with closing(self.conn()) as c,c:
            if c.execute('pragma user_version').fetchone()[0] not in (0,1):raise Invalid('基金数据库版本不兼容')
            c.executescript("""pragma journal_mode=WAL;create table if not exists evidence
             (n integer primary key,i text not null,k text not null,d text not null,a text not null,
              ref text not null,seen text not null,v text not null unique,body text not null,
              unique(i,k,d,a,ref));create index if not exists scoped on evidence(i,a,seen);
             pragma user_version=1;""")
    def conn(self):
        c=sqlite3.connect(self.path,timeout=5);c.row_factory=sqlite3.Row;return c
    def ingest(self,req,preview):
        shape(req,'records','authorized digest')
        rr=req['records']
        if not isinstance(rr,list) or not 1<=len(rr)<=2000:raise Invalid('每批 1–2000 条记录')
        at=stamp(now());rs=[norm(r,at) for r in rr];dig=hashof(rs)
        if not preview and (req.get('authorized') is not True or req.get('digest')!=dig):raise Invalid('需明确授权并使用当前预览的摘要')
        n=0;seen={};summary={}
        with closing(self.conn()) as c,c:
            for r in rs:
                k=(r['instrument'],r['kind'],r['date'],r['available_at'],r['source_ref']);v=hashof(r)
                q=c.execute('select v from evidence where i=? and k=? and d=? and a=? and ref=?',k).fetchone()
                if seen.get(k,v)!=v or (q and q['v']!=v):raise Invalid('同一来源版本内容冲突；须提供真实的修订发布时间')
                seen[k]=v;summary[r['kind']]=summary.get(r['kind'],0)+1
                if not preview:n+=c.execute('insert or ignore into evidence(i,k,d,a,ref,seen,v,body) values(?,?,?,?,?,?,?,?)',(*k,at,v,json.dumps(r,ensure_ascii=False,sort_keys=True))).rowcount
        return dict(count=len(rs),summary=summary,digest=dig,inserted=n,mode='preview' if preview else 'authorized_local')
    def rows(self,st):
        with closing(self.conn()) as c:
            return [dict(json.loads(r['body']),version=r['v'],first_seen=r['seen']) for r in c.execute('select body,v,seen from evidence where seen<=? and a<=? order by a,n',(st,st))]
