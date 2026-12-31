"""Conservative as-known valuations and cashflow-adjusted returns; no network."""
import math,json
from datetime import timedelta
from collections import defaultdict
from contextlib import closing
from .ledger import Book,replay,D,ZERO,fmt,day
def price(store,book,a,i,d,cut,cache):
    key=(i,d,cut)
    if key not in cache:
        kind='nav' if i.endswith(':fund') else 'quote'; records=[]
        with closing(store.conn()) as db:
            sql="""with s as (select o.payload,row_number() over(partition by o.id order by ac.at desc,ac.n desc) n from observations o join activations ac on ac.id=o.id and ac.version=o.version where o.instrument=? and o.kind=? and o.bday<=? and o.first_seen<=? and o.available<=? and ac.at<=? and json_extract(o.payload,'$.mode')='user_file' and json_extract(o.payload,'$.provider')='local-import') select payload from s where n=1 and (?='nav' or json_extract(payload,'$.data.adjustment')='unadjusted') and json_extract(payload,'$.date')=(select max(json_extract(payload,'$.date')) from s where n=1 and (?='nav' or json_extract(payload,'$.data.adjustment')='unadjusted')) order by json_extract(payload,'$.date') desc"""
            for x in db.execute(sql,(i,kind,d,cut,cut,cut,kind,kind)):
                r=json.loads(x[0]);v=r['data'].get('nav' if kind=='nav' else 'close')
                if v is not None and not r['data'].get('suspended'):records.append(dict(date=r['date'],price=v,source=r['source'],ref=r['source_ref'],id=r['id'],version=r['version'],available_at=r['available_at'],first_seen=r['fetched_at'],basis='单位净值' if kind=='nav' else '不复权收盘价'))
                elif r['date']==d:records.append(dict(date=d,blocked='停牌；无当日可用价'))
            statuses=[dict(x) for x in db.execute("select status,detail from attempts where instrument=? and kind=? and target=? and at<=? and mode='user_file' and provider='local-import' order by at desc,n desc limit 1",(i,kind,d,cut))]
        cache[key]=records,statuses
    records,ss=cache[key];records=list(records)
    m=book.marks.get((a,i))
    if m:records.append(dict(price=m['price'],date=m['date'],source=m['source'],id=m.get('id'),ref=m.get('ref'),basis='本人确认的当日价格'))
    if not records:return None,'缺少价格凭据',None
    latest=max(r['date'] for r in records);group=[r for r in records if r['date']==latest];valid=[r for r in group if 'price' in r]
    if any('blocked' in r for r in group):return None,'停牌；未计入净资产',next(r for r in group if 'blocked' in r)
    if len({D(r['price']) for r in valid})!=1:return None,'价格来源冲突',dict(date=latest,sources=[r['source'] for r in valid])
    e=valid[0]
    if latest!=d:return None,'过期待更新',e
    if ss and ss[0]['status'] not in ('available',):return None,'源状态异常：'+ss[0]['status'],e
    return D(e['price']),'可用',e
def summary(store,b,d,cut,account,cache):
    ac={account} if account and account in b.seen else (set() if account else b.seen);cash_ok=bool(ac) and ac<=b.known
    cash=sum((b.cash[a] for a in ac if a in b.known),ZERO);subtotal=cash;positions=[];unreal=ZERO;full=cash_ok;basis_ok=True;groups=defaultdict(D);byid=defaultdict(D)
    for (a,i),p in b.positions.items():
        if a not in ac or not p['qty']:continue
        px,s,e=price(store,b,a,i,d,cut,cache);val=None if px is None else px*p['qty'];pnl=None if val is None or p['cost'] is None else val-p['cost']
        if val is None:full=False
        else:subtotal+=val;groups[p['industry']]+=val;byid[i]+=val
        if pnl is None:basis_ok=False
        else:unreal+=pnl
        positions.append(dict(account=a,instrument=i,qty=fmt(p['qty']),cost=fmt(p['cost']),price=fmt(px),value=fmt(val),pnl=fmt(pnl),status=s,evidence=e,industry=p['industry']))
    return dict(nav=fmt(subtotal) if full else None,cash=fmt(cash) if cash_ok else None,known_value=fmt(subtotal) if ac and (any(a in b.known for a in ac) or any(p['value'] is not None for p in positions)) else None,coverage=dict(priced=sum(p['value'] is not None for p in positions),total=len(positions),cash_known=cash_ok),positions=positions,unrealized=fmt(unreal) if basis_ok and ac else None,realized=fmt(sum((b.real[a] for a in ac),ZERO)) if ac and not b.unknown_real&ac else None,dividends=fmt(sum((b.div[a] for a in ac),ZERO)) if ac else None,expenses=fmt(sum((b.exp[a] for a in ac),ZERO)) if ac else None,industry={k:fmt(v) for k,v in groups.items()},concentration={k:fmt(v/subtotal) for k,v in byid.items()} if full and subtotal>0 else {})
def flow(r,account):
    if r['type'] in ('deposit','cash_open','withdraw') and (not account or r['account']==account):return D(r['amount'])*(-1 if r['type']=='withdraw' else 1)
    if r['type']=='transfer' and account in (r['account'],r['to']):return D(r['amount'])*(1 if account==r['to'] else -1)
    return ZERO
def xirr(items):
    v=defaultdict(D)
    for dt,n in items:v[dt]+=n
    pairs=sorted((day(dt),float(n)) for dt,n in v.items() if n)
    signs=[v>0 for _,v in pairs]
    if len(pairs)<2 or sum(a!=b for a,b in zip(signs,signs[1:]))!=1:return None,'现金流缺少异号或可能多解，未强算'
    base=pairs[0][0]; terms=[((dt-base).days/365,v) for dt,v in pairs]
    def f(k):
        maxexp=max(-k*t for t,_ in terms);return sum(v*math.exp(-k*t-maxexp) for t,v in terms)
    l,h=-30,30;fl=f(l)
    if fl*f(h)>=0:return None,'可解释区间无解'
    for _ in range(120):
        m=(l+h)/2
        if fl*f(m)>0:l=m
        else:h=m
    return str(math.expm1((l+h)/2)),'实际天数/365 年化'
def performance(store,rows,d,cut,account,cache,ending):
    def relevant(r):return not account or r['account']==account or r.get('to')==account
    rr=sorted(rows,key=lambda r:r['date']);real=[r for r in rr if relevant(r) and r['type'] not in ('mark','benchmark')]
    start=real[0]['date'] if real else None
    if start and not any(r['type']=='opening' for r in real):
        funded=next((r['date'] for r in real if flow(r,account)>0),None)
        if funded:start=funded
    days=(day(d)-day(start)).days if start else 0
    out=dict(twr=None,mwr=None,annualized=None,daily=None,net_profit=None,drawdown=None,days=days,start=start,reason='需要完整期初及期末估值',mwr_reason='缺少完整现金流',benchmark=None,benchmark_reason='缺少同一期间沪深300两端独立点位',curve=[],drawdown_reason='缺少完整逐日估值',short_period=bool(days<365))
    if not start:return out
    if any(r['type']=='opening' for r in real):out['reason']='含期初持仓快照，不能据此反推完整历史收益';return out
    bb=Book();anchor=None;factor=D(1);valid=True;flows=[];initial=ZERO;seen=set();date_flows=defaultdict(D);edges={}
    for r in rr:
        t=r['type'];a=r['account'];dt=r['date'];f=flow(r,account)
        if t not in ('mark','benchmark'):seen.add(a)
        if f:
            date_flows[dt]+=f;flows.append((dt,-f))
            if anchor is None and f>0:anchor=f;initial=f
            else:
                # A confirmed pre-flow value belongs to its account, not a multi-account aggregate.
                sk='to_pre_nav' if t=='transfer' and account==r['to'] else 'pre_nav'
                prev=None
                if sk in r and (account or not (bb.seen-{a})):prev=D(r[sk])
                elif not any(p['qty'] for (aa,_),p in bb.positions.items() if not account or aa==account):
                    vals=[aa for aa in bb.seen if not account or aa==account]
                    if vals and all(aa in bb.known for aa in vals):prev=sum((bb.cash[aa] for aa in vals),ZERO)
                if anchor is None or anchor<=0 or prev is None:valid=False
                else:factor*=prev/anchor
                anchor=prev+f if prev is not None else None
        bb.take(r);edges[dt]=(factor,anchor,valid)
    terminal=ending['nav']
    if terminal is None:return out
    ending_nav=D(terminal);out['net_profit']=fmt(ending_nav-sum(date_flows.values(),ZERO))
    out['mwr'],out['mwr_reason']=xirr(flows+[(d,ending_nav)])
    if valid and anchor is not None and anchor>0:
        rate=factor*ending_nav/anchor-1;out['twr']=fmt(rate);out['reason']='外部资金逐段链接，费税已入账'
        if days>=365 and rate>=-1:
            try:out['annualized']=str(math.expm1(math.log1p(float(rate))*365/days)) if rate>-1 else '-1'
            except (ValueError,OverflowError):pass
    else:out['reason']='缺少可复核的资金流前净资产，无法计算 TWR'
    prev=(day(d)-timedelta(days=1)).isoformat()
    if prev>=start:
        vv=summary(store,replay([r for r in rr if r['date']<=prev]),prev,cut,account,cache)['nav']
        if vv is not None:out['daily']=fmt(ending_nav-D(vv)-date_flows[d])
    benchmarks=defaultdict(set)
    for r in rr:
        if r['type']=='benchmark':benchmarks[r['date']].add(D(r['price']))
    if days and len(benchmarks[start])==len(benchmarks[d])==1:out.update(benchmark=fmt(next(iter(benchmarks[d]))/next(iter(benchmarks[start]))-1),benchmark_reason='同区间沪深300价格指数；不含分红')
    if not days or days>730 or (days+1)*max(1,len(bb.positions))>1200:return out
    current=day(start);j=0;cb=Book();peak=D(1);worst=ZERO;complete=True;seg=None
    while current<=day(d):
        dt=current.isoformat()
        while j<len(rr) and rr[j]['date']<=dt:cb.take(rr[j]);j+=1
        seg=edges.get(dt,seg);v=summary(store,cb,dt,cut,account,cache)['nav']
        if not seg or not seg[2] or not seg[1] or v is None:complete=False
        else:
            unit=seg[0]*D(v)/seg[1];peak=max(peak,unit);worst=min(worst,unit/peak-1);out['curve'].append(dict(date=dt,nav=v,twr=fmt(unit-1)))
        current+=timedelta(days=1)
    if complete:out.update(drawdown=fmt(-worst),drawdown_reason='逐日可核验的现金流调整峰谷跌幅（正数）')
    return out
