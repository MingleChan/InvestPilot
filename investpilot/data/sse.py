"""User-initiated lookup in named official SSE holiday notices; never infer weekdays."""
from html.parser import HTMLParser
from urllib.request import urlopen,Request
from datetime import date
import re,hashlib
NOTICES={
 2025:'https://www.sse.com.cn/disclosure/announcement/general/c/c_20241223_10767108.shtml',
 2026:'https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml',
 2027:'https://www.sse.com.cn/disclosure/dealinstruc/closed/c/c_20261224_10842072.shtml'}
class Visible(HTMLParser):
    def __init__(self):super().__init__();self.parts=[]
    def handle_data(self,x):self.parts.append(x)
def lookup(raw,dt):
    h=Visible();h.feed(raw.decode('utf8'));body=re.sub(r'\s+','',''.join(h.parts))
    if str(dt.year)+'年' not in body or '休市安排' not in body:raise ValueError('通知格式变化')
    part=r'(\d{1,2})月(\d{1,2})日(?:[（(]星期[一二三四五六日天][）)])?'
    answers=set()
    for am,ad,bm,bd in re.findall(part+'至'+part+'休市',body):
        if date(dt.year,int(am),int(ad))<=dt<=date(dt.year,int(bm),int(bd)):answers.add(False)
    for mm,dd in re.findall(part+'起照常开市',body):
        if date(dt.year,int(mm),int(dd))==dt:answers.add(True)
    if len(answers)>1:raise ValueError('同一日期出现不同结果')
    return next(iter(answers),None)
def fetch_calendar(i,d):
    from .providers import result,record
    dt=date.fromisoformat(d); ref=NOTICES.get(dt.year)
    if not ref:return result('unknown','该年份不在已登记的上交所公告范围')
    with urlopen(Request(ref,headers={'User-Agent':'InvestPilot/0.2 (local non-commercial research)'}),timeout=12) as res:
        if res.geturl()!=ref:raise ValueError('公告重定向，需重新核对')
        raw=res.read(450001)
    if len(raw)>450000:raise ValueError('公告超过大小限制')
    flag=lookup(raw,dt)
    if flag is None:return result('unknown','该日未出现在本适配器可核对的放假区间或恢复交易日；不能推断开市')
    meta={'document_sha256':hashlib.sha256(raw).hexdigest(),'matched_date':d,'scope':'上交所公告明列休市区间或恢复开市日，不是完整交易日历'}
    return result('available','上交所年度公告所列区间；不是完整交易日历',[record(i,'calendar',d,'上海证券交易所',ref,{'is_open':flag},meta)])

