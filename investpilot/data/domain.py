"""Normalize an evidence record without inferring financial facts from missing fields."""
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal, InvalidOperation
import hashlib, json, re
from urllib.parse import urlsplit

CST=timezone(timedelta(hours=8))
UTC=timezone.utc
KINDS=('quote','financial','nav','announcement','disclosure','calendar')
LABELS=dict(quote='日线行情',financial='财务披露',nav='基金单位净值',announcement='公告索引',disclosure='基金披露',calendar='交易日历')
STATES=dict(available='可用',stale='历史快照／待更新',pending='未更新',suspended='停牌',closed='非交易日',empty='指定范围无记录',error='更新失败',unknown='未知')
LIMIT=500
class Invalid(ValueError): pass

def now(): return datetime.now(UTC)
def clock(v):
    if not isinstance(v,str): raise Invalid('时间必须含时区')
    try: d=datetime.fromisoformat(v.replace('Z','+00:00'))
    except ValueError: raise Invalid('无效时间')
    if d.tzinfo is None or len(v)<16: raise Invalid('时间必须含时区')
    return d.astimezone(UTC)
def stamp(d): return d.astimezone(UTC).isoformat(timespec='microseconds')
def day(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v): raise Invalid('业务日期格式应为 YYYY-MM-DD')
    try:return date.fromisoformat(v)
    except ValueError: raise Invalid('无效业务日期')
def text(v, key, n=180):
    if not isinstance(v,str) or not v.strip() or len(v)>n or any(ord(c)<32 for c in v): raise Invalid(key+' 非法或缺失')
    return v.strip()
def identity(v):
    v=text(v,'instrument',30)
    if not re.fullmatch(r'(?:(?:SSE|SZSE):[0-9]{6}:(?:stock|etf)|CNFUND:[0-9]{6}:fund)',v):raise Invalid('须使用市场:六位代码:品种，例如 SSE:600000:stock')
    return v
def query(i,k):
    identity(i)
    if k not in KINDS: raise Invalid('不支持的数据种类')
    typ=i.split(':')[2]
    if (k=='nav' and typ!='fund') or (k=='disclosure' and typ=='stock') or (k=='quote' and typ=='fund') or (k=='financial' and typ!='stock') or (k=='calendar' and typ=='fund'):
        raise Invalid('该品种不适用此数据种类')
def source_ref(v):
    s=text(v,'source_ref',700)
    try: p=urlsplit(s)
    except ValueError: raise Invalid('无效来源定位')
    if p.scheme in ('http','https') and p.hostname and not p.username and not p.password: return s
    if re.fullmatch(r'file:[^/\\?#:]{1,140}',s):return s
    raise Invalid('来源应为公开 http(s) 地址或 file:文件名，不接受密钥或本机路径')
def number(v,lo=None, strict=False):
    if isinstance(v,bool) or v is None:raise Invalid('数值缺失')
    s=str(v)
    if not re.fullmatch(r'[+-]?(?:\d{1,25}(?:\.\d{1,18})?|\.\d{1,18})',s): raise Invalid('数值不合法或超出精度')
    try:d=Decimal(s)
    except InvalidOperation:raise Invalid('数值非法')
    if lo is not None and (d<lo or (strict and d==lo)):raise Invalid('数值不在允许范围')
    return format(d.normalize(),'f') if len(d.as_tuple().digits)<=28 else format(d,'f')
def obj(v):
    if not isinstance(v,dict):raise Invalid('应为 JSON 对象')
    return v
def hashof(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def normalized(r, fetched, mode, provider):
    obj(r); i=r.get('instrument'); k=r.get('kind'); query(i,k)
    if set(r)-{'instrument','kind','date','source','source_ref','event_id','published_at','published_date','data','original'}:raise Invalid('输入包含未知或受保护字段，不能指定采集时间、版本或数据模式')
    raw=dict(obj(r.get('data'))); v={}; keys=set(raw)
    bd=day(r.get('date')); ft=clock(fetched)
    if bd>ft.astimezone(CST).date() and k!='calendar':raise Invalid('业务日期晚于采集日')
    pub=stamp(clock(r['published_at'])) if r.get('published_at') else None
    if pub and clock(pub)>ft: raise Invalid('披露时间在未来')
    if pub and clock(pub).astimezone(CST).date()<bd and k!='calendar':raise Invalid('披露时间早于业务日期')
    pdate=day(r['published_date']) if r.get('published_date') else None
    if pdate and ((k!='calendar' and pdate<bd) or pdate>ft.astimezone(CST).date() or (pub and pdate!=clock(pub).astimezone(CST).date())):raise Invalid('披露日期不一致或超出业务可得范围')
    ref=source_ref(r.get('source_ref')); source=text(r.get('source'),'source',100)
    if not isinstance(r.get('event_id',''),str):raise Invalid('event_id 无效')
    event=text(r['event_id'],'event_id',160) if r.get('event_id') else ''
    if k=='quote':
        if keys-{'close','open','high','low','volume','preclose','adjustment','suspended'}:raise Invalid('不支持的行情字段')
        if raw.get('adjustment') not in ['unadjusted','forward','backward']:raise Invalid('需明确复权口径')
        if type(raw.get('suspended')) is not bool:raise Invalid('需明确停牌状态；未知请勿填正常')
        for f in ('close','open','high','low','preclose'):
            if raw.get(f) is not None:v[f]=number(raw[f],0,True)
        if not raw['suspended'] and 'close' not in v:raise Invalid('正常交易必须有收盘价')
        if raw.get('volume') is not None:
            v['volume']=number(raw['volume'],0)
            if Decimal(v['volume'])%1:raise Invalid('成交量单位为股或份，不可为小数')
        if raw['suspended'] and Decimal(v.get('volume','0'))!=0: raise Invalid('停牌日不能有成交量')
        if 'high' in v and any(Decimal(v['high'])<Decimal(v[f]) for f in ('low','open','close') if f in v):raise Invalid('最高价低于当日其他价格')
        if 'low' in v and any(Decimal(v['low'])>Decimal(v[f]) for f in ('open','close') if f in v):raise Invalid('最低价高于当日其他价格')
        v.update(adjustment=raw['adjustment'],suspended=raw['suspended'],units=('CNY/份；成交量：份' if i.endswith(':etf') else 'CNY/股；成交量：股'));event=event or raw['adjustment']
    elif k=='nav':
        if keys-{'nav','accumulated_nav'}:raise Invalid('不支持的净值字段')
        v['nav']=number(raw.get('nav'),0,True)
        if raw.get('accumulated_nav') is not None:v['accumulated_nav']=number(raw['accumulated_nav'],0,True)
        v['unit']='CNY/份'
    elif k=='financial':
        if keys-{'metric','value','unit','basis'}: raise Invalid('不支持的财务字段')
        v={'metric':text(raw.get('metric'),'财务指标',70),'value':number(raw.get('value')),'unit':text(raw.get('unit'),'原始单位',32),'basis':text(raw.get('basis'),'财报口径',90)}
        event=event or v['metric']+'|'+v['basis']
    elif k=='announcement' or k=='disclosure':
        if keys-{'title','document_ref','period_end','coverage'}:raise Invalid('不支持的披露字段')
        if not event: raise Invalid('公告/披露必须有稳定 event_id')
        v={'title':text(raw.get('title'),'标题',350),'document_ref':source_ref(raw.get('document_ref'))}
        if k=='disclosure':
            p=day(raw.get('period_end'))
            if p>bd:raise Invalid('报告期晚于披露日')
            v.update(period_end=p.isoformat(),coverage=text(raw.get('coverage'),'覆盖范围',180))
    else:
        if keys!={'is_open'} or type(raw['is_open']) is not bool:raise Invalid('日历必须是明确的 is_open 布尔值')
        v['is_open']=raw['is_open']
    row={'instrument':i,'kind':k,'date':bd.isoformat(),'event_id':event or 'primary','data':v,'source':source,'source_ref':ref,'published_at':pub,'published_date':pdate.isoformat() if pdate else (clock(pub).astimezone(CST).date().isoformat() if pub else None),'available_at':pub or fetched,'fetched_at':fetched,'mode':mode,'provider':provider,'currency':'CNY','timezone':'Asia/Shanghai','raw':raw}
    original=obj(r.get('original',{}))
    if len(original)>50 or any(not isinstance(x,str) or len(x)>60 or not isinstance(y,(str,bool)) or len(str(y))>1000 for x,y in original.items()):raise Invalid('原始字段过大或无效')
    row['original']=original or raw
    if k in ('announcement','disclosure'):logical=[i,k,source,event]
    else:logical=[i,k,source,bd.isoformat(),row['event_id']]
    row['id']=hashof([mode,provider,logical]);row['version']=hashof([row['id'],row['date'],pub,row['published_date'],v,ref,row['original']]);return row

