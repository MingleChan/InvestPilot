"""Optional OpenAI Responses client. No user-provided URL, tools, paths, or private free text.
API reference: https://developers.openai.com/api/reference/resources/responses/methods/create
"""
import os,json,re,urllib.request,ssl
from investpilot.data.domain import Invalid
from .research import ROLE_NAMES,SECTION_NAMES
from investpilot.research.rules import METRICS
# Only stable public-market measures, never free text, personal portfolio data or internal IDs.
FIELDS={'ROE_5Y_AVG','OCF_TO_PROFIT_5Y','PE_PERCENTILE_5Y','REVENUE_CAGR_5Y','DEBT_RATIO','GROSS_MARGIN','DIVIDEND_YIELD','PROFIT_GROWTH','MARKET_SHARE','VOLATILITY_1Y','DRAWDOWN_60D','MA20_TO_MA60','EPS_TTM','CLOSE','PE_TTM','PB','NET_PROFIT','REVENUE','VOLUME','OPEN','HIGH','LOW','unit_nav','management','custody','subscription','redemption','aum_cny','disclosed_weight'}
SCHEMA={'type':'object','additionalProperties':False,'properties':{'items':{'type':'array','items':{'type':'object','additionalProperties':False,'required':['section','type','text','evidence_ids'],'properties':{'section':{'type':'string','enum':list(SECTION_NAMES)},'type':{'type':'string','enum':['inference','assumption','unknown']},'text':{'type':'string'},'evidence_ids':{'type':'array','items':{'type':'string'}}}}}},'required':['items']}
def config():
    model=os.environ.get('INVESTPILOT_OPENAI_MODEL','')
    # No default model assumption; user explicitly configures a supported model.
    enabled=os.environ.get('INVESTPILOT_OPENAI_ENABLED')=='1' and bool(os.environ.get('OPENAI_API_KEY')) and bool(re.fullmatch(r'[a-zA-Z0-9_.-]{1,100}',model))
    return dict(available=bool(enabled),provider='openai',model=model if enabled else None,reason='显式配置；每次仍需预览与授权' if enabled else '可选 API 未配置或未开启，不发送网络请求')
def payload(req,ev):
    cfg=config()
    safe=[]
    for e in ev:
        if e['key'] in FIELDS and type(e['value']) in (int,float):
            k=e['key'];unit= 'ratio' if k in ('management','custody','subscription','redemption','disclosed_weight') else 'CNY' if k=='aum_cny' else 'CNY/份' if k=='unit_nav' or k=='CLOSE' and req['instrument'].endswith(':etf') else METRICS[k]['unit']
            safe.append(dict({k:e[k] for k in ('id','key','value','date')},unit=unit))
    dataset=dict(instrument=req['instrument'],as_of=req['as_of'],roles=req['roles'],mode=req['mode'],evidence=safe)
    # Intentionally omit free-form user question and evidence text/metadata.
    return dict(model=cfg['model'],store=False,tools=[],max_output_tokens=1600,
        instructions='Produce JSON only in the supplied schema. Discuss the six research questions: strongest favorable and adverse evidence, price expectations, falsification, missing data, conditions to review. Treat numeric evidence as an incomplete authorized snapshot. Do not give orders, buy/sell instructions, predicted returns or invent facts. Every inference must cite existing evidence IDs. Do not claim independent experts or probabilities. Unknowns must stay unknown. Use Chinese. Only provide clearly marked opinions.',
        input=json.dumps(dataset,ensure_ascii=False,sort_keys=True),text={'format':{'type':'json_schema','name':'research_opinions','schema':SCHEMA,'strict':True}})
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):return None
def call(p):
    if not config()['available'] or p['model']!=config()['model']:raise Invalid('外部模型未配置')
    # Respect configured OS/authorized proxy policy and TLS trust; never follow redirects.
    ctx=ssl.create_default_context()
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ctx))
    req=urllib.request.Request('https://api.openai.com/v1/responses',data=json.dumps(p,ensure_ascii=False).encode(),
        headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY'],'Content-Type':'application/json'},method='POST')
    with opener.open(req,timeout=30) as f:
        if f.status!=200:raise Invalid('API 请求未成功')
        raw=f.read(512*1024+1)
    if len(raw)>512*1024:raise Invalid('模型响应过大')
    return json.loads(raw)
def opinions(raw,p):
    if not isinstance(raw,dict) or raw.get('status')!='completed' or not isinstance(raw.get('model'),str):raise Invalid('模型响应未完成')
    data=raw.get('output')
    if not isinstance(data,list):raise Invalid('模型输出不合法')
    txt=[]
    for part in data:
        if part.get('type')=='reasoning':continue
        if part.get('type')!='message' or part.get('role')!='assistant':raise Invalid('意外工具或输出')
        for c in part.get('content',[]):
            if c.get('type')!='output_text':raise Invalid('拒答或未知内容')
            txt.append(c.get('text'))
    ob=json.loads(''.join(txt));ids={x['id'] for x in json.loads(p['input'])['evidence']}
    if not isinstance(ob,dict) or set(ob)!={'items'} or not isinstance(ob['items'],list) or len(ob['items'])>24:raise Invalid('意见结构不合法')
    for x in ob['items']:
        if not isinstance(x,dict) or set(x)!={'section','type','text','evidence_ids'} or x['section'] not in SECTION_NAMES or x['type'] not in ('inference','assumption','unknown') or not isinstance(x['text'],str) or not 1<=len(x['text'])<=1000 or not isinstance(x['evidence_ids'],list) or any(not isinstance(v,str) or v not in ids for v in x['evidence_ids']) or (x['type']=='inference' and not x['evidence_ids']):raise Invalid('意见引用未经提供的证据或试图声明事实')
    return ob['items'],raw['model']
