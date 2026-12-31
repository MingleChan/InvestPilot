"""Deterministic, bounded daily research replay, not trading. No network or broker."""
from datetime import datetime,date,time,timedelta
from decimal import Decimal,ROUND_DOWN
from statistics import mean,stdev
from math import floor,sqrt,fsum
from investpilot.data.domain import Invalid,identity,source_ref,day,clock,stamp,CST,hashof,now
from investpilot.funds.evidence import shape,num,frac,cutoff
ENGINE='daily-replay-v1'
P=dict(lookback=5,threshold=.04,weight=.5)
STRATEGIES=[
 ('grid','ETF 日线网格','P0',True,'以前置窗口均价为锚，偏离下移加仓、上移减仓；不模拟盘中多次成交。'),
 ('mean_reversion','均值回归','P0',True,'下穿均价阈值进入，上穿均价退出。震荡假设失效时可能持续下跌。'),
 ('trend_pullback','趋势回调','P0',True,'短均线高于长均线且出现小幅回调进入，趋势失效退出。'),
 ('momentum','ETF 动量轮动','P0',True,'仅指定样本池内比较已知窗口收益，选正动量最高者；并非全市场排名。'),
 ('dual_ma','双均线趋势','P1',True,'短均线上穿长均线后持有，反向则退出。'),
 ('bollinger','布林带策略','P1',True,'低于均线减带宽后进入，高于均线退出。单边下跌可能失效。'),
 ('value_rebalance','低估值再平衡','P1',False,'需要点时估值及完整历史股池。'),
 ('industry_rotation','行业轮动','P2',False,'需要时点行业数据。'),
 ('multifactor','多因子选股','P2',False,'需要历史成分、退市样本和独立财务数据。')]
def close_time(d):return stamp(datetime.combine(day(d),time(23,59,59),CST))
def request(req):
    shape(req,'strategy instruments start end split capital params costs seed dataset','benchmark as_of mode digest authorized reference_id')
    name=req['strategy'];valid={x[0] for x in STRATEGIES if x[3]}
    if name not in valid:raise Invalid('该策略未实现可用验证')
    ids=req['instruments']
    if not isinstance(ids,list) or not 1<=len(ids)<=8 or len(set(ids))!=len(ids):raise Invalid('请输入1–8个独立标的')
    ids=[identity(i) for i in ids]
    if any(i.endswith(':fund') for i in ids):raise Invalid('仅股票和场内 ETF 日线；场外基金使用基金净值研究')
    if name in ('momentum','grid') and any(not i.endswith(':etf') for i in ids):raise Invalid('该策略只支持场内ETF')
    if name=='momentum' and len(ids)<2:raise Invalid('动量轮动至少两个明确ETF')
    if name!='momentum' and len(ids)!=1:raise Invalid('非轮动策略只支持一标的独立实验')
    bench=identity(req['benchmark']) if req.get('benchmark') else None
    if bench and bench.endswith(':fund'):raise Invalid('基准不得用场外基金价格替代日线')
    a,b,s=(day(req[k]) for k in ('start','end','split'));st=cutoff(req.get('as_of'))
    mode=req.get('mode','historical')
    if mode not in ('historical','forward'):raise Invalid('未知实验模式')
    if not a<s<=b or (b-a).days>1830 or b>clock(st).astimezone(CST).date():raise Invalid('日期窗口/样本外切分无效或超过五年')
    p=req['params'];shape(p,'lookback threshold weight')
    n=p['lookback']
    if type(n) is not int or not (3 if name in ('trend_pullback','dual_ma') else 2)<=n<=120:raise Invalid('lookback 为2–120交易日')
    p=dict(lookback=n,threshold=num(p['threshold'],.00001,.5),weight=num(p['weight'],.00001,1))
    c=req['costs'];shape(c,'commission min_commission sell_tax slippage participation')
    c={k:num(c[k],0,1e4 if k=='min_commission' else 1) for k in c}
    if c['slippage']>=.2 or c['participation']<=0 or c['commission']>=.1 or c['sell_tax']>=.1:raise Invalid('成本/容量不在允许范围')
    seed=req['seed']
    if type(seed) is not int or not 0<=seed<2**32:raise Invalid('seed 必须是0–2^32-1整数')
    data=req['dataset'];shape(data,'mode universe rows')
    if data['mode'] not in ('synthetic','authorized') or data['universe'] not in ('named','historical_complete'):raise Invalid('明确数据用途和样本池声明')
    rows=data['rows'];expected=set(ids)|({bench} if bench else set());count=(b-a).days+1
    if not isinstance(rows,list) or len(rows)>20000 or len(rows)!=count*len(expected):raise Invalid('必须为每个标的每个日历日提供完整、明确的开放/关闭证据')
    idx={};out=[];settlement_rules={}
    for r in rows:
        shape(r,'instrument date session available_at source_ref','open close volume suspended buy_allowed sell_allowed corporate_actions lot_size settlement')
        i=identity(r['instrument']);d=day(r['date']);k=(d.isoformat(),i)
        if i not in expected or not a<=d<=b or k in idx:raise Invalid('重复或范围以外标的/日期')
        t=clock(r['available_at'])
        if t>clock(st) or t.astimezone(CST).date()<d:raise Invalid('采集时点在未来或早于业务日期')
        if type(r['session']) is not bool:raise Invalid('必须明确交易日历')
        z=dict(instrument=i,date=d.isoformat(),session=r['session'],available_at=stamp(t),source_ref=source_ref(r['source_ref']))
        if any(k in z['source_ref'].lower() for k in ('akshare','akfamily','baostock.academic')):raise Invalid('不采用学术限定源作为个人研究')
        if r['session']:
            shape(r,'instrument date session available_at source_ref open close volume suspended buy_allowed sell_allowed corporate_actions lot_size settlement')
            for key in ('suspended','buy_allowed','sell_allowed'):
                if type(r[key]) is not bool:raise Invalid('开放日停牌和开盘可成交方向必须明确')
            if r['corporate_actions']!='none':raise Invalid('缺无分红拆并/除权等确认；暂不模拟企业行动')
            if type(r['lot_size']) is not int or not 1<=r['lot_size']<=1000 or r['settlement'] not in ('T+0','T+1') or i.endswith(':stock') and (r['settlement']!='T+1' or r['lot_size']!=100):raise Invalid('交易单位或结算制度不合法')
            if r['suspended']:
                if r['open'] is not None or r['close'] is not None or r['volume']!=0 or r['buy_allowed'] or r['sell_allowed']:raise Invalid('停牌无成交价格/成交量，不可成交')
            else:
                for key in ('open','close'):num(r[key],.00001,1e9)
                if type(r['volume']) is not int or not 0<=r['volume']<=10**12:raise Invalid('成交量须为整数股/份')
            rule=(r['lot_size'],r['settlement'])
            if settlement_rules.setdefault(i,rule)!=rule:raise Invalid('同标的交易单位或结算规则变化；暂不模拟制度变更')
            if t.astimezone(CST).date()==d and t.astimezone(CST).time()<time(15,0) and not r['suspended']:raise Invalid('收盘资料不可早于当日收盘时刻')
            z.update({key:r[key] for key in ('open','close','volume','suspended','buy_allowed','sell_allowed','corporate_actions','lot_size','settlement')})
        elif set(r)-set(z):raise Invalid('休市日不接受成交或价格字段')
        idx[k]=z;out.append(z)
    # Calendar conflict is never silently resolved across a common exchange day.
    for j in range(count):
        ds=(a+timedelta(days=j)).isoformat()
        if len({idx[(ds,i)]['session'] for i in expected})!=1:raise Invalid('同日交易日历冲突')
    return dict(strategy=name,instruments=ids,start=a.isoformat(),end=b.isoformat(),split=s.isoformat(),capital=num(req['capital'],1,1e10),params=p,costs=c,seed=seed,as_of=st,
                dataset=dict(mode=data['mode'],universe=data['universe'],rows=sorted(out,key=lambda r:(r['date'],r['instrument']))),benchmark=bench,mode=mode,reference_id=req.get('reference_id'))

def desired(strategy,h,p,current):
    n=p['lookback'];th=p['threshold'];w=p['weight'];result={}
    if strategy=='hold':return {i:p['weight'] for i in h} if all(h.values()) else None
    if strategy=='momentum':
        scores=[(x[-1]/x[-n-1]-1,i) for i,x in h.items() if len(x)>n]
        if len(scores)!=len(h):return None
        best=max(scores);return {i:(w if i==best[1] and best[0]>0 else 0.) for i in h}
    i,x=next(iter(h.items()))
    if len(x)<=n:return None
    m=mean(x[-n-1:-1]);v=x[-1];prior=current.get(i,0.)
    if strategy=='grid':target=max(0,min(w,w/2+floor((m/v-1)/th)*w/4))
    elif strategy=='mean_reversion':target=w if v<m*(1-th) else 0. if v>=m else prior
    elif strategy=='bollinger':
        sd=stdev(x[-n-1:-1]);target=w if v<m-2*sd else 0. if v>=m else prior
    else:
        short=mean(x[-max(2,n//2):]);long=mean(x[-n:])
        if strategy=='dual_ma':target=w if short>long else 0.
        else:target=w if short>long and v<short and v>=long*(1-th) else 0. if short<=long else prior
    return {i:target}

def stats(equity,capital,trades,closed):
    result=dict(cumulative_return=None,annualized_return=None,maximum_drawdown=None,recovery_days=None,volatility=None,sharpe=None,sortino=None,calmar=None,win_rate=None,profit_loss_ratio=None,turnover=None,trade_count=len(trades),fees=fsum(t['fees'] for t in trades),slippage_cost=fsum(t['slippage_cost'] for t in trades),yearly_returns=[],rolling_returns=[])
    if not equity or any(x['value'] is None for x in equity):
        result['valuation_status']='unknown';return result
    vals=[capital]+[x['value'] for x in equity];end=vals[-1];result['cumulative_return']=end/capital-1.
    peak=capital;peakd=equity[0]['date'];worst=0.;trough=None;wp=peakd;worst_peak=capital
    for e in equity:
        v=e['value']
        if v>=peak:peak=v;peakd=e['date']
        dd=1-v/peak if peak else 0.;e['drawdown']=dd
        if dd>worst:worst=dd;trough=e['date'];wp=peakd;worst_peak=peak
    rec=next((e['date'] for e in equity if trough and e['date']>trough and e['value']>=worst_peak),None)
    result.update(maximum_drawdown=worst,recovery_days=(day(rec)-day(wp)).days if rec else (0 if worst==0 else None))
    span=(day(equity[-1]['date'])-day(equity[0]['date'])).days
    if span>=365 and end>0:
        ann=(end/capital)**(365.25/span)-1;result.update(annualized_return=ann,calmar=ann/worst if worst else None)
    rr=[b/a-1 for a,b in zip(vals,vals[1:]) if a>0]
    if len(rr)>=20 and len(rr)==len(vals)-1:
        sd=stdev(rr);down=sqrt(mean(min(r,0)**2 for r in rr));result.update(volatility=sd*sqrt(252),sharpe=mean(rr)*sqrt(252)/sd if sd else None,sortino=mean(rr)*sqrt(252)/down if down else None)
    if any(e.get('stale_held') for e in equity):
        for key in ('maximum_drawdown','recovery_days','volatility','sharpe','sortino','calmar'):
            result[key]=None
        for e in equity:e['drawdown']=None
        if equity[-1].get('stale_held'):
            result['cumulative_return']=None;result['annualized_return']=None
            result['valuation_status']='stale_ending_mark'
        else:result['valuation_status']='historical_mark_gaps'
        return result
    result['valuation_status']='complete'
    result['turnover']=fsum(t['shares']*t['price'] for t in trades)/capital
    if closed:
        wins=[v for v in closed if v>0];losses=[v for v in closed if v<0];result.update(win_rate=len(wins)/len(closed),profit_loss_ratio=mean(wins)/abs(mean(losses)) if wins and losses else None)
    by={e['date']:e['value'] for e in equity}
    for n in (30,90,365):
        d=(day(equity[-1]['date'])-timedelta(days=n)).isoformat();result['rolling_returns'].append(dict(days=n,return_=end/by[d]-1 if d in by and by[d]>0 else None,start=d,end=equity[-1]['date']))
    for y in sorted({e['date'][:4] for e in equity}):
        rows=[e for e in equity if e['date'].startswith(y)];prev=next((e['value'] for e in reversed(equity) if e['date']<rows[0]['date']),capital)
        result['yearly_returns'].append(dict(year=y,value=rows[-1]['value']/prev-1 if prev else None,partial=rows[0]['date'][5:]>'01-05' or rows[-1]['date'][5:]<'12-26'))
    return result

def simulate(q,start=None,end=None,parameter=None,costs=None,strategy=None):
    """No lookahead: signal after end-of-day evidence; next open session, cap by PREVIOUS observed volume."""
    p=parameter or q['params'];c=costs or q['costs'];s=strategy or q['strategy'];a=start or q['start'];z=end or q['end'];ids=q['instruments']
    by={(r['date'],r['instrument']):r for r in q['dataset']['rows']};dates=sorted({d for d,i in by if a<=d<=z and by[(d,i)]['session']})
    initial=q['capital'];cash=initial;positions={i:0 for i in ids};basis={i:0. for i in ids}
    hist={i:[] for i in ids};last={};prev_vol={};pending=None;weights={};trades=[];skips=[];equity=[];closed=[]
    for d in dates:
        if pending:
            sig,targets,sigval,caps=pending
            # Sell first then buy. Desired units use the *signal* known mark and original capital;
            # next open uses only explicitly known eligible flags, not that day's close/volume to size.
            target={i:int((sigval*targets.get(i,0)/last[i])//by[(d,i)]['lot_size'])*by[(d,i)]['lot_size'] if i in last else 0 for i in ids}
            for direction in ('sell','buy'):
                for i in ids:
                    r=by[(d,i)];diff=target[i]-positions[i];side='buy' if diff>0 else 'sell'
                    if not diff or side!=direction:continue
                    reason=None
                    if r['suspended']:reason='停牌'
                    elif not r[side+'_allowed']:reason='开盘涨跌停/不可成交'
                    elif r['available_at']>close_time(d):reason='成交日资料迟到，开盘资格无法核验'
                    elif i not in caps:reason='缺少上一个已知交易日成交量'
                    if reason:skips.append(dict(date=d,instrument=i,reason=reason,signal_date=sig));continue
                    lot=r['lot_size'];limit=floor(caps[i]*c['participation']/lot)*lot
                    n=min(abs(diff),limit)
                    op=float(r['open']);px=op*(1+c['slippage'] if side=='buy' else 1-c['slippage'])
                    if side=='buy':n=min(n,max(0,floor((cash-c['min_commission'])/(px*(1+c['commission']))/lot)*lot))
                    if not r['volume'] or n>r['volume']:
                        skips.append(dict(date=d,instrument=i,reason='当日成交量不足以支持假设成交（事后校验，不用于信号）',signal_date=sig));continue
                    if n<=0:skips.append(dict(date=d,instrument=i,reason='现金或历史容量不足',signal_date=sig));continue
                    gross=n*px;commission=max(c['min_commission'],gross*c['commission']);tax=gross*c['sell_tax'] if side=='sell' else 0.;fee=commission+tax
                    if side=='buy':
                        if gross+fee>cash+1e-7:skips.append(dict(date=d,instrument=i,reason='现金不足',signal_date=sig));continue
                        cash-=gross+fee;positions[i]+=n;basis[i]+=gross+fee
                    else:
                        avg=basis[i]/positions[i];closed.append(gross-fee-n*avg);basis[i]-=n*avg;positions[i]-=n;cash+=gross-fee
                    trades.append(dict(signal_date=sig,date=d,instrument=i,side=side,shares=n,price=px,open=op,fees=fee,commission=commission,tax=tax,slippage_cost=n*abs(px-op),capacity_limit=limit,settlement=r['settlement'],source_ref=r['source_ref']))
            pending=None
        available=True;stale_held=[]
        for i in ids:
            r=by[(d,i)]
            if r['available_at']>close_time(d) or r['suspended']:
                available=False;hist[i].clear();prev_vol.pop(i,None)
                if positions[i]:stale_held.append(i)
                if r['available_at']>close_time(d):last.pop(i,None)
                continue
            hist[i].append(float(r['close']));last[i]=float(r['close']);prev_vol[i]=r['volume']
        val=cash+fsum(positions[i]*last[i] for i in ids if i in last) if all(not n or i in last for i,n in positions.items()) else None
        equity.append(dict(date=d,cash=cash,value=val,drawdown=None,positions=dict(positions),stale_marks=not available,stale_held=stale_held))
        if available and val is not None:
            t=desired(s,hist,p,weights)
            if t is not None:
                if s!='hold' or not trades:pending=(d,t,val,dict(prev_vol))
                weights=t
        else:skips.append(dict(date=d,instrument=';'.join(ids),reason='信号时点资料不完整或停牌'))
    return dict(metrics=stats(equity,initial,trades,closed),trades=trades,skips=skips,equity=equity,start=a,end=z,parameters=p,costs=c)
