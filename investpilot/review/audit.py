"""Read-only local disciplines and ending-value comparisons. No transactions."""
from contextlib import closing
from datetime import timedelta
from decimal import Decimal as D
from investpilot.data.domain import Invalid,identity,day,clock,stamp,now,CST,hashof,text
from investpilot.funds.evidence import shape,frac,num,cutoff
from investpilot.funds.analysis import Book as FundBook,overlap
from investpilot.assets.ledger import replay,Book,fmt
from investpilot.assets.valuation import summary
def assets(s,st,d=None):
    d=d or clock(st).astimezone(CST).date().isoformat()
    if day(d)>clock(st).astimezone(CST).date():raise Invalid('估值日期在研究截面之后')
    with closing(s.ledger.conn()) as c:rows=s.ledger.read(c,st)
    rr=[r for r in rows if r['date']<=d];b=replay(rr);sm=safe_summary(s,b,d,st)
    return rr,b,sm
def safe_summary(s,b,d,st):
    sm=summary(s.market_store,b,d,st,None,{})
    if any(any(x in str((p.get('evidence') or {}).get('source','')).lower()+' '+str((p.get('evidence') or {}).get('ref','')).lower() for x in ('akshare','akfamily','baostock.academic')) for p in sm['positions']):
        sm['nav']=None;sm['concentration']={};sm['industry']={};sm['source_warning']='学术限定来源不能用于个人复盘，净资产缺算'
    return sm
def ratio(sm,k):
    return float(D(sm[k])/D(sm['nav'])) if sm.get('nav') is not None and D(sm['nav'])>0 and sm.get(k) is not None else None
def out(id,title,status,detail,evidence=None,value=None):
    return dict(id=id,title=title,status=status,detail=detail,evidence=evidence,value=value)
def numeric(v):
    return float(v) if v is not None else None
def quote(s,i,d,st):
    # Exact-date, locally authorized and unadjusted. No last price fallback.
    k='nav' if i.endswith(':fund') else 'quote'
    r=s.market_store.read(i,k,target=d,as_of=st,provider='local-import')
    h=[e for e in r['history'] if e['date']==d and (k=='nav' or e['data']['adjustment']=='unadjusted') and not any(x in (e['source']+' '+e['source_ref']).lower() for x in ('akshare','akfamily','baostock.academic'))]
    if r['status'] in ('error','pending','suspended') or not h or any(e['data'].get('suspended') for e in h):return None,None
    key='nav' if k=='nav' else 'close';values={D(e['data'][key]) for e in h if key in e['data']}
    return (next(iter(values)),h[0]) if len(values)==1 else (None,None)
def check_request(req):
    shape(req,'instrument amount thresholds','reason news_only plan_conflict as_of')
    i=identity(req['instrument']);t=req['thresholds'];shape(t,'max_weight max_related_weight recent_rise')
    for k in ('news_only','plan_conflict'):
        if req.get(k) is not None and type(req[k]) is not bool:raise Invalid('主观确认必须是布尔值')
    return dict(instrument=i,amount=num(req['amount'],0,1e10),thresholds={k:frac(v) for k,v in t.items()},reason=text(req['reason'],'理由',1500) if req.get('reason') else None,news_only=req.get('news_only'),plan_conflict=req.get('plan_conflict'),as_of=cutoff(req.get('as_of')))
def precheck(s,req):
    q=check_request(req);i=q['instrument'];st=q['as_of'];d=clock(st).astimezone(CST).date();rr,b,sm=assets(s,st)
    ts=q['thresholds'];new=q['amount'];o=[]
    # Exact 7-calendar-day endpoints. No inferred total return across corporate actions.
    a,e0=quote(s,i,(d-timedelta(days=7)).isoformat(),st);z,e1=quote(s,i,d.isoformat(),st)
    chi=float(z/a-1) if a and z else None
    o.append(out('rise','短期是否大涨','unknown' if chi is None else 'flag' if chi>=ts['recent_rise'] else 'clear','7日历日精确价格端点；仅价格变化，未含分红或拆并', [e0,e1] if chi is not None else None,chi))
    exposure=None
    if sm['nav'] and D(sm['nav'])>0:
        by={k:float(v) for k,v in sm['concentration'].items()};f=FundBook(s.funds.rows(st),st)
        if by:
            ov=overlap(f,[dict(instrument=k,weight=v) for k,v in by.items()])
            if i.endswith(':stock'):
                exposure=next((x['weight'] for x in ov['known'] if x['instrument']==i),0.)
                state='flag' if exposure>=ts['max_related_weight'] else 'unknown' if ov['unknown_weight']>1e-8 else 'clear'
            else:
                target=f.latest(i,'portfolio');known_ids={x['instrument'] for x in target['data']['holdings']} if target else set()
                exposure=sum(x['weight'] for x in ov['known'] if x['instrument'] in known_ids) if target else None
                state='flag' if exposure is not None and exposure>=ts['max_related_weight'] else 'unknown'
            o.append(out('related','相关资产敞口',state,'已披露同股敞口，不代表统计相关性；未覆盖不为零',ov,exposure))
    if len(o)==1:o.append(out('related','相关资产敞口','unknown','资产估值或穿透资料缺失'))
    nav=numeric(sm['nav']);cash=numeric(sm['cash']);w=None
    if nav and nav>0 and cash is not None and new<=cash:
        w=(nav*float(sm['concentration'].get(i,0))+new)/nav
    o.append(out('weight','操作后仓位','unknown' if w is None else 'flag' if w>ts['max_weight'] else 'clear','假定从已有现金划拨，未计新增交易费税；非资金可用性或买入建议',dict(nav=sm['nav'],cash=sm['cash'],concentration=sm['concentration']),w))
    ev=[x for x in s.monitor.state()['events'] if x['instrument']==i and x['level'] in ('urgent','important') and clock(x['created_at'])<=clock(st)]
    o.append(out('risk','尚未解决风险','flag' if ev else 'unknown','仅列本机已有重要/紧急记录；无记录不等于无风险',ev))
    o.append(out('plan','与已有研究计划冲突','unknown' if q['plan_conflict'] is None else 'flag' if q['plan_conflict'] else 'clear','本人声明；不会让自动系统推断个人计划',dict(user_confirmed=q['plan_conflict'])))
    o.append(out('news','是否仅凭热门消息','unknown' if q['news_only'] is None else 'flag' if q['news_only'] else 'clear','本人声明；不宣称验证消息真实性',dict(user_confirmed=q['news_only'])))
    return dict(as_of=st,checks=o,warnings=['检查结果仅用于反思；不推荐交易，未知项不能算通过。'],request=q)
def health(s,st):
    rr,b,sm=assets(s,st);nav=numeric(sm['nav']);cash=ratio(sm,'cash');conc={k:float(v) for k,v in sm['concentration'].items()};known=bool(nav and nav>0)
    top=max(conc.values()) if conc else (0. if known else None);u=sm['coverage'];items=[]
    items.append(out('diversification','资产分散程度','observed' if known else 'unknown','已知证券数量和单品种最高占比；未提供目标配置则不评安全',dict(positions=sm['positions'],coverage=u),len(conc) if known else None))
    items.append(out('single','单一产品最高仓位','observed' if top is not None else 'unknown','使用完整净资产分母；多账户合并相同证券',conc,top))
    # Equity-only industry assignments, disclosed fund industries weighted; other residual unknown.
    sector={};industry_unknown=None;ov=None;overlap_value=None
    if known:
        f=FundBook(s.funds.rows(st),st)
        if conc:ov=overlap(f,[dict(instrument=k,weight=v) for k,v in conc.items()])
        for p in sm['positions']:
            i=p['instrument'];weight=float(D(p['value'])/D(sm['nav']))
            if i.endswith(':stock'):
                k=p['industry']
                if k not in ('未知','其他','未分类',''):sector[k]=sector.get(k,0.)+weight
            else:
                z=f.latest(i,'portfolio')
                for k,v in (z['data'].get('industries',{}) if z else {}).items():sector[k]=sector.get(k,0.)+weight*v
        industry_unknown=max(0.,1-(cash or 0)-sum(sector.values()))
        if ov:
            # duplicated indirect/direct exposure: count all but largest source for a known constituent.
            overlap_value=sum(x['weight']-max(c['weight'] for c in x['components']) for x in ov['known'] if len(x['components'])>1)
    items.append(out('industry','行业集中度','observed' if known and sector else 'unknown','只采用直接股票本人分类及基金披露行业权重；现金单列，未披露不归为零',dict(industry=sector,unknown_weight=industry_unknown),max(sector.values()) if sector else None))
    items.append(out('fund_overlap','基金重复持仓','observed' if overlap_value is not None else 'unknown','已披露同股重叠下界；报告期和未知覆盖见证据',ov,overlap_value))
    end=clock(st).astimezone(CST).date();start=end-timedelta(days=6);tx=[r for r in rr if day(r['date'])>=start and r['type'] in ('buy','sell')]
    items.append(out('turnover','最近7日交易频率','observed' if rr else 'unknown','只计已导入买卖流水，不推断缺漏交易或高频标准',dict(start=start.isoformat(),end=end.isoformat(),ids=[r['id'] for r in tx]),len(tx) if rr else None))
    items.append(out('cash','现金流动性','observed' if cash is not None else 'unknown','现金占净资产比例，不假设可支取或满足生活目标',dict(nav=sm['nav'],cash=sm['cash']),cash))
    js=[j for j in s.list_kind('journal') if clock(j['created_at'])<=clock(st)]
    items.append(out('discipline','决策记录','observed' if js else 'unknown','记录数不等于纪律执行正确；尚无独立标签判断是否遵守',dict(journals=[j['id'] for j in js]),len(js) if js else None))
    return dict(as_of=st,items=items,warnings=['仅依据授权账本和披露；没有分类或价格不当作零；没有主观评级。'])
def retrospective(s,start,end,st):
    aa,bb=day(start),day(end)
    if aa>=bb or (bb-aa).days>3660:raise Invalid('复盘区间无效或超过10年')
    rr,b,sm=assets(s,st,end);base,_,initial=assets(s,st,start);delta=[r for r in rr if r['date']>start]
    flows=sum((D(r['amount'])*(-1 if r['type']=='withdraw' else 1) for r in delta if r['type'] in ('deposit','withdraw')),D(0))
    flow_present=any(r['type'] in ('deposit','withdraw','opening','cash_open') for r in delta)
    added_open=any(r['type'] in ('opening','cash_open') for r in delta)
    fees=sum((D(r.get('fee','0'))+D(r.get('tax','0')) for r in delta if r['type'] in ('buy','sell','dividend')),D(0))+sum((D(r['amount']) for r in delta if r['type']=='fee'),D(0))
    def result(x,y):
        return dict(start=fmt(x),end=fmt(y),net_change=fmt(y-x-flows) if x is not None and y is not None and not added_open else None,return_=fmt(y/x-1) if x and y is not None and not flow_present else None)
    x=D(initial['nav']) if initial['nav'] is not None else None;y=D(sm['nav']) if sm['nav'] is not None else None
    actual=result(x,y);cf=None;cf_reason='起点或终点估值缺失'
    comparisons=[]
    if x is not None and y is not None:
        if any(r['type'] in ('dividend','split','opening','cash_open') for r in delta):cf_reason='区间有公司行动或新增期初资产，缺反事实每股分配/复权数据'
        else:
            try:
                # Keep original holdings; preserve external cash flows/transfers and independent marks.
                zz=replay(base+[r for r in delta if r['type'] in ('deposit','withdraw','transfer','mark','benchmark')])
                alt=safe_summary(s,zz,end,st)
                if alt['nav'] is not None:cf=D(alt['nav']);cf_reason='期初持仓不动，保留相同外部资金流；不新增买卖费用；终点精确观测'
                else:cf_reason='无操作情景缺精确期末价格'
            except Invalid:cf_reason='原始持仓不动时无法满足相同现金流，不能可比'
    no_action=dict(result(x,cf),reason=cf_reason)
    levels={d:{D(r['price']) for r in rr if r['type']=='benchmark' and r['date']==d} for d in (start,end)}
    bench=None
    if x is not None and not flows and not any(r['type'] in ('cash_open','opening','deposit','withdraw') for r in delta) and len(levels[start])==len(levels[end])==1:
        rt=next(iter(levels[end]))/next(iter(levels[start]))-1;bench=dict(return_=fmt(rt),end=fmt(x*(1+rt)),basis='沪深300价格指数（不含分红/费用）')
    for label,detail in [('不操作',cf_reason),('持有基准','同区间指数点位且无资金流才计算'),('减少频繁交易','仅已记录费用敏感性，不模拟不存在的成交'),('原计划执行','计划不包含可复算完整成交、费率与执行时点'),('不追涨','缺独立当时决策规则及可执行价格')]:
        comparisons.append(dict(name=label,detail=detail))
    return dict(start=start,end=end,as_of=st,actual=actual,no_action=no_action,benchmark=bench,fee_sensitivity=dict(recorded_fees=fmt(fees),end_without_recorded_fees=fmt(y+fees) if y is not None else None,assumption='仅算术加回已记费税，保持全部历史交易，不预测节省'),comparisons=comparisons,evidence=dict(start=initial,end=sm,ledger_ids=[r['id'] for r in rr],external_net_flow=fmt(flows),index=[dict(date=k,levels=[fmt(v) for v in sorted(vs)]) for k,vs in levels.items()]),warnings=['金额比较不是交易建议；没有完整现金流时不生成收益率。反事实不包含未观察分红、拆股、假设成交或利息。'])
