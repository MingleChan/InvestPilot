"""Monthly contributions, deterministic hypothetical funds-only subscriptions (no broker)."""
from datetime import datetime, time, timedelta
import calendar
from .analysis import *

def localclose(d):return stamp(datetime.combine(d,time(23,59,59),CST))
def point(rows,t):return Book([r for r in rows if r['available_at']<=t],t)

def scenario(b,req):
    shape(req,'instrument start end amount strategy','as_of target_weight')
    i=fund(req['instrument']);start=day(req['start']);end=day(req['end'])
    if end<start or end>clock(b.st).astimezone(CST).date() or (end-start).days>3653:raise Invalid('情景日期须在研究截面以内，区间不超过十年')
    amount=num(req['amount'],0.01,1e9);strategy=req['strategy']
    if strategy not in ('fixed','valuation','target'):raise Invalid('未知定投情景')
    target=frac(req['target_weight']) if strategy=='target' and 'target_weight' in req else None
    if strategy=='target' and (target is None or target<=0):raise Invalid('请指定目标比例 (0,1]')
    rs=[r for r in b.rows if r['instrument']==i]
    days=[];d=start
    while d<=end:
        days.append(d)
        y=d.year+(d.month==12);m=d.month%12+1
        d=d.replace(year=y,month=m,day=min(start.day,calendar.monthrange(y,m)[1]))
    cash=0.;units=0.;invested=0.;fee_total=0.;out=[];bad=False
    # Point-in-time replay of source publication, not a claim the user owned the file then.
    caution=['纯历史研究，不产生委托。按月在起始日同号(短月月底)注资；零初始资金，不假设利息；申购费按外扣法，不重复扣净值已含运营费用。','按来源声明的历史披露时间回放，不等于文件当时已导入。未模拟赎回、税费、限额、停购规则或个人费率优惠；期末为账面市值。']
    def initial(kind,cursor,known_by):
        # Simulated executions lock the first authorized publication, never reprice a
        # past subscription with a correction published in a later month.
        rr=[r for r in rs if r['kind']==kind and r['date']==cursor.isoformat() and r['available_at']<=known_by]
        if not rr:return None
        first=min(r['available_at'] for r in rr)
        return point(rr,first).latest(i,kind)
    for pos,dt in enumerate(days):
        t=min(localclose(dt),b.st);prior=point(rs,t);cash+=amount;invested+=amount
        o=dict(signal_date=dt.isoformat(),contribution=amount,status='unfilled',reason=None,fee=0.,spent=0.,units_added=0.,execution_date=None)
        out.append(o)
        def skip(reason):
            o.update(reason=reason,cash_after=cash,units_after=units)
        if i.endswith(':etf'):
            skip('场内 ETF 需成交价、佣金和交易规则；不能把单位净值当成交价');continue
        price=prior.latest(i,'nav');fee=prior.latest(i,'fees');pct=prior.latest(i,'valuation')
        if not fee or 'subscription' not in fee['data']:skip('决定时点缺失申购费率');continue
        if strategy=='fixed':budget=amount
        elif strategy=='valuation':
            if not pct or (dt-day(pct['date'])).days>90:skip('决定时点缺失90日内可知估值分位');continue
            q=pct['data']['percentile'];budget=amount*(1.5 if q<=.2 else .5 if q>=.8 else 1)
            o.update(percentile=q,signal_evidence=ref(pct))
        else:
            if units and not price:skip('决定时点缺失持仓估值');continue
            val=units*price['data']['unit_nav'] if units else 0
            budget=max(0,(val+cash)*target-val);o['signal_evidence']=ref(price)
        budget=min(cash,budget);o['budget']=budget
        if budget<=1e-10:skip('目标仓位已满足，不需增配');continue
        # Unknown days cannot be skipped to the next row that happens to have a price.
        cursor=dt+timedelta(days=1);fill=None
        stop=min(end,days[pos+1] if pos+1<len(days) else end)
        while cursor<=stop:
            known_by=min(localclose(stop),b.st);tr=initial('trade',cursor,known_by)
            if not tr:o['reason']='下一开放日不可核验：缺少逐日开放记录';break
            if tr['data']['open']:
                fill=initial('nav',cursor,known_by)
                if not fill:o['reason']='首个开放日缺少可信成交净值'
                break
            cursor+=timedelta(days=1)
        if not fill:skip(o['reason'] or '本期结束前没有可执行的下一开放日');continue
        if fill['data'].get('shares_basis')!='unchanged':
            skip('缺少当期无分红拆并确认，不能复算实际份额');continue
        rate=fee['data']['subscription'];net=budget/(1+rate);paid=budget-net
        units_add=net/fill['data']['unit_nav'];cash-=budget;units+=units_add;fee_total+=paid
        o.update(status='hypothetical_fill',fee=paid,spent=budget,units_added=units_add,execution_date=cursor.isoformat(),
                 unit_nav=fill['data']['unit_nav'],execution_evidence=ref(fill),fee_evidence=ref(fee),cash_after=cash,units_after=units)
    hist=point(rs,min(localclose(end),b.st));price=hist.latest(i,'nav')
    first=next((o['execution_date'] for o in out if o['execution_date']),None)
    if first:
        day_cursor=day(first)
        while day_cursor<=end:
            key=(i,'trade',day_cursor.isoformat());tr=hist.ok.get(key)
            nav=hist.ok.get((i,'nav',day_cursor.isoformat()))
            if not tr or (tr['data']['open'] and (not nav or nav['data'].get('shares_basis')!='unchanged')):
                bad=True;break
            day_cursor+=timedelta(days=1)
    value=(cash+units*price['data']['unit_nav'] if price else None) if units else cash
    if bad:
        caution.append('持有期间开放日、净值或分配/拆并确认不完整。后续份额、成交与期末估值不能视为可靠，未计算期末值。')
        value=None
    # Describe the periods *after* simulation, never as an input to earlier decisions.
    stages=[]
    for n,o in enumerate(out):
        d0=day(o['signal_date']);d1=(day(out[n+1]['signal_date'])-timedelta(days=1)) if n+1<len(out) else end
        kk=point(rs,min(localclose(d1),b.st));nm=kk.series(i,'nav')
        pre=[r for r in nm if r['date']<=d0.isoformat()];final=[r for r in nm if r['date']<=d1.isoformat()]
        a,z=(pre[-1] if pre else None),(final[-1] if final else None)
        basis,marks=level_series([r for r in nm if a and z and a['date']<=r['date']<=z['date']])
        change=window_metric(marks,a['date'],z['date']) if a and z and a!=z and basis else None
        stages.append(dict(start=d0.isoformat(),end=d1.isoformat(),cash=o['cash_after'],book_units=o['units_after'] if not bad else None,spent=o['spent'],status=o['status'],underlying_return=change,regime='未知' if change is None else '上涨' if change>.02 else '下跌' if change<-.02 else '区间波动'))
    return dict(instrument=i,strategy=strategy,as_of=b.st,start=req['start'],end=req['end'],initial_cash=0,amount=amount,
                invested=invested,cash=cash,units=units if not bad else None,value=value,fees=fee_total,
                valuation=ref(price),unfilled=sum(o['status']=='unfilled' for o in out),orders=out,
                stages=stages,warnings=caution)
