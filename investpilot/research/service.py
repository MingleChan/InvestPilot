"""Same-origin research endpoints. No network providers or references to account holdings."""
from hmac import compare_digest
from .rules import METRICS,TEMPLATES,DIMS,parse_rule,evaluate
from .evidence import ResearchStore,cutoff,shape,stock,Invalid,day
from .analysis import scores,methods,valuate,technical
from investpilot.data.domain import hashof,now,CST

class Research:
    def __init__(self,market_store): self.store=ResearchStore(market_store)
    def dispatch(self,method,name,params,req):
        s=self.store
        if method=='POST' and name in ('import','preview'):return s.import_(req,preview=name=='preview')
        if method=='POST' and name=='parse':
            shape(req,'formula');ast,normalized=parse_rule(req.get('formula'))
            return dict(normalized=normalized,digest=hashof({'schema':1,'normalized':normalized}))
        if method=='POST' and name=='plan':return s.save_note(req)
        st=cutoff((params if method=='GET' else req).get('as_of'))
        if method=='GET' and name=='catalog':return dict(version=1,as_of=st,today=now().astimezone(CST).date().isoformat(),metrics=list(METRICS.values()),templates=[dict(id=k,label=l,formula=f) for k,l,f in TEMPLATES],dimensions=[dict(key=k,label=l,weight=w,metric=m,low=a,high=b) for k,l,w,m,a,b in DIMS],instruments=s.universe(st),methods=methods())
        if method=='POST' and name=='screen':
            shape(req,'formula digest confirmed pool weights as_of');ast,norm=parse_rule(req.get('formula'));digest=req.get('digest')
            if req.get('confirmed') is not True or not isinstance(digest,str) or not compare_digest(hashof({'schema':1,'normalized':norm}).encode(),digest.encode()):raise Invalid('须先核对转换后的表达式；条件变化后请重新预览')
            u=s.universe(st);pool=req.get('pool');weights=req.get('weights');scores({},weights)
            if pool is not None:
                if not isinstance(pool,list) or len(pool)>1000:raise Invalid('股票池须为最多1000个独立证券标识')
                codes={stock(k) for k in pool}
                if len(codes)!=len(pool):raise Invalid('股票池有重复标的')
                # Do not discard unknown symbols: they should be explicitly indeterminate.
                by={e['instrument']:e for e in u}
                u=[by.get(i,{'instrument':i,'name':i,'industry':None}) for i in pool]
            rows=[];counts=dict(total=len(u),matched=0,unmatched=0,unknown=0)
            for p in u:
                m=s.read(p['instrument'],st)[2] if p['industry'] is not None else {}
                reasons=[];match=evaluate(ast,m,reasons)
                for r in reasons:r['evidence']=m.get(r['metric'])
                rows.append(dict(instrument=p['instrument'],name=p['name'],match=match,reasons=reasons,scores=scores(m,weights)))
                counts['matched' if match is True else 'unmatched' if match is False else 'unknown']+=1
            return dict(normalized=norm,as_of=st,rows=rows,counts=counts)
        if method=='POST' and name=='value':
            shape(req,'instrument method scenarios as_of');p,_,m,_,_=s.read(stock(req.get('instrument')),st)
            return s.save_valuation(p['instrument'],dict(as_of=st,profile_version=p['version'],**valuate(req,p,m)),req['scenarios'])
        if method=='GET' and name=='detail':
            i=stock(params.get('instrument'));p,h,m,ns,n=s.read(i,st);ss=scores(m);ts=technical(h);warnings=[]
            if p.get('r1_rejected'):warnings.append('未采用数据工作台 口径不符或不适用的证据：'+', '.join(x['key'] for x in p['r1_rejected'][:8]))
            if p['conflicts']:warnings.append('同日证据存在数值或口径冲突，相关指标不参与筛选或估值：'+', '.join(x['key'] for x in p['conflicts'][:8]))
            if p.get('r1_history_truncated'):warnings.append('数据工作台仅提供最近100条 '+', '.join(p['r1_history_truncated'])+' 记录；不代表完整行情或公告历史。')
            if ss['confidence']<100:warnings.append('评分维度证据不全；覆盖率不是预测正确率，不与完整样本混排。')
            if 'CLOSE' not in m:warnings.append('没有已授权且可见的未复权收盘价。')
            elif (day(st[:10])-day(m['CLOSE']['date'])).days>5:warnings.append('最近可见的收盘价已超过5个日历日，不是实时价格。')
            if not p['use_r1_manual']:warnings.append('未授权引用本地 手工数据；AKShare 学术数据不用于此研究。')
            if not ns:warnings.append('没有已导入公告，并不代表没有公告。')
            peers=[];pe=m.get('PE_TTM');industry=p['industry']
            if pe and pe['value']>0 and industry not in ('未知','其他','未分类',''):
                for other in s.universe(st):
                    j=other['instrument']
                    if j==i or other['industry']!=industry:continue
                    pm=s.read(j,st)[2].get('PE_TTM')
                    if pm and pm['value']>0 and pm['date']==pe['date'] and pm['basis']==pe['basis']:peers.append(dict(instrument=j,name=other['name'],pe=pm['value'],evidence=pm))
            if len(peers)<3:warnings.append('不足3个同业同日同口径可比样本，仅列原始观察，不计算同行估值。')
            comparable=None
            if len(peers)>=3:
                from statistics import median
                comparable=dict(metric='PE_TTM',median=median(x['pe'] for x in peers),unit='倍',n=len(peers),date=pe['date'],basis=pe['basis'])
            return dict(**p,as_of=st,metrics=m,history=h,announcements=ns,scores=ss,peers=peers,peer_reference=comparable,technical=ts,plan=n,valuations=s.valuations(i,st),warnings=warnings+ts['warnings'])
        raise Invalid('未知研究接口')
