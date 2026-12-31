"""Evidence-bound local research; no personalized trading conclusions."""
import json, math, re
from datetime import timedelta
from investpilot.data.domain import Invalid,identity,text,stamp,clock,now,day,CST,hashof
from investpilot.funds.evidence import shape,cutoff
from investpilot.funds.analysis import Book,report as fund_report
from investpilot.research.rules import METRICS

ROLE_NAMES={'fundamental':'基本面分析师','financial':'财务审计分析师','valuation':'估值分析师','industry':'行业研究员','technical':'技术分析师','quant':'量化研究员','fund':'基金研究员','risk':'风险管理师','opposition':'反方分析师','coordinator':'决策协调器'}
SECTION_NAMES={'bull':'最有说服力的看好依据','bear':'最有说服力的看空依据','price':'当前价格可能已反映的预期','invalidate':'可以推翻判断的证据','missing':'缺失数据与不可确认项','review':'重新评估条件'}
ENGINE='local-evidence-v1'
def request(r):
    shape(r,'instrument question mode','roles as_of digest external authorized')
    i=identity(r['instrument']);q=text(r['question'],'问题',1500);m=r['mode']
    if m not in ('quick','deep'):raise Invalid('研究模式无效')
    roles=r.get('roles',list(ROLE_NAMES) if m=='deep' else ['coordinator'])
    if not isinstance(roles,list) or not roles or len(roles)>10 or any(not isinstance(x,str) or x not in ROLE_NAMES for x in roles) or len(set(roles))!=len(roles):raise Invalid('角色配置无效')
    if m=='deep':roles=list(dict.fromkeys(roles+['risk','opposition','coordinator']))
    return dict(instrument=i,question=q,mode=m,roles=roles,as_of=cutoff(r.get('as_of')))
def item(kind,txt,refs=()):
    return dict(type=kind,text=txt,evidence_ids=[e['id'] for e in refs])
def fact(e):return item('fact',e['summary'],[e])
def miss(txt):return item('unknown',txt)
def group(out,k,vals):
    out[k]=vals or [miss('没有足够的已授权可比证据')]
def gather(s,i,st):
    out=[];flags=[];blocked=set()
    def add(kind,row,summary,key=None,value=None,unit=None):
        # No provenance from the future and no academic-only market evidence.
        if not row or row['available_at']>st or row.get('recorded_at',row.get('first_seen',row.get('fetched_at',st)))>st:return
        if any(k in str(row.get('source','')).lower()+' '+str(row.get('source_ref','')).lower() for k in ('akshare','akfamily','baostock.academic')):return
        e=dict(kind=kind,summary=summary,date=row['date'],available_at=row['available_at'],source_ref=row['source_ref'],version=row['version'],key=key,value=value,unit=unit,instrument=i)
        e['id']=hashof(e);out.append(e);return e
    if i.endswith(':stock'):
        try:
            p,h,m,a,_=s.stock.read(i,st)
            for k in ('business','moat','industry'):
                if p.get(k):add('profile',p,k+'：'+p[k],k)
            for k,r in m.items():add('metric',r,METRICS[k]['label']+'：'+str(r['value'])+' '+r['unit']+'（'+r['basis']+'）',k,r['value'],r['unit'])
            for e in a[:12]:add('announcement',e,'公告：'+e['title'])
            if p.get('conflicts'):
                flags.append('存在来源冲突；相关指标没有列为事实。')
                blocked.update((z['key'],z['date']) for z in p['conflicts'])
            if p.get('r1_history_truncated'):flags.append('数据来源历史有截断，不能推断全量。')
        except Invalid:flags.append('无该时点的 本地证券档案；只采用独立手工资料。')
    else:
        b=Book(s.funds.rows(st),st);rep=fund_report(b,i)
        for k in ('profile','fees','portfolio'):
            r=b.latest(i,k)
            if not r:continue
            if k=='profile':add(k,r,'产品类型：'+r['data']['category']+'；名称：'+r['data']['name'])
            if k=='fees':
                for n,v in r['data'].items():add('fees',r,n+'：'+str(v*100)+'%',n,v,'ratio')
            if k=='portfolio':
                z=rep['portfolio']
                add(k,r,'披露股票覆盖：'+str(round(z['coverage']*100,4))+'%；未覆盖部分未知','disclosed_weight',z['coverage'],'ratio')
                for n in ('manager','style','aum_cny'):
                    if n in r['data']:add(k,r,n+'：'+str(r['data'][n]),n,r['data'][n] if n=='aum_cny' else None,'CNY' if n=='aum_cny' else None)
        nv=b.latest(i,'nav')
        if nv:add('nav',nv,'基金单位净值：'+str(nv['data']['unit_nav'])+' CNY/份，非 ETF 场内价','unit_nav',nv['data']['unit_nav'],'CNY/份')
        if rep['warnings']:flags.extend(rep['warnings'])
    # Local import only, and do not silently arbitrate source conflicts.
    for k in ('nav' if i.endswith(':fund') else 'quote','announcement'):
        r=s.market_store.read(i,k,as_of=st,provider='local-import');hist=r['history']
        if k=='announcement':
            for e in hist[:12]:add(k,e,'公告：'+e['data']['title'])
            continue
        h=[e for e in hist if k=='nav' or e['data']['adjustment']=='unadjusted']
        if h and any(e['data'].get('suspended') for e in h if e['date']==h[0]['date']):
            blocked.add(('CLOSE',h[0]['date']));flags.append('最新未复权交易日含停牌标记，不能挑更早收盘价冒充现价。');continue
        if not h:continue
        rows=[e for e in h if e['date']==h[0]['date']]
        key='nav' if k=='nav' else 'close'
        if len({e['data'][key] for e in rows})!=1:
            blocked.add(('unit_nav' if k=='nav' else 'CLOSE',rows[0]['date']));flags.append('数据来源同日行情/净值冲突，未采信。');continue
        e=rows[0];v=float(e['data'][key]);add(k,e,('基金单位净值' if k=='nav' else '未复权收盘价')+'：'+str(v), 'unit_nav' if k=='nav' else 'CLOSE',v,'CNY/份' if i.endswith((':fund',':etf')) else 'CNY/股')
    # Different local repositories may conflict even after each separately validates.
    values={}
    for e in out:
        if e['value'] is not None:values.setdefault((e['key'],e['date'],e['unit']),set()).add(e['value'])
    ambiguous={k for k,v in values.items() if len(v)>1}
    if ambiguous:
        flags.append('跨仓库同日数值冲突，已排除相关指标。')
        out=[e for e in out if (e['key'],e['date'],e['unit']) not in ambiguous]
    unique={e['id']:e for e in out if not any(e['key']==k and e['date']<=d for k,d in blocked)}
    out=sorted(unique.values(),key=lambda e:(e['kind'],e['date'],e['id']))[:100]
    return out,flags
def report(req,ev,flags):
    bykey={}
    for e in ev:
        if e['key'] and (e['key'] not in bykey or bykey[e['key']]['date']<=e['date']):bykey[e['key']]=e
    def keys(*kk):return [bykey[k] for k in kk if k in bykey]
    def fs(*kk):return [fact(e) for e in keys(*kk)]
    def sign(k,positive,good,bad):
        e=bykey.get(k)
        if not e or not isinstance(e['value'],(int,float)):return None,None
        ok=positive(e['value']);return (ok,item('inference',good if ok else bad,[e]))
    bull=[];bear=[]
    for args in [('NET_PROFIT',lambda v:v>0,'已披露归母净利润为正；盈利是研究起点，不代表能持续。','已披露归母净利润不为正；需要核实亏损原因。'),('OCF_TO_PROFIT_5Y',lambda v:v>=1,'已披露经营现金流与利润之比不低于1，仍需检查异常项目。','现金流与利润之比较低，需审查现金兑现质量。'),('PROFIT_GROWTH',lambda v:v>0,'已披露利润同比增长为正，不代表未来增长。','已披露利润同比未增长，需要排除基数效应。')]:
        ok,ob=sign(*args)
        if ob:(bull if ok else bear).append(ob)
    valuation=fs('PE_TTM','PE_PERCENTILE_5Y','PB','EPS_TTM','CLOSE')
    roles={}
    group(roles,'fundamental',fs('business','moat','ROE_5Y_AVG','MARKET_SHARE','REVENUE_CAGR_5Y'))
    group(roles,'financial',fs('NET_PROFIT','REVENUE','OCF_TO_PROFIT_5Y','DEBT_RATIO','PROFIT_GROWTH'))
    group(roles,'valuation',valuation+[miss('不能仅凭倍数确定合理价格；需要一致时点和情景估值输入。')])
    group(roles,'industry',fs('industry','MARKET_SHARE')+[miss('未获取完整产业链、同行或行业趋势。')])
    group(roles,'technical',fs('CLOSE','VOLUME','MA20_TO_MA60','DRAWDOWN_60D')+[miss('单点行情不能预测走势。')])
    group(roles,'quant',[miss('可复现策略实验尚未接入，不评价胜率或收益。')])
    group(roles,'fund',[fact(e) for e in ev if e['kind'] in ('portfolio','fees','nav')]+[miss('不根据披露片段推断全量资产或基金经理未来业绩。')])
    group(roles,'risk',fs('DEBT_RATIO','VOLATILITY_1Y','DRAWDOWN_60D','disclosed_weight')+bear+[miss('未读取个人持仓，因此无法评估实际仓位和相关性。')])
    group(roles,'opposition',bear+[item('assumption','如果最新披露与盈利、现金流或费用资料相矛盾，需要撤回当前解释。')])
    group(roles,'coordinator',bull+bear+[miss('不能从角色意见一致推导获利概率；最终决定由用户作出。')])
    sections={
        'bull':bull or [miss('没有可据以提出积极判断的充分证据。')],
        'bear':bear or [miss('没有可据以确认不利判断的充分证据；并不表示无风险。')],
        'price':valuation+[miss('现有数据不足以反推出市场预期或给出买卖价格。')],
        'invalidate':[item('assumption','后续披露如改写当前利润、现金流、估值输入或基金持仓，应重新核对原结论。')],
        'missing':[miss(x) for x in flags]+[miss('未来盈利、全面估值、行业比较、完整风险/收益与个人适配性尚未确认。')],
        'review':[item('assumption','下一次可得年报/基金披露、价格或估值口径出现变化时，重新检查证据。')]}
    quick=[fact(e) for e in ev]
    # Match direct question against metric labels first, otherwise show cited facts.
    if req['mode']=='quick':
        matches=[e for e in ev if e['key'] and (e['key'].lower() in req['question'].lower() or (e['key'] in METRICS and METRICS[e['key']]['label'] in req['question']))]
        if matches:quick=[fact(e) for e in matches]
        if not quick:quick=[miss('本地没有此证券可引用的证据。')]
    return dict(sections=[dict(id=k,title=v,items=sections[k]) for k,v in SECTION_NAMES.items()],
        roles=[dict(id=k,label=ROLE_NAMES[k],items=roles[k]) for k in req['roles']],answer=quick if req['mode']=='quick' else [],
        warnings=['本地确定性规则与证据摘录，不是大模型或多个独立专家的真实判断。','资料不完整；既不构成交易指令，也不预测收益。'],model=ENGINE)
