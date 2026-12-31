"""Bounded, non-executable screening language. Units live in the metric registry."""
import re
from decimal import Decimal
from investpilot.data.domain import Invalid

METRICS={}
def metric(key,label,unit,lo=None,hi=None):
    METRICS[key]=dict(key=key,label=label,unit=unit,lo=lo,hi=hi)

for spec in [
 ('ROE_5Y_AVG','五年平均ROE','%'),('OCF_TO_PROFIT_5Y','五年经营现金流与净利润之比','倍'),
 ('PE_PERCENTILE_5Y','五年市盈率分位','百分位',0,100),('REVENUE_CAGR_5Y','五年营收复合增长率','%',-100),
 ('DEBT_RATIO','资产负债率','%',0),('GROSS_MARGIN','毛利率','%'),('GOVERNANCE_SCORE','治理评价','分',0,100),
 ('DIVIDEND_YIELD','股息率','%',0),('DIVIDEND_YEARS','连续分红年数','年',0,200),
 ('PROFIT_GROWTH','净利润同比增速','%'),('MARKET_SHARE','市场份额','%',0,100),
 ('VOLATILITY_1Y','一年年化波动率','%',0),('DRAWDOWN_60D','60交易日距高点回撤','%',0,100),
 ('MA20_TO_MA60','20与60日均线之比','倍',0),('EPS_TTM','滚动每股收益','CNY/股'),
 ('BVPS','每股净资产','CNY/股'),('DPS','年度每股现金股息','CNY/股',0),('FCFE_PS','年度每股股权自由现金流','CNY/股'),
 ('EBITDA','滚动息税折旧摊销前利润','CNY'),('NET_DEBT','净债务','CNY'),('SHARES','总股数','股',0),
 ('CLOSE','不复权收盘价','CNY/股',0),('PE_TTM','滚动市盈率','倍'),('PB','市净率','倍'),
 ('NET_PROFIT','年度归母净利润','CNY'),('REVENUE','年度营业收入','CNY',0),('VOLUME','单日成交量','股',0),
 ('OPEN','不复权开盘价','CNY/股',0),('HIGH','不复权最高价','CNY/股',0),('LOW','不复权最低价','CNY/股',0),
 ]:metric(*spec)
TEMPLATES=[
 ('quality','优质白马','ROE_5Y_AVG > 15 AND OCF_TO_PROFIT_5Y > 0.9'),
 ('value','低估价值','PE_PERCENTILE_5Y < 30 AND OCF_TO_PROFIT_5Y >= 0.9'),
 ('dividend','高股息','DIVIDEND_YIELD >= 3 AND DIVIDEND_YEARS >= 3'),
 ('growth','稳健成长','REVENUE_CAGR_5Y > 5 AND PROFIT_GROWTH > 0'),
 ('turnaround','困境反转','PROFIT_GROWTH > 0 AND OCF_TO_PROFIT_5Y >= 1'),
 ('leader','行业龙头','MARKET_SHARE >= 20 AND GROSS_MARGIN > 20'),
 ('defensive','保守防御','VOLATILITY_1Y < 20 AND DEBT_RATIO < 60'),
 ('pullback','趋势回调','MA20_TO_MA60 > 1 AND DRAWDOWN_60D >= 5 AND DRAWDOWN_60D <= 15')]
DIMS=[
 ('profitability','企业盈利能力',15,'ROE_5Y_AVG',0,25),('earnings','盈利质量',15,'OCF_TO_PROFIT_5Y',0,1.5),
 ('growth','成长能力',15,'REVENUE_CAGR_5Y',-5,20),('safety','财务安全性',15,'DEBT_RATIO',90,20),
 ('value','估值合理性',15,'PE_PERCENTILE_5Y',100,0),('moat','竞争优势',10,'MARKET_SHARE',0,40),
 ('governance','管理层与治理',10,'GOVERNANCE_SCORE',0,100),('returns','股东回报',5,'DIVIDEND_YIELD',0,6)]
def finite(v, max_abs=1e24):
    if isinstance(v,bool) or not isinstance(v,(float,int,str)) or not re.fullmatch(r'-?(?:[0-9]{1,25})(?:\.[0-9]{1,16})?(?:[eE][+-]?[0-9]{1,2})?',str(v)):raise Invalid('不是有限数值')
    x=Decimal(str(v))
    if not x.is_finite() or abs(x)>Decimal(str(max_abs)):raise Invalid('数值过大或非有限')
    return float(x)
def norm_formula(s):
    if not isinstance(s,str) or not 1<=len(s.strip())<=500:raise Invalid('筛选表达式为空或过长')
    s=s.strip()
    # Only exact synonyms, never drop unrecognized words, guessed units or clauses.
    aliases={'五年平均净资产收益率':'ROE_5Y_AVG','五年平均ROE':'ROE_5Y_AVG','五年营收复合增速':'REVENUE_CAGR_5Y','五年营收复合增长率':'REVENUE_CAGR_5Y','五年市盈率分位':'PE_PERCENTILE_5Y','五年现金流利润比':'OCF_TO_PROFIT_5Y',**{m['label']:k for k,m in METRICS.items()}}
    for a in sorted(aliases,key=len,reverse=True):s=s.replace(a,aliases[a])
    for a,b in [('不低于','>='),('不高于','<='),('大于等于','>='),('小于等于','<='),('大于','>'),('高于','>'),('低于','<'),('小于','<'),('等于','='),('并且',' AND '),('且',' AND '),('或者',' OR '),('或',' OR '),('（','('),('）',')'),('≥','>='),('≤','<='),('％','%')]:s=s.replace(a,b)
    return s
TOKEN=re.compile(r'\s*([A-Za-z_][A-Za-z0-9_]*|>=|<=|!=|>|<|==|=|\(|\)|-?(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,12})?|%|倍|分|年|百分位)')
def parse_rule(s):
    s=norm_formula(s);tokens=[];p=0
    while p<len(s):
        m=TOKEN.match(s,p)
        if not m:raise Invalid('不能识别条件：'+s[p:p+32])
        tokens.append(m[1].upper());p=m.end()
    if len(tokens)>96:raise Invalid('条件过多')
    n=0
    def take():
        nonlocal n
        if n>=len(tokens):raise Invalid('条件不完整')
        t=tokens[n];n+=1;return t
    def peek():return tokens[n] if n<len(tokens) else ''
    def factor(dep):
        if dep>8:raise Invalid('括号嵌套过深')
        if peek()=='(':
            take();node=either(dep+1)
            if take()!=')':raise Invalid('缺右括号')
            return node
        k=take();op=take();v=take()
        if k not in METRICS or op not in ('>=','<=','==','=','!=','<','>'):raise Invalid('未知指标或不支持的比较符')
        x=finite(v)
        if peek() in ('%','倍','分','年','百分位'):
            u=take()
            if u!=METRICS[k]['unit']:raise Invalid('条件单位与指标不匹配：'+k)
        return (op if op!='==' else '=',k,x)
    def both(d):
        a=factor(d)
        while peek()=='AND':take();a=('AND',a,factor(d))
        return a
    def either(d):
        a=both(d)
        while peek()=='OR':take();a=('OR',a,both(d))
        return a
    ast=either(0)
    if n!=len(tokens):raise Invalid('未识别的剩余条件')
    def fmt(t,prec=0):
        op,l,r=t
        if op not in ('AND','OR'):return f'{l} {op} {format(Decimal(str(r)).normalize(),"f")}'
        z=2 if op=='AND' else 1
        st=fmt(l,z)+' '+op+' '+fmt(r,z)
        return '('+st+')' if z<prec else st
    return ast,fmt(ast)
def evaluate(t,values,reasons):
    op,l,r=t
    if op in ('AND','OR'):
        a=evaluate(l,values,reasons);b=evaluate(r,values,reasons)
        if op=='AND':return False if a is False or b is False else None if None in (a,b) else True
        return True if a is True or b is True else None if None in (a,b) else False
    v=values.get(l);x=None if v is None else v['value']
    match=None if x is None else {'>':x>r,'<':x<r,'=':x==r,'!=':x!=r,'>=':x>=r,'<=':x<=r}[op]
    reasons.append(dict(metric=l,op=op,threshold=r,value=x,unit=METRICS[l]['unit'],match=match))
    return match
