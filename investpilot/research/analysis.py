"""Deterministic descriptive research: projections are editable hypotheses, never orders."""
from datetime import date
from math import isfinite
from .rules import METRICS,DIMS,finite
from .evidence import Invalid,shape
def scores(m,weights=None):
    w={k:v for k,_,v,*_ in DIMS}
    if weights is not None:
        if not isinstance(weights,dict) or set(weights)!=set(w):raise Invalid('须提供全部八项权重')
        w={k:finite(v,100) for k,v in weights.items()}
        if any(v<0 for v in w.values()) or abs(sum(w.values())-100)>1e-8:raise Invalid('权重必须非负且总和为 100')
    rows=[];qualitysum=qden=cover=0;price=None
    for k,l,_,metric,low,high in DIMS:
        f=m.get(metric)
        val=None if f is None else round(max(0,min(100,(f['value']-low)*100/(high-low))),2)
        rows.append(dict(key=k,label=l,weight=w[k],metric=metric,score=val,reason='缺可核对证据' if f is None else f'按 {low}→{high} 线性映射，限于 0–100；仅作研究对照',evidence=f))
        if val is None:continue
        cover+=w[k]
        if k=='value':price=val
        else:qden+=w[k];qualitysum+=w[k]*val
    return dict(quality=round(qualitysum/qden,2) if qden else None,price=price,confidence=round(cover,2),quality_coverage=round(qden,2),quality_weight=100-w['value'],dimensions=rows)
def technical(history):
    by={}
    for f in history:
        if f['key'] in ('OPEN','HIGH','LOW','CLOSE','VOLUME'):by.setdefault(f['date'],{})[f['key']]=f
    bars=[];warning=[]
    for d,fs in sorted(by.items()):
        if 'CLOSE' not in fs:continue
        b={k:fs[k.upper()]['value'] if k.upper() in fs else None for k in ('open','high','low','close','volume')}
        if b['low'] is not None and any(v<b['low'] for v in [b['open'],b['high'],b['close']] if v is not None) or b['high'] is not None and any(v>b['high'] for v in [b['open'],b['low'],b['close']] if v is not None):
            warning.append(d+' OHLC 不自洽，已排除');continue
        # Daily bars must not splice distinct sources/bases on the same date.
        if any((x['source'],x['basis'])!=(fs['CLOSE']['source'],fs['CLOSE']['basis']) for x in fs.values()):
            warning.append(d+' 数据来源/口径不一致，未合并行情');continue
        bars.append(dict(date=d,**b,source=fs['CLOSE']['source'],source_ref=fs['CLOSE']['source_ref'],available_at=fs['CLOSE']['available_at'],basis=fs['CLOSE']['basis']))
    def ma(n):
        seq=bars[-n:]
        if len(seq)!=n or len({(b['source'],b['basis']) for b in seq})!=1:return None
        # Sparse cross-year points cannot masquerade as consecutive trading-day MA.
        days=[date.fromisoformat(b['date']) for b in seq]
        if any((b-a).days>12 for a,b in zip(days,days[1:])) or (days[-1]-days[0]).days>2*n:return None
        return round(sum(b['close'] for b in seq)/n,6)
    return dict(bars=bars[-260:],ma20=ma(20),ma60=ma(60),warnings=warning[-10:],basis='最近可见 20/60 个同口径报价观察值均线，未验证完整交易日历；非连续日历均线')
PARAM={
 'multiple':('假设估值倍数','倍',[8,10,12]),'peg':('假设 PEG 倍数','倍',[0.8,1,1.2]),
 'r':('股权折现率','%',[12,10,9]),'g':('永续增长','%',[0,2,3]),
 'growth':('预测期年增长','%',[0,3,5]),'years':('显式预测期','年',[5,5,5]),
 }
SPECS={
 'PE':('市盈率法',['EPS_TTM'],['multiple'],'仅适用于正且可持续的滚动归母 EPS；摊薄、周期盈利反转或倍数不再可比时失效。'),
 'PB':('市净率法',['BVPS'],['multiple'],'账面价值须为可归属普通股的正净资产；资产减值、资本结构突变或口径改变时失效。'),
 'PEG':('PEG 法',['EPS_TTM','PROFIT_GROWTH'],['peg'],'正增长按百分点（不是小数）计；负基期、一次性损益、增长不可持续时失效。'),
 'DCF':('每股股权现金流折现',['FCFE_PS'],['growth','years','r','g'],'股权口径 FCFE 须为正且可持续；折现率须高于永续增长，资本结构或股数变化时失效。'),
 'DDM':('股息折现',['DPS','DIVIDEND_YEARS'],['r','g'],'仅用于有持续现金分红记录（≥3年）的证券；分红削减或资本约束改变时失效。'),
 'EV_EBITDA':('EV/EBITDA 法',['EBITDA','NET_DEBT','SHARES'],['multiple'],'需可比且同一时点的滚动 EBITDA、净债务和普通股数量；金融业或股本/资本结构突变时失效。')}
def methods():
    ret=[]
    for k,(label,_,params,rule) in SPECS.items():
        desc=[]
        for p in params:
            name,unit,default=PARAM[p]
            if k=='PB' and p=='multiple':default=[0.8,1,1.3]
            desc.append(dict(key=p,label=name,unit=unit,defaults=default))
        ret.append(dict(id=k,label=label,parameters=desc,invalid_if=rule))
    return ret
def valuate(req,profile,facts):
    k=req.get('method');s=req.get('scenarios')
    if not isinstance(k,str) or k not in SPECS:raise Invalid('未知估值方法')
    title,keys,ps,fail=SPECS[k]
    if not isinstance(s,list) or len(s)!=3:raise Invalid('请分别提供三种情景')
    clean=[]
    for x in s:
        shape(x,' '.join(ps))
        if set(x)!=set(ps):raise Invalid('情景缺少核心参数')
        v={p:finite(x[p],1000) for p in ps}
        if any(not 0<v[p]<=200 for p in ('multiple','peg') if p in v) or 'years' in v and (not v['years'].is_integer() or not 1<=v['years']<=20):raise Invalid('倍数或预测年数超出允许范围')
        if 'growth' in v and not -50<=v['growth']<=100 or 'r' in v and not (0<v['r']<=100 and -20<=v['g']<v['r']):raise Invalid('折现率必须为正且严格大于永续增长率；假设不可超出范围')
        clean.append(v)
    fs=[facts[n] for n in keys if n in facts]
    def no(msg):return dict(method=k,applicable=False,reason=msg,scenarios=[],inputs=fs,invalid_if=fail)
    if len(fs)!=len(keys):return no('缺少同口径证据：'+', '.join(n for n in keys if n not in facts))
    industry=profile['industry'].strip()
    financial=industry in ('金融','金融业','银行业','银行','保险','证券','券商','非银金融','多元金融','金融服务') or any(v in industry for v in ('商业银行','保险业','证券业','非银行金融','金融控股'))
    if k in ('DCF','EV_EBITDA') and (financial or industry in ('未知','其他','未分类','未确认')):return no('行业不适用或未确认：此模型不用于上述金融机构/未知行业')
    nums={f['key']:f['value'] for f in fs}
    if any(v<=0 for x,v in nums.items() if x!='NET_DEBT'):return no('输入非正，方法不适用；不将负数或零转为正价')
    if k=='DDM' and nums['DIVIDEND_YEARS']<3:return no('连续现金分红不满三年，拒算永续股息')
    if k in ('EV_EBITDA','PEG') and len({f['date'] for f in fs})!=1:return no('必要输入所属期间不同，拒绝混用')
    def calc(v):
        if k=='PE':return nums['EPS_TTM']*v['multiple']
        if k=='PB':return nums['BVPS']*v['multiple']
        if k=='PEG':return nums['EPS_TTM']*nums['PROFIT_GROWTH']*v['peg']
        if k=='EV_EBITDA':return (nums['EBITDA']*v['multiple']-nums['NET_DEBT'])/nums['SHARES']
        r=v['r']/100;g=v['g']/100
        if k=='DDM':return nums['DPS']*(1+g)/(r-g)
        n=int(v['years']);f=nums['FCFE_PS'];gr=v['growth']/100
        return sum(f*((1+gr)/(1+r))**j for j in range(1,n+1))+f*((1+gr)/(1+r))**n*(1+g)/(r-g)
    output=[]
    for label,v in zip(('悲观','中性','乐观'),clean):
        res=calc(v);t=v.copy();p='multiple' if 'multiple' in ps else 'peg' if 'peg' in ps else 'r';t[p]+=1
        if not isfinite(res) or res<=0:return no('估计每股权益价值非正或超出数值范围')
        change=calc(t)-res
        output.append(dict(label=label,value=round(res,6),unit='CNY/股',assumptions=v,sensitivity=f'{PARAM[p][0]}增加1{PARAM[p][1]}，每股变化 {change:+.4f} 元',sensitivity_delta=round(change,6),invalid_if=fail))
    if not output[0]['value']<=output[1]['value']<=output[2]['value']:raise Invalid('三情景结果倒序：请核对悲观/中性/乐观输入，不会自动调换')
    return dict(method=k,applicable=True,reason='可计算条件情景，不是目标价或买卖指令。',scenarios=output,inputs=fs,invalid_if=fail)
