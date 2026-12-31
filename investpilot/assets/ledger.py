"""Private confirmed CNY ledger. Never fetches quotes or places an order."""
from collections import defaultdict
from contextlib import closing
from decimal import Decimal as D
import json, sqlite3
from investpilot.data.domain import Invalid, obj, identity, day, stamp, now, CST, text, number, hashof
TYPES={'cash_open':'期初现金','opening':'期初持仓','deposit':'入金','withdraw':'出金','buy':'买入','sell':'卖出','dividend':'现金分红','fee':'费用','split':'送转拆股','transfer':'账户间转账','mark':'手工价格凭据','benchmark':'沪深300指数点位'}
SPEC={'cash_open':'amount','opening':'instrument qty cost? industry?','deposit':'amount pre_nav?','withdraw':'amount pre_nav?','buy':'instrument qty price fee? tax? industry?','sell':'instrument qty price fee? tax?','dividend':'instrument amount tax?','fee':'amount','split':'instrument ratio','transfer':'amount to pre_nav? to_pre_nav?','mark':'instrument price','benchmark':'price'}
ZERO=D(0)
def fmt(x):return None if x is None else format(x,'f')
def normalized(row):
    row={k:v for k,v in obj(row).items() if v not in ('',None)}
    t=row.get('type')
    if not isinstance(t,str) or t not in TYPES:raise Invalid('未知事件类型')
    fields=SPEC[t].split();common={'type','date','account','source','ref','currency'}
    if set(row)-common-{x.rstrip('?') for x in fields}:raise Invalid('含不适用的列：'+','.join(sorted(set(row)-common-{x.rstrip('?') for x in fields})))
    if row.get('currency','CNY')!='CNY':raise Invalid('仅支持人民币')
    date=day(row.get('date'))
    if date>now().astimezone(CST).date():raise Invalid('不能录入未来事件')
    r=dict(type=t,date=date.isoformat(),account=text(row.get('account'),'账户',64),source=text(row.get('source'),'来源',240))
    if 'ref' in row:r['ref']=text(row['ref'],'流水号',128)
    for f in fields:
        k=f.rstrip('?');v=row.get(k)
        if k not in row and f.endswith('?'):continue
        if k=='instrument':r[k]=identity(v)
        elif k in ('industry','to'):r[k]=text(v,k,64)
        else:
            s=number(v,0,strict=k in ('qty','price','ratio') or (k=='amount' and t!='cash_open'))
            if len(s)>26 or D(s)>D('1e16'):raise Invalid('数值超出支持范围')
            r[k]=s
    if t=='transfer' and r['to']==r['account']:raise Invalid('不能转入同一账户')
    return r
def key(r):
    if r.get('ref'):return hashof([r['account'],r['ref']])
    return hashof({k:v for k,v in r.items() if k not in ('source','industry')})
class Book:
    def __init__(self):
        self.cash=defaultdict(D);self.known=set();self.seen=set();self.positions={};self.marks={};self.bench=[];self.real=defaultdict(D);self.div=defaultdict(D);self.exp=defaultdict(D);self.unknown_real=set();self.snap=set();self.opened=set()
    def take(self,r):
        t,a=r['type'],r['account'];i=r.get('instrument');x=lambda k:D(r.get(k,0));amt=x('amount');q=x('qty');fees=x('fee')+x('tax')
        if t=='mark':self.marks[(a,i)]=r;return
        if t=='benchmark':self.bench.append(r);return
        first=a not in self.seen;self.seen.add(a)
        if first and t in ('buy','withdraw','fee','transfer'):raise Invalid('新账户应先登记期初现金或资金来源')
        if t=='cash_open':
            if a in self.opened:raise Invalid('期初现金必须早于该账户现金变动且只能设置一次')
            self.known.add(a);self.cash[a]=amt
        elif t=='deposit':
            if first:self.known.add(a)
            self.cash[a]+=amt
        elif t in ('withdraw','fee','transfer'):
            self.cash[a]-=amt
            if t=='fee':self.exp[a]+=amt
            if t=='transfer':
                if r['to'] not in self.seen:self.known.add(r['to'])
                self.cash[r['to']]+=amt;self.seen.add(r['to']);self.opened.add(r['to'])
        elif t in ('opening','buy','sell','split','dividend'):
            p=self.positions.setdefault((a,i),dict(qty=ZERO,cost=ZERO,industry='未分类'))
            if t=='opening':
                if (a,i) in self.snap or p['qty']!=0:raise Invalid('不能重复建立期初持仓')
                p['qty']=q;p['cost']=x('cost') if 'cost' in r else None;self.snap.add((a,i))
            elif t=='buy':
                val=q*x('price')+fees;self.cash[a]-=val;p['qty']+=q
                if p['cost'] is not None:p['cost']+=val
                self.exp[a]+=fees
            elif t=='sell':
                if q>p['qty']:raise Invalid('卖出数量超过可用持仓')
                val=q*x('price')-fees;self.cash[a]+=val
                if p['cost'] is not None:
                    basis=p['cost']*q/p['qty'];p['cost']-=basis;self.real[a]+=val-basis
                else:self.unknown_real.add(a)
                p['qty']-=q;self.exp[a]+=fees
                if not p['qty']:p['cost']=ZERO
            elif t=='split':
                if not p['qty']:raise Invalid('拆股需要已有持仓')
                p['qty']*=x('ratio')
            else:
                if not p['qty']:raise Invalid('分红需要已有持仓')
                self.cash[a]+=amt-x('tax');self.div[a]+=amt-x('tax');self.exp[a]+=x('tax')
            if r.get('industry'):p['industry']=r['industry']
        if t not in ('opening','split'):self.opened.add(a)
        if self.cash[a]<0:raise Invalid('现金不足或缺少可证实的期初现金；请先补齐资金记录')
def replay(rows):
    b=Book()
    for r in sorted(rows,key=lambda x:x['date']):b.take(r)
    return b
class Ledger:
    def __init__(self,path):
        self.path=path
        with closing(self.conn()) as db:
            version=db.execute('pragma user_version').fetchone()[0]
            if version not in (0,1):raise Invalid('不支持此 资产数据库版本；未修改')
            if version==0 and db.execute("select count(*) from sqlite_master where type='table' and name not like 'sqlite_%'").fetchone()[0]:raise Invalid('未识别的数据库；未修改')
            db.executescript("""PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS ledger(n INTEGER PRIMARY KEY,id TEXT UNIQUE,body TEXT NOT NULL,at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cancellations(id TEXT PRIMARY KEY,reason TEXT,at TEXT);
CREATE TABLE IF NOT EXISTS batches(digest TEXT PRIMARY KEY,at TEXT);
CREATE TABLE IF NOT EXISTS profile(n INTEGER PRIMARY KEY CHECK(n=1),body TEXT NOT NULL);PRAGMA user_version=1;""")
    def conn(self):
        c=sqlite3.connect(self.path,timeout=10);c.row_factory=sqlite3.Row;return c
    @staticmethod
    def read(db,cut='9999',with_cancel=False):
        return [dict(json.loads(x['body']),id=x['id'],recorded_at=x['at']) for x in db.execute('SELECT l.* FROM ledger l WHERE l.at<=? AND (? OR NOT EXISTS(SELECT 1 FROM cancellations c WHERE c.id=l.id AND c.at<=?)) ORDER BY n',(cut,with_cancel,cut))]
    def batch(self,rows,confirmed=None):
        if not isinstance(rows,list) or not 1<=len(rows)<=500:raise Invalid('每批需 1–500 条')
        norm=[]
        for n,r in enumerate(rows,1):
            try:norm.append(normalized(r))
            except Invalid as e:raise Invalid(f'第 {n} 行：{e}') from e
        dg=hashof(norm);at=stamp(now())
        with closing(self.conn()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            if confirmed is not None and dg!=confirmed:raise Invalid('预览已修改，请重新预览')
            if confirmed and db.execute('select 1 from batches where digest=?',(dg,)).fetchone():return dict(count=0,digest=dg,duplicate=True)
            old=self.read(db);keys={key({k:v for k,v in r.items() if k not in ('id','recorded_at')}) for r in old}
            for n,r in enumerate(norm,1):
                k=key(r)
                if k in keys:raise Invalid(f'第 {n} 行：重复事件；同日真实同额的多笔交易请填写各自原始流水号')
                keys.add(k)
            b=replay(old+norm)
            if confirmed:
                for n,r in enumerate(norm):db.execute('insert into ledger(id,body,at) values(?,?,?)',(hashof([dg,n,at]),json.dumps(r,ensure_ascii=False),at))
                db.execute('insert into batches values(?,?)',(dg,at))
            return dict(rows=norm,count=len(norm),digest=dg,cash={a:fmt(b.cash[a]) if a in b.known else None for a in b.seen},duplicate=False)
    def cancel(self,id,reason):
        reason=text(reason,'冲销原因',240)
        with closing(self.conn()) as db,db:
            db.execute('BEGIN IMMEDIATE');rows=self.read(db)
            if not any(r['id']==id for r in rows):raise Invalid('事件不存在或已冲销')
            replay([r for r in rows if r['id']!=id]);db.execute('insert into cancellations values(?,?,?)',(id,reason,stamp(now())));return {'cancelled':id}
