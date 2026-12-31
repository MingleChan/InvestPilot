"""Opt-in immutable daily research runs; nothing in this module sends orders."""
from contextlib import closing
from threading import Lock
import sqlite3,json
from .engine import *
FILE='strategies-r7.sqlite3'
def plans():
    return [dict(id=i,label=l,priority=p,available=a,description=d,risk='模型是假设；日线开盘资格、现金、历史成交量及显式公司行动资料约束；不能代替真实成交。',params=dict(P)) for i,l,p,a,d in STRATEGIES]
def example():
    i='SSE:599999:etf';a=date(2020,1,1);rows=[]
    for n in range(45):
        d=a+timedelta(days=n);k=d.isoformat();r=dict(instrument=i,date=k,session=d.weekday()<5,available_at=k+'T20:00:00+08:00',source_ref='file:synthetic-format.json')
        if r['session']:
            v=round(1+(n%9)*.045,3);r.update(open=v,close=v,volume=100000,suspended=False,buy_allowed=True,sell_allowed=True,corporate_actions='none',lot_size=100,settlement='T+1')
        rows.append(r)
    return dict(strategy='grid',instruments=[i],start=rows[0]['date'],end=rows[-1]['date'],split='2020-01-25',capital=10000,params=dict(P),costs=dict(commission=.0003,min_commission=5,sell_tax=0,slippage=.001,participation=.01),seed=123,dataset=dict(mode='synthetic',universe='named',rows=rows))
WARN=['日线研究：信号仅在当日资料可见后产生，下一开放日开盘才假设成交；开盘方向许可和全日成交量仅是资料声明，不能证明真实撮合或盘口流动性。',
      '长仓现金账户；同一标的当日最多一方向成交，卖出先于其它标的买入；没有盘中网格、融资或实际下单。采用上一个已知交易日成交量作容量上限，当日成交量不足则事后拒绝。',
      '全样本、训练及样本外分别从同样初始现金启动；参数不自动优化；压力/敏感性和独立滚动窗口仅描述条件，并非通过实盘验收。',
      '基金分红、送转、拆并、除权、退市及历史指数成分尚未完整处理；仅接受逐日无公司行动声明。命名样本或用户声明完整的股池不证明无幸存者偏差。',
      '停牌持有市值只以最近已知历史标记参考，风险指标不签；期末过期不算累计收益。未授权真实长期前向模拟、真实成交及独立策略验证；所有策略一律研究区展示，不晋升正式机会。风险利率=0；波动按252交易日估计。']
class Lab:
    def __init__(self,market_store):
        self.path=market_store.path.with_name(FILE);self.lock=Lock();self.pending={}
        with closing(self.conn()) as c,c:
            if c.execute('pragma user_version').fetchone()[0] not in (0,1):raise Invalid('策略数据库版本不兼容')
            c.executescript("""pragma journal_mode=WAL;create table if not exists experiments(id text primary key,at text not null,body text not null,sha text not null);pragma user_version=1;""")
    def conn(self):
        c=sqlite3.connect(self.path,timeout=5);c.row_factory=sqlite3.Row;return c
    def read(self,i):
        if not isinstance(i,str):raise Invalid('实验编号无效')
        with closing(self.conn()) as c:r=c.execute('select body,sha from experiments where id=?',(i,)).fetchone()
        if not r:raise Invalid('实验不存在')
        x=json.loads(r['body'])
        if hashof(x)!=r['sha']:raise Invalid('实验完整性校验失败')
        return x
    def forward_check(self,q):
        if q['mode']=='forward':
            prior=self.read(q.get('reference_id'))
            old=prior['request']
            if q['start']<=old['end'] or day(q['start'])<=clock(prior['created_at']).astimezone(CST).date() or any(clock(x['available_at'])<=clock(prior['created_at']) for x in q['dataset']['rows']) or old['mode']!='historical' or q['dataset']['mode']!=old['dataset']['mode'] or any(q[k]!=old[k] for k in ('strategy','params','costs','instruments','capital','benchmark','seed')):raise Invalid('前向实验开始日须晚于历史窗口及原实验真实创建日，并冻结其策略、参数、成本、标的、资金、种子')
        elif q.get('reference_id'):raise Invalid('历史实验不能指定前向引用')
    def preview(self,req):
        q=request(req);self.forward_check(q);dig=hashof(q);p=dict(digest=dig,request=q,as_of=q['as_of'],summary=dict(rows=len(q['dataset']['rows']),open_days=sum(r['session'] for r in q['dataset']['rows'])//len(set(q['instruments'])|({q['benchmark']} if q['benchmark'] else set())),dataset_mode=q['dataset']['mode'],universe=q['dataset']['universe']),warnings=WARN)
        with self.lock:
            self.pending={k:v for k,v in self.pending.items() if clock(v[0])+timedelta(minutes=15)>now()}
            if len(self.pending)>=4:self.pending.pop(next(iter(self.pending)))
            self.pending[dig]=(stamp(now()),q)
        return p
    def dispatch(self,method,name,params,req):
        if method=='GET' and name=='state':
            with closing(self.conn()) as c:lists=[json.loads(r[0]) for r in c.execute('select body from experiments order by at desc limit 50')]
            return dict(strategies=plans(),instruments=[],runs=[{k:x[k] for k in ('id','strategy','created_at','mode','status','dataset_mode')} for x in lists],example=example(),warnings=WARN)
        if method!='POST':raise Invalid('实验请求无效')
        if name=='preview':return self.preview(req)
        if name=='report':shape(req,'id');return dict(report=self.read(req['id']))
        if name!='run':raise Invalid('未知策略接口')
        dig=req.get('digest')
        if not isinstance(dig,str) or req.get('authorized') is not True:raise Invalid('必须明确确认数据权限和预览摘要')
        with self.lock:
            v=self.pending.get(dig)
            if not v or clock(v[0])+timedelta(minutes=15)<=now():raise Invalid('预览失效，请重新预览')
            q=request(dict(req,as_of=req.get('as_of') or v[1]['as_of']))
            if q!=v[1] or hashof(q)!=dig:raise Invalid('数据或参数改变，需重新核对预览')
            del self.pending[dig]
        self.forward_check(q)
        train_end=(day(q['split'])-timedelta(days=1)).isoformat()
        main=simulate(q);train=simulate(q,end=train_end);test=simulate(q,start=q['split'])
        sensitivity=[]
        for factor in (.8,1.2):
            p=dict(q['params'],threshold=min(.5,q['params']['threshold']*factor),lookback=max(3 if q['strategy'] in ('trend_pullback','dual_ma') else 2,min(120,round(q['params']['lookback']*factor))))
            x=simulate(q,start=q['split'],parameter=p);sensitivity.append(dict(parameters=p,metrics=x['metrics']))
        stress=simulate(q,costs=dict(q['costs'],commission=q['costs']['commission']*2,min_commission=q['costs']['min_commission']*2,sell_tax=q['costs']['sell_tax']*2,slippage=q['costs']['slippage']*2,participation=q['costs']['participation']/2))
        rolling=[]
        for delta in (30,90):
            st=(day(q['end'])-timedelta(days=delta)).isoformat()
            if st>=q['start']:rolling.append(dict(days=delta,**simulate(q,start=st)['metrics']))
        benchmark=None
        if q['benchmark']:
            b=simulate(dict(q,instruments=[q['benchmark']]),strategy='hold',parameter=dict(q['params'],weight=1))
            benchmark=dict(instrument=q['benchmark'],metrics=b['metrics'],trades=b['trades'],equity=b['equity'],description='首个可知收盘后的下一开放日尝试一次买入，持有基准；日线阈值和现金容量约束仍适用')
            v=b['metrics']['cumulative_return'];r=main['metrics']['cumulative_return']
            main['metrics']['excess_return']=r-v if r is not None and v is not None else None
        else:main['metrics']['excess_return']=None
        at=stamp(now());out=dict(strategy=q['strategy'],mode=q['mode'],status='research_only',created_at=at,engine=ENGINE,seed=q['seed'],dataset_mode=q['dataset']['mode'],dataset_digest=hashof(q['dataset']),digest=dig,request=q,**main,train=train,test=test,sensitivity=sensitivity,stress=stress,rolling=rolling,benchmark=benchmark,warnings=WARN)
        out['result_digest']=hashof({k:v for k,v in out.items() if k!='created_at'});out['id']=hashof(out)
        with closing(self.conn()) as c,c:c.execute('insert into experiments values(?,?,?,?)',(out['id'],at,json.dumps(out,ensure_ascii=False,allow_nan=False),hashof(out)))
        return dict(report=out)
