"""Read-only vendor adapters. No background fetching. Network is opt-in; no credentials."""
from datetime import timedelta
from contextlib import redirect_stdout, redirect_stderr
import io, json, re, subprocess, sys, os, ssl
from pathlib import Path
from importlib.metadata import version as package_version, PackageNotFoundError
from investpilot.paths import PROJECT_ROOT
from .domain import *
from .registry import REFERENCES

BAODOC='https://baostock.com/mainContent?file=pythonAPI.md'
AKDOC='https://akshare.akfamily.xyz/data/'
CAPS={'sse-calendar':{'stock':['calendar'],'etf':['calendar']},
      'akshare':{'stock':['quote','financial','announcement','calendar'],'etf':['quote','calendar'],'fund':['nav']},
      'baostock':{'stock':['quote','financial','calendar'],'etf':['calendar']}}
def ak_eligible(i,k):
    venue,code,typ=i.split(':')
    if k=='calendar':return venue=='SSE' and typ in ('stock','etf')
    # A-stock quote and financial paths can independently check the exchange
    # identity before accepting a new stock. Other bare-code paths retain the
    # original verified registry until their identities can be checked.
    if typ=='stock' and k in ('quote','financial'):return venue in ('SSE','SZSE')
    return i in REFERENCES
def capabilities(i,k):
    venue,_,typ=i.split(':')
    return [p for p,c in CAPS.items() if k in c.get(typ,[]) and (p!='akshare' or ak_eligible(i,k)) and (p!='sse-calendar' or venue=='SSE') and (p!='baostock' or venue in ('SSE','SZSE'))]
def result(status,detail,records=None):return dict(status=status,detail=detail,records=records or [])
def record(i,k,d,s,ref,data,meta=None,**kw):
    return dict(instrument=i,kind=k,date=d,source=s,source_ref=ref,data=data,original=meta or {},**kw)
# SDK error codes are from baostock 0.9.4 common/contants.py. Keep the
# provider code visible while never exposing arbitrary upstream error text.
BAO_ERROR_CODES={
    '10001001':'用户未登录','10001002':'用户名或密码错误','10001003':'获取用户信息失败',
    '10001004':'客户端版本过期','10001005':'登录数达到上限','10001006':'权限不足',
    '10001007':'需要登录激活','10001010':'登出失败','10001011':'黑名单用户，请联系数据源官方',
    '10001012':'API Key 格式不正确','10002001':'网络错误','10002002':'网络连接失败',
    '10002003':'网络连接超时','10002004':'网络接收时连接断开','10002005':'网络发送失败',
    '10002006':'网络发送超时','10002007':'网络接收错误','10002008':'网络接收超时',
    '10004001':'解析数据错误','10004002':'gzip 解压失败','10004003':'客户端未知错误',
    '10004004':'数组越界','10004005':'输入参数为空','10004006':'参数错误',
    '10004007':'起始日期格式不正确','10004008':'截止日期格式不正确',
    '10004009':'起始日期大于终止日期','10004010':'日期格式不正确',
    '10004011':'证券代码无效','10004012':'指标无效','10004013':'超出日期支持范围',
    '10004014':'不支持的混合品种','10004015':'不支持的证券品种',
}
class BaoFailure(ValueError):
    def __init__(self,stage,detail):
        self.detail=f'BaoStock {stage}失败：{detail}；未替换最近有效值'
        super().__init__(self.detail)
def check_bao(response,stage):
    code=str(getattr(response,'error_code',''))
    if code=='0':return response
    if not re.fullmatch(r'[0-9]{1,12}',code):
        raise BaoFailure(stage,'SDK 未返回有效错误码，无法证实结果')
    desc=BAO_ERROR_CODES.get(code,'上游返回未识别错误码，请查阅 BaoStock 说明')
    raise BaoFailure(stage,f'{code} {desc}')
def bao_call(stage,fn,*args,**kwargs):
    try: response=fn(*args,**kwargs)
    except Exception as exc:raise BaoFailure(stage,f'SDK 异常（{type(exc).__name__}）') from exc
    return check_bao(response,stage)
def rows(rs,limit=100,stage='结果'):
    check_bao(rs,stage+'查询')
    out=[]
    try:
        while rs.next():
            check_bao(rs,stage+'读取')
            if len(out)>=limit:raise BaoFailure(stage+'校验','结果超出单标的查询范围')
            try:out.append(dict(zip(rs.fields,rs.get_row_data(),strict=True)))
            except (ValueError,TypeError,AttributeError):raise BaoFailure(stage+'校验','结果字段数或类型不匹配')
        check_bao(rs,stage+'读取')
    except BaoFailure:raise
    except Exception as exc:raise BaoFailure(stage+'读取',f'SDK 异常（{type(exc).__name__}）') from exc
    return out
def bao(bs,i,k,d):
    venue,code,typ=i.split(':'); sym={'SSE':'sh.','SZSE':'sz.'}[venue]+code
    bao_call('登录',bs.login)
    try:
        if k!='calendar' and i not in REFERENCES:
            basic=rows(bao_call('证券身份查询',bs.query_stock_basic,code=sym),stage='证券身份')
            if len(basic)!=1 or basic[0].get('code')!=sym or basic[0].get('type')!='1':return result('unknown','来源未能证实该代码在指定市场属于股票')
        if k in ('quote','calendar'):
            cal=rows(bao_call('交易日历查询',bs.query_trade_dates,start_date=d,end_date=d),stage='交易日历')
            if len(cal)!=1 or cal[0].get('calendar_date')!=d or cal[0].get('is_trading_day') not in ('0','1'):
                return result('unknown','日历覆盖未知，不能据周末推定休市')
            opened=cal[0]['is_trading_day']=='1'
            dayrow=record(i,'calendar',d,'BaoStock',BAODOC,dict(is_open=opened),cal[0])
            if k=='calendar':return result('available','已核对源日历',[dayrow])
            if not opened:return result('closed','交易日历确认休市',[dayrow])
            fields='date,code,open,high,low,close,preclose,volume,adjustflag,tradestatus'
            rs=rows(bao_call('日线行情查询',bs.query_history_k_data_plus,sym,fields,start_date=d,end_date=d,frequency='d',adjustflag='3'),stage='日线行情')
            if not rs:
                if day(d)<now().astimezone(CST).date():return result('unknown','历史开市日行情缺失，覆盖或上报存在缺口；不可用旧值认定当日正常',[dayrow])
                return result('pending','开市日当日日线尚无记录；可能未发布或未覆盖，不代表停牌或无异常',[dayrow])
            if len(rs)!=1:raise BaoFailure('行情校验','行情并非单行')
            r=rs[0]
            if r['code']!=sym or r['date']!=d or r['adjustflag']!='3' or r['tradestatus'] not in ('0','1'):raise BaoFailure('行情校验','行情身份、日期、复权或状态未核实')
            susp=r['tradestatus']=='0'
            v={f:r[f] for f in ['open','high','low','close','preclose','volume'] if r.get(f) not in (None,'')}
            if susp:
                for f in ('open','high','low','close'):
                    if f in v and Decimal(v[f])==0:del v[f]
            v.update(suspended=susp,adjustment='unadjusted')
            return result('suspended' if susp else 'available','来源明确标记停牌，保留价不代表成交' if susp else '不复权日线，非实时行情',[dayrow,record(i,k,d,'BaoStock',BAODOC,v,r)])
        dt=day(d); q=(dt.month-1)//3+1
        if (dt.month,dt.day) not in ((3,31),(6,30),(9,30),(12,31)):raise Invalid('财务查询日应为季度末')
        rs=rows(bao_call('财务查询',bs.query_profit_data,code=sym,year=dt.year,quarter=q),stage='财务')
        if not rs:return result('pending','指定报告期暂无披露或源端未覆盖')
        out=[]
        for r in rs:
            if r.get('code')!=sym or r.get('statDate')!=d:raise BaoFailure('财务校验','报告期或代码不匹配')
            pd=day(r['pubDate'])
            if pd<dt or pd>now().astimezone(CST).date():raise BaoFailure('财务校验','披露日期异常')
            if r.get('netProfit') not in (None,''):
                out.append(record(i,k,d,'BaoStock',BAODOC,dict(metric='净利润',value=r['netProfit'],unit='CNY',basis='BaoStock 季频利润数据（保留源口径）'),{x:r[x] for x in ('code','statDate','pubDate','netProfit')},published_date=r['pubDate']))
        return result('available','披露精度为日；精确可得时间以首次采集为准',out) if out else result('pending','报告已收录，但净利润字段缺失')
    finally:
        # A failed logout cannot override the actual query/validation outcome.
        # The isolated adapter process then exits; no credentials are retained.
        try:bs.logout()
        except Exception:pass
# The pinned SDK's offline schema describes A-stock volume in lots, and
# PARENTNETPROFIT/TOTALOPERATEREVE in yuan. No automatic source switching.
AK_STOCK_DOC='https://akshare.akfamily.xyz/data/stock/stock.html'
AK_SSE_REGISTRY='https://www.sse.com.cn/assortment/stock/list/share/'
AK_SZSE_REGISTRY='https://www.szse.cn/market/product/stock/list/index.html'
class AKFailure(ValueError):
    def __init__(self,stage,detail):
        self.detail=f'AKShare {stage}失败：{detail}；未替换最近有效值'
        super().__init__(self.detail)
def ak_tls_setup():
    """Run only in the isolated provider process, before importing the SDK.
    Honor a user's explicit CA configuration; never relax certificate or hostname checks.
    """
    if sys.platform!='win32':return
    if any(os.environ.get(k) for k in ('REQUESTS_CA_BUNDLE','CURL_CA_BUNDLE','SSL_CERT_FILE','SSL_CERT_DIR')):return
    try:import truststore
    except ModuleNotFoundError as e:
        if e.name=='truststore':return  # Requests' normal verified CA bundle remains active.
        raise
    truststore.inject_into_ssl()

def ak_network_detail(exc):
    # requests wraps OpenSSL exceptions in urllib3 exceptions and sometimes in args.
    # Classify known reasons only, never echo raw URLs, proxy credentials or path names.
    pending=[exc]; seen=set(); chain=[]
    while pending and len(seen)<32:
        e=pending.pop()
        if id(e) in seen:continue
        seen.add(id(e));chain.append(e)
        pending.extend(x for x in (e.__cause__,e.__context__,getattr(e,'reason',None),*e.args) if isinstance(x,BaseException))
    kinds={type(e).__name__ for e in chain}
    tokens=' '.join(str(e).upper()[:4096] for e in chain)
    if kinds & {'Push2RateLimitError','RateLimitError'}:
        return '上游报告限流；请等待，勿连续重试'
    if any(isinstance(e,ssl.SSLCertVerificationError) for e in chain) or 'CERTIFICATE_VERIFY_FAILED' in tokens:
        if 'EXPIRED' in tokens:return 'TLS 证书过期；核对系统时间或联系网络管理员'
        if 'HOSTNAME MISMATCH' in tokens or 'IP ADDRESS MISMATCH' in tokens:return 'TLS 主机名与证书不匹配；拒绝连接'
        return 'TLS 证书验证失败；请核对系统时间、受信任 CA 或管理员批准的代理证书'
    if 'ProxyError' in kinds:return '代理连接失败；核对系统代理与网络授权，不绕过代理'
    if any(isinstance(e,ssl.SSLError) for e in chain) or 'SSLError' in kinds or 'SSLEOFError' in kinds:
        if 'WRONG_VERSION_NUMBER' in tokens:return 'TLS 协议版本异常（WRONG_VERSION_NUMBER）；核对代理协议设置'
        if 'UNEXPECTED_EOF' in tokens:return 'TLS 握手提前断开（UNEXPECTED_EOF）；可能是上游或网络代理中断'
        return 'TLS 握手失败（SSLError）；未关闭证书校验，请检查网络代理与证书配置'
    return f'SDK/网络异常（{type(exc).__name__}）'

def ak_call(adapter,name,**kwargs):
    try:fn=getattr(adapter,name)
    except AttributeError as e:raise AKFailure(name,'当前 SDK 缺少此接口，请核对支持版本 1.21.3') from e
    try:return fn(**kwargs)
    except Exception as e:
        status=getattr(getattr(e,'response',None),'status_code',None)
        if type(status) is int and 100<=status<=599:
            desc=f'HTTP {status}'+('，上游限流；请等待，勿连续重试' if status==429 else '，上游接口未返回可用数据')
        else:desc=ak_network_detail(e)
        raise AKFailure(name,desc) from e
def ak_date(v):
    raw=str(v)
    if re.fullmatch(r'\d{8}',raw):return f'{raw[:4]}-{raw[4:6]}-{raw[6:]}'
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:[ T]00:00:00(?:\.0+)?)?',raw):return raw[:10]
    return None
def ak_cols(table,required,stage):
    if any(c not in table.columns for c in required):raise AKFailure(stage,'源字段变化，缺少必需列')
def ak_stock_identity(adapter,i):
    venue,code,typ=i.split(':')
    if i in REFERENCES:return REFERENCES[i][1]
    # Query only the exchange requested. A current list cannot establish
    # delisted/historical membership; never promote absent/ambiguous codes.
    if venue=='SSE':
        board='科创板' if code.startswith('688') else '主板A股'
        t=ak_call(adapter,'stock_info_sh_name_code',symbol=board);col='证券代码';ref=AK_SSE_REGISTRY
    elif venue=='SZSE':
        t=ak_call(adapter,'stock_info_sz_name_code',symbol='A股列表');col='A股代码';ref=AK_SZSE_REGISTRY
    else:return None
    if t.empty:return None
    ak_cols(t,(col,), '交易所身份')
    matches=[r for _,r in t.iterrows() if str(r[col])==code]
    return ref if len(matches)==1 else None
def ak_stock_quote(adapter,i,d,ref):
    venue,code,_=i.split(':');q=d.replace('-','')
    # This SDK chooses EM market 1 for codes starting with 6; the official
    # registry check came first. A contradictory prefix is not permitted.
    if (venue=='SSE') != code.startswith('6'):raise AKFailure('市场校验','SDK 市场编码与已核验交易所不一致')
    t=ak_call(adapter,'stock_zh_a_hist_em',symbol=code,period='daily',start_date=q,end_date=q,adjust='')
    if t.empty:return result('pending' if day(d)==now().astimezone(CST).date() else 'unknown','没有该日日线，不能推定停牌或无风险')
    cols=('日期','股票代码','开盘','收盘','最高','最低','成交量');ak_cols(t,cols,'日线校验')
    matched=[]
    for _,r in t.iterrows():
        if str(r['股票代码'])!=code:raise AKFailure('日线校验','返回股票代码与请求不一致')
        dt=ak_date(r['日期']);
        if dt is None:raise AKFailure('日线校验','返回业务日期无效')
        if dt==d:matched.append(r)
    if not matched:return result('unknown','未取得目标交易日记录，不会替换为旧行情')
    if len(matched)!=1:raise AKFailure('日线校验','目标日有重复行')
    r=matched[0];raw={c:str(r[c]) for c in cols};vol=Decimal(number(raw['成交量'],0))
    if vol<=0:return result('unknown','成交量为零且未提供明确停牌标识，不能判断交易状态')
    # A-share EM stock history volume is lots, 1 lot=100 shares (NOT
    # assumed for the distinct ETF interface). Retain original lots in evidence.
    shares=vol*100
    if shares%1:raise AKFailure('日线校验','成交量转换后不是整数股')
    raw.update(identity_ref=ref,volume_unit='手',endpoint='stock_zh_a_hist_em',market=venue)
    v={f:raw[c] for f,c in [('open','开盘'),('close','收盘'),('high','最高'),('low','最低')]}
    v.update(volume=format(shares,'f'),suspended=False,adjustment='unadjusted')
    return result('available','AKShare 日线（不复权），成交量由手换为股；不是实时行情',[record(i,'quote',d,'AKShare / 东方财富',AK_STOCK_DOC,v,raw)])
def ak_financial(adapter,i,d,ref):
    venue,code,_=i.split(':');sym=code+('.SH' if venue=='SSE' else '.SZ')
    t=ak_call(adapter,'stock_financial_analysis_indicator_em',symbol=sym,indicator='按报告期')
    if t.empty:return result('pending','指定报告期尚无数据或该源未覆盖')
    cols=('SECUCODE','SECURITY_CODE','REPORT_DATE','PARENTNETPROFIT','TOTALOPERATEREVE');ak_cols(t,cols,'财务校验')
    matched=[]
    for _,r in t.iterrows():
        if str(r['SECUCODE'])!=sym or str(r['SECURITY_CODE'])!=code:raise AKFailure('财务校验','返回证券身份不匹配')
        dt=ak_date(r['REPORT_DATE'])
        if dt is None:raise AKFailure('财务校验','报告日期无效')
        if dt==d:matched.append(r)
    if not matched:return result('pending','指定报告期尚无披露或覆盖缺口')
    if len(matched)!=1:raise AKFailure('财务校验','同一报告期多个结果，拒绝任意选取')
    r=matched[0];raw={c:str(r[c]) for c in cols};raw.update(identity_ref=ref,endpoint='stock_financial_analysis_indicator_em',basis='按报告期')
    # Notice date is not required/documented by this SDK contract. If supplied,
    # keep date precision and reject impossible values; otherwise first seen
    # time is the availability boundary (not a made-up disclosure date).
    extra={}
    if 'NOTICE_DATE' in t.columns and str(r['NOTICE_DATE']) not in ('','None','nan','NaT'):
        pub=ak_date(r['NOTICE_DATE']);
        if pub is None or day(pub)<day(d) or day(pub)>now().astimezone(CST).date():raise AKFailure('财务校验','披露日期无效')
        raw['NOTICE_DATE']=str(r['NOTICE_DATE']);extra['published_date']=pub
    records=[]
    for key,name in [('PARENTNETPROFIT','归属母公司净利润'),('TOTALOPERATEREVE','营业总收入')]:
        if raw[key] in ('','None','nan','NaN','NaT','<NA>'):continue
        try:value=number(raw[key])
        except Invalid:raise AKFailure('财务校验',name+'无法可靠解析')
        records.append(record(i,'financial',d,'AKShare / 东方财富',AK_STOCK_DOC,dict(metric=name,value=value,unit='CNY',basis='AKShare 财务指标（按报告期）'),raw,**extra))
    if not records:return result('pending','报告期存在但目标指标缺失')
    return result('available','财务指标按报告期；无公告日期时仅以首次采集为可得时刻',records)
def ak_calendar(adapter,i,d):
    t=ak_call(adapter,'calendar_trade_date_hist_sina')
    if t.empty:return result('unknown','新浪交易日历为空，不能认定休市')
    ak_cols(t,('trade_date',),'交易日历校验')
    found=False
    for _,r in t.iterrows():
        dt=ak_date(r['trade_date'])
        if dt is None:raise AKFailure('交易日历校验','源返回日期无效')
        if dt==d:found=True
    if not found:return result('unknown','新浪交易日列表未包含该日，不能据缺失认定休市；沪市休市请选上交所公告')
    return result('available','新浪交易日期列表明确包含该日',[record(i,'calendar',d,'AKShare / 新浪财经','https://finance.sina.com.cn/realstock/company/klc_td_sh.txt',{'is_open':True},{'trade_date':d,'endpoint':'calendar_trade_date_hist_sina','scope':'仅明确列出的交易日'})])
def ak(adapter,i,k,d):
    if not ak_eligible(i,k) or k not in CAPS['akshare'].get(i.split(':')[-1],[]):raise Invalid('当前 SDK 仅收代码，缺少已核实的市场/品种映射，拒绝联网查询')
    venue,code,typ=i.split(':')
    if k=='calendar':return ak_calendar(adapter,i,d)
    if typ=='stock' and k in ('quote','financial'):
        # Today's final daily close should not be requested during a trading session.
        local=now().astimezone(CST)
        if k=='quote' and day(d)==local.date() and local.hour<16:return result('pending','当日尚未到盘后更新时段；不将盘中值写成收盘价，请收盘后查询')
        ref=ak_stock_identity(adapter,i)
        if ref is None:return result('unknown','尚不能核验该证券在所选交易所属于 A 股；请核对代码或导入授权数据')
        return ak_stock_quote(adapter,i,d,ref) if k=='quote' else ak_financial(adapter,i,d,ref)
    return ak_legacy(adapter,i,k,d)
def ak_legacy(adapter,i,k,d):
    if i not in REFERENCES:raise Invalid('当前 SDK 仅收代码，缺少已核实的市场/品种映射，拒绝联网查询')
    venue,code,typ=i.split(':'); q=d.replace('-','')
    if k=='nav':
        table=ak_call(adapter,'fund_open_fund_info_em',symbol=code,indicator='单位净值走势')
        cols=('净值日期','单位净值'); idx=0
    elif k=='quote':
        table=ak_call(adapter,'fund_etf_hist_em',symbol=code,period='daily',start_date=q,end_date=q,adjust='')
        cols=('日期','开盘','最高','最低','收盘','成交量');idx=0
    else:
        table=ak_call(adapter,'stock_individual_notice_report',symbol=code,indicator='全部',start_date=q,end_date=q)
        cols=('公告日期','公告标题','网址');idx=0
    if table.empty:return result('pending','该源没有返回记录；不能确认无公告、无风险或停牌')
    if any(c not in table.columns for c in cols):raise ValueError('源端字段变化；拒绝猜测映射')
    records=[]
    for _,rec in table.iterrows():
        raw={c:str(rec[c]) for c in cols}
        if raw[cols[idx]][:10]!=d:continue
        if k=='announcement' and str(rec.get('代码',''))!=code:raise ValueError('公告返回代码未匹配')
        if k=='nav':v=dict(nav=raw['单位净值']); ref=AKDOC+'fund/fund_public.html';extra={}
        elif k=='quote':
            if Decimal(number(raw['成交量'],0))==0:return result('unknown','ETF 记录成交量为零但无明确停牌字段；不认定正常或停牌')
            ref=AKDOC+'fund/fund_public.html'
            v={'close':raw['收盘'],'high':raw['最高'],'low':raw['最低'],'open':raw['开盘'],'adjustment':'unadjusted','suspended':False};extra={}
        else:
            ref=source_ref(raw['网址']);v=dict(title=raw['公告标题'],document_ref=ref);extra=dict(event_id=hashof(ref),published_date=d)
        records.append(record(i,k,d,'AKShare / 东方财富',ref,v,raw,**extra))
        if len(records)>LIMIT:raise ValueError('结果过多，拒绝静默截断')
    if not records:return result('pending','没有指定日期的记录；不会把较早净值或公告充作今日更新')
    return result('available','源记录已归一；该接口不代表全市场完整性',records)
def execute(provider,i,k,d):
    if provider not in capabilities(i,k):raise Invalid('该来源不支持此品种或市场')
    if provider=='sse-calendar':
        from .sse import fetch_calendar
        return fetch_calendar(i,d)
    if provider=='baostock':
        import baostock as bs
        return bao(bs,i,k,d)
    ak_tls_setup()
    import akshare
    return ak(akshare,i,k,d)
def child():
    # The wire format must not depend on the Windows console/pipe code page.
    inp=json.loads(sys.stdin.buffer.read().decode('utf-8')); holder=io.StringIO()
    try:
        with redirect_stdout(holder),redirect_stderr(holder):v=execute(*inp)
    except AKFailure as e:
        try:sdk=package_version('akshare')
        except PackageNotFoundError:sdk=''
        suffix=f'（SDK {sdk}）' if re.fullmatch(r'[0-9A-Za-z.+-]{1,32}',sdk) else ''
        v=result('error',e.detail+suffix)
    except BaoFailure as e:
        try:sdk=package_version('baostock')
        except PackageNotFoundError:sdk=''
        suffix=f'（SDK {sdk}）' if re.fullmatch(r'[0-9A-Za-z.+-]{1,32}',sdk) else ''
        v=result('error',e.detail+suffix)
    except ImportError as e:v=result('error','未装可选数据源依赖：'+str(e.name or 'provider')[:80])
    except Exception as e:v=result('error','源服务、网络或格式异常（'+type(e).__name__+'）；未替换最近有效值')
    # Binary UTF-8 avoids cp936/cp1252 output and Windows reader-thread decode errors.
    sys.stdout.buffer.write(json.dumps(v,ensure_ascii=False,allow_nan=False).encode('utf-8'))
    sys.stdout.buffer.flush()
def fetch(provider,i,k,d):
    try:
        p=subprocess.run([sys.executable,'-m','investpilot.data.providers'],cwd=PROJECT_ROOT,input=json.dumps([provider,i,k,d],ensure_ascii=False).encode('utf-8'),capture_output=True,timeout=25)
        if p.returncode or not isinstance(p.stdout,bytes) or not p.stdout or len(p.stdout)>2_000_000:raise ValueError('适配器输出为空、异常或超过限制')
        decoded=json.loads(p.stdout.decode('utf-8'))
        if not isinstance(decoded,dict):raise ValueError('适配器响应不是 JSON 对象')
        return decoded
    except subprocess.TimeoutExpired:return result('error','数据源 25 秒内未响应，保留已采集记录，可稍后重试')
    except (ValueError,OSError):return result('error','适配器异常退出，未写入部分数据')
if __name__=='__main__':child()

