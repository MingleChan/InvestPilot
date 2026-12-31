"""Local-read research operations. Import is the only state-changing operation."""
from .scenario import scenario
from .analysis import *
class Funds:
    def __init__(self,market_store):self.store=Store(market_store)
    def dispatch(self,method,name,params,req):
        if method=='POST' and name in ('import','preview'):return self.store.ingest(req,name=='preview')
        st=cutoff((params if method=='GET' else req).get('as_of'));b=Book(self.store.rows(st),st)
        if method=='GET' and name=='catalog':
            universe=[]
            for i in sorted({k[0] for k in b.keys}):
                p=b.latest(i,'profile');universe.append(dict(instrument=i,name=p['data']['name'] if p else i,
                category=p['data']['category'] if p else None))
            return dict(version=1,as_of=st,instruments=universe,source_mode='authorized_local',
                        example=[dict(instrument='CNFUND:000001:fund',kind='profile',date='2020-01-01',
                         available_at='2020-01-02T10:00:00+08:00',source_ref='file:replace-with-authorized-file.json',
                         data=dict(name='格式示例：请替换，非真实资料',category='active'))])
        if method!='POST':raise Invalid('此接口不支持该操作')
        if name=='report':shape(req,'instrument','as_of');return report(b,fund(req['instrument']))
        if name=='compare':shape(req,'instrument other','as_of');return compare(b,fund(req['instrument']),fund(req['other']))
        if name=='overlap':shape(req,'portfolio','as_of');return overlap(b,req['portfolio'])
        if name=='scenario':return scenario(b,req)
        raise Invalid('未知基金研究接口')
