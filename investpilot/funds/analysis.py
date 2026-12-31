"""Bounded, evidence-only analytics. Null always means unknown/not comparable, not zero."""
from datetime import timedelta
from statistics import mean,stdev
from math import sqrt,fsum,log,exp,isfinite
from .evidence import *

def ref(r):
    return {k:r[k] for k in ('instrument','kind','date','available_at','first_seen','source_ref','version')} if r else None
class Book:
    def __init__(self,rs,st):
        self.rows=rs;self.st=st;self.ok,self.bad=select(rs,st)
        self.keys=set(self.ok)|self.bad
    def series(self,i,k):
        return [self.ok[key] for key in sorted(self.ok) if key[:2]==(i,k)]
    def latest(self,i,k):
        keys=[key for key in self.keys if key[:2]==(i,k)]
        return self.ok.get(max(keys)) if keys else None
    def conflicted(self,i,k):
        return any(key[:2]==(i,k) for key in self.bad)
def details(row):
    return dict(row['data'],evidence=ref(row)) if row else None
def level_series(nav):
    if len(nav)<2:return None,{}
    if all('total_return_index' in r['data'] for r in nav):key='total_return_index'
    elif all(r['data'].get('shares_basis')=='unchanged' for r in nav):key='unit_nav'
    else:return None,{}
    return key,{r['date']:r['data'][key] for r in nav}
def annual(base,days):
    try:
        a=(log(base)*365.25/days)
        if a>700:return None
        return exp(a)-1
    except (ValueError,ZeroDivisionError,OverflowError):return None
def window_metric(prices,left,right):
    return prices[right]/prices[left]-1 if left in prices and right in prices else None

def metrics(b,i):
    nav=b.series(i,'nav');basis,series=level_series(nav)
    if b.conflicted(i,'nav'):basis,series=None,{}
    keys=sorted(series);p=b.latest(i,'profile');benchmark_name=p and p['data'].get('benchmark')
    bm={r['date']:r['data']['level'] for r in b.series(i,'benchmark')} if benchmark_name and not b.conflicted(i,'benchmark') else {}
    # Benchmark label changes make an anonymous level series incomparable across the break.
    if series and (b.conflicted(i,'profile') or any(r['data'].get('benchmark')!=benchmark_name for r in b.series(i,'profile') if r['date']<=max(series))):bm={}
    m=dict(basis=basis,n=len(keys),start=keys[0] if keys else None,end=keys[-1] if keys else None,
           cumulative_return=None,annualized_return=None,maximum_drawdown=None,recovery_days=None,
           volatility=None,sharpe_zero_rate=None,sortino_zero_mar=None,calmar=None,excess_return=None,
           tracking_error=None,rolling_returns=[],benchmark_coverage=None,peer_rank=None,annualization='ACT/365.25; 波动/比率使用有效区间数/年，超过7天间距不年化波动',risk_free_rate=0)
    if len(keys)<2:return m,series
    days=(day(keys[-1])-day(keys[0])).days
    ret=series[keys[-1]]/series[keys[0]]-1
    a=annual(series[keys[-1]]/series[keys[0]],days) if days>=365 else None
    m.update(cumulative_return=ret,annualized_return=a)
    peak=keys[0];trough=keys[0];worst_peak=keys[0];dd=0
    for k in keys:
        if series[k]>=series[peak]:peak=k
        down=1-series[k]/series[peak]
        if down>dd:worst_peak,trough,dd=peak,k,down
    recover=next((k for k in keys if k>trough and series[k]>=series[worst_peak]),None)
    m.update(maximum_drawdown=dd,drawdown_peak=worst_peak,drawdown_trough=trough,
        recovered_on=recover if dd else None,recovery_days=(day(recover)-day(worst_peak)).days if dd and recover else (0 if not dd else None),
        calmar=a/dd if dd and a is not None else None)
    rs=[series[k]/series[j]-1 for j,k in zip(keys,keys[1:])]
    gaps=[(day(k)-day(j)).days for j,k in zip(keys,keys[1:])]
    freq=len(rs)*365.25/days
    active=[rt-(bm[k]/bm[j]-1) for j,k,rt in zip(keys,keys[1:],rs) if j in bm and k in bm]
    m['benchmark_coverage']=len(active)/len(rs)
    if all(k in bm for k in (keys[0],keys[-1])):m['excess_return']=ret-window_metric(bm,keys[0],keys[-1])
    if len(rs)>=2 and max(gaps)<=7:
        vol=stdev(rs);den=sqrt(mean(min(0,r)**2 for r in rs))
        m.update(volatility=vol*sqrt(freq),sharpe_zero_rate=mean(rs)*sqrt(freq)/vol if vol>1e-12 else None,
                 sortino_zero_mar=mean(rs)*sqrt(freq)/den if den>1e-12 else None,
                 tracking_error=stdev(active)*sqrt(freq) if len(active)==len(rs) else None)
    # Windows are exact calendar endpoints; no invented interpolation or forward fill.
    for n in (30,90,365):
        left=(day(keys[-1])-timedelta(days=n)).isoformat()
        m['rolling_returns'].append(dict(days=n,start=left,end=keys[-1],value=window_metric(series,left,keys[-1])))
    return m,series
def events(b,i):
    rows=b.series(i,'portfolio');out=[]
    for a,z in zip(rows,rows[1:]):
        for k in ('manager','style','industries','aum_cny'):
            old=a['data'].get(k);new=z['data'].get(k)
            if old is None or new is None or old==new:continue
            if k=='aum_cny' and (old<=0 or abs(new/old-1)<.3):continue
            out.append(dict(kind=k,before=old,after=new,date=z['date'],available_at=z['available_at'],
                            evidence=[ref(a),ref(z)],id=hashof([k,a['version'],z['version']])))
    return out
def report(b,i):
    p=b.latest(i,'profile');port=b.latest(i,'portfolio');fee=b.latest(i,'fees')
    m,seq=metrics(b,i);w=[];group=p and p['data'].get('peer_group')
    if not m['basis']:w.append('缺少连续可比的总回报指数或显式无分红拆并口径；不根据单位/累计净值猜测总收益。')
    if m['start'] and m['annualized_return'] is None:w.append('可比区间不足一年或数值超界；不外推年化收益与 Calmar。')
    if not fee or len(fee['data'])<4:w.append('费用资料不完整；缺值不是零。')
    if not port:w.append('没有该时点可用的已授权持仓披露；不代表空仓。')
    if any(k[0]==i for k in b.bad):w.append('来源冲突，相关记录未采信。')
    if group and seq:
        peers=[]
        for j in sorted({k[0] for k in b.keys}):
            ph=b.latest(j,'profile')
            if not ph or ph['data'].get('peer_group')!=group or ph['data']['category']!=p['data']['category']:continue
            mm,ss=metrics(b,j)
            if mm['basis']!=m['basis']:continue
            v=window_metric(ss,m['start'],m['end'])
            if v is not None:peers.append((j,v))
        if len(peers)>=3:m['peer_rank']=dict(rank=1+sum(v>m['cumulative_return']+1e-12 for _,v in peers),n=len(peers),universe='本地已授权可比样本',group=group)
    pf=details(port)
    if pf:
        weights=[e['weight'] for e in pf['holdings']]
        pf.update(coverage=fsum(weights),unknown_weight=max(0,1-fsum(weights)),top_ten_disclosed_weight=fsum(sorted(weights,reverse=True)[:10]))
        if pf.get('manager_since'):pf['manager_tenure_days_at_report']=(day(port['date'])-day(pf['manager_since'])).days
    return dict(instrument=i,as_of=b.st,profile=details(p),metrics=m,fees=details(fee),portfolio=pf,
                events=events(b,i),warnings=w,nav_evidence=[ref(x) for x in b.series(i,'nav')],
                benchmark_evidence=[ref(x) for x in b.series(i,'benchmark')],research_only=True)
def overlap(b,portfolio):
    weights=basket(portfolio)
    if not weights:raise Invalid('组合不能留空')
    known={};components={};disc=[];warn=['只计算直接股票和各基金最近一次可见披露；未知、现金或未分配部分不归入任何股票。']
    for i,w in weights.items():
        if i.endswith(':stock'):known[i]=known.get(i,0)+w;components.setdefault(i,[]).append(dict(via='direct',weight=w));continue
        row=b.latest(i,'portfolio')
        holdings=row['data']['holdings'] if row else []
        for r in holdings:
            j=r['instrument'];known[j]=known.get(j,0)+w*r['weight'];components.setdefault(j,[]).append(dict(via=i,weight=w*r['weight'],report_date=row['date']))
        c=fsum(x['weight'] for x in holdings)
        disc.append(dict(instrument=i,weight=w,date=row['date'] if row else None,coverage=c if row else None,
                         known_contribution=w*c,unknown_contribution=w*(1-c),evidence=ref(row)))
    dates={x['date'] for x in disc if x['date']}
    if len(dates)>1:warn.append('多个报告期混合，并非同日或实时穿透。')
    total=fsum(known.values())
    return dict(as_of=b.st,known=[dict(instrument=j,weight=w,components=components[j]) for j,w in sorted(known.items(),key=lambda z:(-z[1],z[0]))],
                known_weight=total,unknown_weight=max(0,1-total),disclosures=disc,warnings=warn)
def compare(b,i,j):
    if i==j:raise Invalid('请选择两个不同的产品')
    left=report(b,i);right=report(b,j);a,sa=metrics(b,i);z,sz=metrics(b,j);ks=sorted(set(sa)&set(sz))
    same=a['basis']==z['basis'] and bool(a['basis']);comparable=len(ks)>1 and same
    pa,pz=left['portfolio'],right['portfolio']
    def sectors(p):return p.get('industries') if p else None
    ya,yz=sectors(pa),sectors(pz)
    exposure=None
    if pa and pz:
        wa={r['instrument']:r['weight'] for r in pa['holdings']};wz={r['instrument']:r['weight'] for r in pz['holdings']}
        exposure=dict(disclosed_stock_overlap=fsum(min(wa[k],wz[k]) for k in wa.keys()&wz.keys()),
                      disclosed_industry_overlap=fsum(min(ya[k],yz[k]) for k in ya.keys()&yz.keys()) if ya is not None and yz is not None else None,
                      dates=[pa['evidence']['date'],pz['evidence']['date']],coverage=[pa['coverage'],pz['coverage']])
    return dict(left=left,right=right,common_dates=ks,metrics=dict(start=ks[0] if comparable else None,end=ks[-1] if comparable else None,
                left_return=window_metric(sa,ks[0],ks[-1]) if comparable else None,right_return=window_metric(sz,ks[0],ks[-1]) if comparable else None),
                exposure=exposure,warnings=['只比较共同区间及相同收益口径；已披露交集为下界。行业相似和低费用不能证明可以替代或产生超额收益。'])
