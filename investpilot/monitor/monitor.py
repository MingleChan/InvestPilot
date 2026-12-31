"""Local evidence monitor: immutable event history; notifications are local receipts only."""
from contextlib import closing
from datetime import timedelta
from threading import Lock,Event,Thread
from decimal import Decimal
import sqlite3,json,re
from investpilot.data.domain import Invalid,stamp,clock,day,CST,now,identity,hashof
from investpilot.funds.evidence import shape,num,frac
from investpilot.funds.analysis import Book,events as fund_events
FILE='monitor-r5.sqlite3'
DEFAULT=dict(enabled=False,local_notifications=True,quiet_start='22:00',quiet_end='07:30')
LEVELS=('urgent','important','watch','normal','info')
SCHEDULE=[dict(id=i,time=t,label=l,calendar=c) for i,t,l,c in [
 ('overnight','07:30','隔夜资料','daily'),('risk','08:30','公告风险','trading'),('auction','09:25','竞价资料检查','trading'),
 ('intraday','交易时段每5分钟','行情条件','trading'),('noon','11:35','午间汇总','trading'),('close','15:30','盘后复盘','trading'),
 ('evening','19:00','晚间公告','daily'),('nav','22:00','基金净值','daily'),('weekly','周六 10:00','周报','weekly'),('monthly','月末 22:00','配置检查','monthly')]]
def encode(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,allow_nan=False)
def settings(v):
    shape(v,'enabled local_notifications quiet_start quiet_end')
    if type(v['enabled']) is not bool or type(v['local_notifications']) is not bool:raise Invalid('开关需为布尔值')
    for k in ('quiet_start','quiet_end'):
        if not isinstance(v[k],str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',v[k]):raise Invalid('静默时间格式 HH:MM (北京时间)')
    return v
def watching(v):
    shape(v,'instrument kind','threshold hysteresis cooldown_minutes id level');i=identity(v['instrument']);k=v['kind']
    if k not in ('price_above','price_below','evidence'):raise Invalid('无效监控类型')
    r=dict(instrument=i,kind=k)
    if k!='evidence':
        if i.endswith(':fund'):raise Invalid('基金不是场内实时价格；请用证据监控')
        r.update(threshold=num(v.get('threshold'),.000001,1e8),hysteresis=num(v.get('hysteresis',.01),.000001,.5))
        m=v.get('cooldown_minutes',60)
        if type(m) is not int or not 1<=m<=10080:raise Invalid('冷却期须为1–10080分钟')
        r['cooldown_minutes']=m
        r['level']=v.get('level','watch')
        if r['level'] not in LEVELS:raise Invalid('无效通知等级')
    elif any(x in v for x in ('threshold','hysteresis','cooldown_minutes')):raise Invalid('证据监控不接受价格字段')
    r['id']=hashof([i,k])
    return r
def quiet(v,t):
    h=t.astimezone(CST).strftime('%H:%M');a,b=v['quiet_start'],v['quiet_end']
    return (a<=h<b if a<b else h>=a or h<b) if a!=b else False
class Monitor:
    def __init__(self,market_store,funds,clock_fn=now):
        self.market_store=market_store;self.funds=funds;self.clock_fn=clock_fn;self.path=market_store.path.with_name(FILE);self.lock=Lock();self.stop_event=Event();self.thread=None;self.weekly_health=None
        with closing(self.conn()) as c,c:
            if c.execute('pragma user_version').fetchone()[0] not in (0,1):raise Invalid('监控数据库版本不兼容')
            c.executescript("""pragma journal_mode=WAL;
            create table if not exists settings(n integer primary key check(n=1),body text not null);
            create table if not exists watches(id text primary key,body text not null,armed integer not null default 1,last_at text,last_version text);
            create table if not exists events(id text primary key,body text not null,state text not null,snooze text,delivery text not null);
            create table if not exists runs(id text primary key,body text not null);
            create table if not exists receipts(id text primary key,at text not null,event_id text not null,channel text not null,state text not null);
            pragma user_version=1;""")
            c.execute('insert or ignore into settings values(1,?)',(encode(DEFAULT),))
    def conn(self):
        c=sqlite3.connect(self.path,timeout=5);c.row_factory=sqlite3.Row;return c
    def config(self,c):return json.loads(c.execute('select body from settings where n=1').fetchone()[0])
    def state(self):
        with closing(self.conn()) as c:
            return dict(settings=self.config(c),watches=[json.loads(r['body']) for r in c.execute('select body from watches order by id')],
                runs=[json.loads(r[0]) for r in c.execute('select body from runs order by rowid desc limit 200')],
                events=[dict(json.loads(r['body']),state=r['state'],snooze_until=r['snooze'],delivery=r['delivery']) for r in c.execute('select * from events order by rowid desc limit 500')],
                schedule=SCHEDULE,channel_states=[dict(id='local',state='configured' if self.config(c)['local_notifications'] else 'disabled',detail='仅应用内通知，不发送到系统或外部服务')]+[dict(id=x,state='unconfigured',detail='未获渠道授权，未实现或验证真实外部投递') for x in ('bark','web_push','wecom')],
                receipts=[dict(r) for r in c.execute('select * from receipts order by rowid desc limit 500')],scheduler_alive=bool(self.thread and self.thread.is_alive()),timezone='Asia/Shanghai',scheduler_policy='仅服务运行且开启时，在北京时间计划分钟检查；停机或暂停期间不自动追补。可手动检查本机最新资料。')
    def publish(self,c,cfg,t,i,k,level,title,detail,evidence,key):
        ident=hashof([i,k,key]);v=dict(id=ident,instrument=i,kind=k,level=level,title=title,detail=detail,evidence=evidence,created_at=stamp(t))
        return c.execute('insert or ignore into events values(?,?,\'unread\',null,\'pending\')',(ident,encode(v))).rowcount
    def deliver(self,c,cfg,t):
        # One distinct receipt per event; no claimed external transport. Non-urgent
        # events wait during quiet hours; watch events are grouped in local UI.
        for r in c.execute("select * from events where delivery in ('pending','quiet','disabled')").fetchall():
            v=json.loads(r['body']);state='disabled' if not cfg['local_notifications'] else 'quiet' if quiet(cfg,t) and v['level']!='urgent' else 'silent' if v['level']=='info' else 'digest' if v['level']=='normal' else 'merged' if v['level']=='watch' else 'local'
            if r['state']=='snoozed':continue
            if r['state'] in ('ignored','read'):state='dismissed'
            if state in ('local','merged','digest','silent','dismissed'):
                c.execute('insert or ignore into receipts values(?,?,?,?,?)',(hashof([v['id'],'local']),stamp(t),v['id'],'local',state))
            c.execute('update events set delivery=? where id=?',(state,v['id']))
        c.execute("update events set state='unread',snooze=null where state='snoozed' and snooze<=?",(stamp(t),))
    def authorized(self,i,k,t):
        # R1 academic/network market data is excluded. Manual file import is explicitly authorized.
        return self.market_store.read(i,k,as_of=stamp(t),provider='local-import')
    def calendar(self,t,i=None):
        dates=[]
        for j in ([i] if i and not i.endswith(':fund') else [x for x in self.market_store.instruments() if not x.endswith(':fund')]):
            for p in ('local-import','sse-calendar'):
                try:
                    history=self.market_store.read(j,'calendar',as_of=stamp(t),provider=p)['history']
                    for r in history:
                        if r['date']==t.astimezone(CST).date().isoformat():dates.append(r['data']['is_open'])
                except Invalid:pass
        return dates[0] if dates and len(set(dates))==1 else None
    def check(self,c,cfg,t,wr):
        w=json.loads(wr['body']);i=w['instrument'];k=w['kind'];n=0
        kind='nav' if i.endswith(':fund') else 'quote'
        snapshot=self.authorized(i,kind,t);r=snapshot['latest']
        if i.endswith(':fund'):
            book=Book(self.funds.rows(stamp(t)),stamp(t));rn=book.latest(i,'nav')
            if rn and (not r or rn['date']>r['date']):r=rn
            if book.conflicted(i,'nav') and not rn:r=None
        conflict=False
        if kind=='quote' and r:
            latest=[x for x in snapshot['history'] if x['date']==r['date'] and x['data']['adjustment']=='unadjusted']
            if len({(x['data'].get('close'),x['data']['suspended']) for x in latest})>1:
                conflict=True
                n+=self.publish(c,cfg,t,i,'conflict','important','同日行情来源冲突','价格条件未判断；请核对授权数据来源',latest,[x['version'] for x in sorted(latest,key=lambda z:z['version'])])
            if latest:r=latest[0]
        localday=t.astimezone(CST).date()
        # Staleness depends on authorized trading calendars (stocks/ETFs), and age;
        # unknown calendar never implies market open. Same stale episode deduplicates.
        stale=not r or (localday-day(r['date'])).days>4 or (kind=='quote' and t.astimezone(CST).strftime('%H:%M')>='19:00' and self.calendar(t,i) is True and r['date']!=localday.isoformat())
        if stale:
            n+=self.publish(c,cfg,t,i,'stale','important','资料缺失或过期','最近资料为空或超过4个日历日；非实时，不代表无风险',{'snapshot_status':snapshot['status'],'last':r},r['version'] if r else 'missing')
        if snapshot['source_issues']:
            n+=self.publish(c,cfg,t,i,'source_failure','important','数据更新问题','授权资料最后一次更新存在问题',snapshot['source_issues'],hashof(snapshot['source_issues']))
        if k!='evidence' and r and not stale and not conflict and snapshot['status'] not in ('error','pending','unknown','suspended') and not r['data'].get('suspended') and r['data'].get('adjustment')=='unadjusted':
            if wr['last_version']!=r['version'] or (wr['armed'] and wr['last_at'] and clock(wr['last_at'])+timedelta(minutes=w['cooldown_minutes'])<=t):
                px=Decimal(r['data']['close']);th=Decimal(str(w['threshold']));h=Decimal(str(w['hysteresis']))
                armed=bool(wr['armed']);last=wr['last_at'];above=k=='price_above'
                match=px>=th if above else px<=th
                reset=px<=th*(1-h) if above else px>=th*(1+h)
                if reset:armed=True
                eligible=not last or clock(last)+timedelta(minutes=w['cooldown_minutes'])<=t
                if match and armed and eligible:
                    n+=self.publish(c,cfg,t,i,k,w.get('level','watch'),'收盘价触及观察条件','仅依据已导入未复权收盘价，不是实时信号或买卖建议',{'watch':w,'observation':r},[w['id'],r['version'],w['threshold']])
                    last=stamp(t);armed=False
                c.execute('update watches set armed=?,last_at=?,last_version=? where id=?',(int(armed),last,r['version'],w['id']))
        if k=='evidence':
            for a in self.authorized(i,'announcement',t)['history']:
                n+=self.publish(c,cfg,t,i,'announcement','normal',a['data']['title'],'来源已披露的公告；未推断影响或严重程度',a,[a['id'],a['version']])
            if not i.endswith(':stock'):
                b=Book(self.funds.rows(stamp(t)),stamp(t))
                for e in fund_events(b,i):
                    n+=self.publish(c,cfg,t,i,'fund_'+e['kind'],'important','基金披露发生变化','新旧披露对照；不是当前实时状态',e,e['id'])
        return n
    def execute(self,job='manual',slot=None,t=None,cal_required=False):
        t=t or self.clock_fn();ident=hashof([job,slot or stamp(t)]);n=0
        with self.lock:
            with closing(self.conn()) as c,c:
                c.execute('begin immediate')
                if c.execute('select 1 from runs where id=?',(ident,)).fetchone():return
                c.execute('savepoint task')
                try:
                    cfg=self.config(c);cal=self.calendar(t) if cal_required else None
                    if job!='manual' and not cfg['enabled']:status,detail='disabled','调度未开启'
                    elif cal_required and cal is not True:status,detail=('skipped','授权日历确认休市') if cal is False else ('blocked','授权交易日历缺失或冲突')
                    else:
                        for w in c.execute('select * from watches').fetchall():n+=self.check(c,cfg,t,w)
                        status,detail='complete',f'本机授权证据检查；新增 {n} 条事件。无实时行情/新闻或外部更新。'
                        if job=='weekly' and self.weekly_health is not None:
                            hid=self.weekly_health(t,slot);detail+=' 本周健康快照：'+hid
                    self.deliver(c,cfg,t)
                    c.execute('release task')
                except Exception as e:
                    c.execute('rollback to task');c.execute('release task');status,detail='failed','本机证据检查失败（'+type(e).__name__+'）';n=0
                c.execute('insert into runs values(?,?)',(ident,encode(dict(id=ident,job=job,at=stamp(t),status=status,detail=detail,slot=slot,new_events=n))))
    def tick(self,t=None):
        t=t or self.clock_fn();l=t.astimezone(CST);d=l.date().isoformat();h=l.strftime('%H:%M')
        with closing(self.conn()) as c,c:
            cfg=self.config(c)
            if not cfg['enabled']:return
        for j in SCHEDULE:
            k=j['id'];tm=j['time'];eligible=h==tm
            if k=='intraday':eligible=('09:30'<=h<='11:30' or '13:00'<=h<='15:00') and l.minute%5==0
            if k=='weekly':eligible=l.weekday()==5 and h=='10:00'
            if k=='monthly':eligible=(l.date()+timedelta(days=1)).month!=l.month and h=='22:00'
            if eligible:self.execute(k,d+'T'+h,t,j['calendar']=='trading')
        with self.lock,closing(self.conn()) as c,c:self.deliver(c,self.config(c),t)
    def start(self):
        if self.thread and self.thread.is_alive():return
        self.stop_event.clear()
        def loop():
            while not self.stop_event.is_set():
                try:self.tick()
                except (sqlite3.Error,OSError):pass # service restart/DB failures cannot be recorded if disk unavailable
                self.stop_event.wait(1)
        self.thread=Thread(target=loop,name='investpilot-local-monitor',daemon=True);self.thread.start()
    def stop(self):
        self.stop_event.set()
        if self.thread:self.thread.join(timeout=5)
    def dispatch(self,method,name,params,req):
        if method=='GET' and name=='state':return self.state()
        if method!='POST':raise Invalid('无效监控操作')
        t=self.clock_fn()
        if name=='run':
            shape(req);self.execute(t=t);return self.state()
        if name=='digest':
            shape(req,'period');p=req['period']
            if p not in ('daily','weekly'):raise Invalid('报告周期无效')
            end=t.astimezone(CST).date();start=end-timedelta(days=6 if p=='weekly' else 0)
            with closing(self.conn()) as c:
                # Historical digest not limited by display pagination.
                ev=[dict(json.loads(x['body']),state=x['state'],delivery=x['delivery']) for x in c.execute('select * from events') if start<=clock(json.loads(x['body'])['created_at']).astimezone(CST).date()<=end]
            return dict(period=p,start=start.isoformat(),end=end.isoformat(),events=ev,counts={k:sum(e['level']==k for e in ev) for k in LEVELS},warnings=['仅本机已有事件，不代表市场或新闻完整性。'])
        with self.lock,closing(self.conn()) as c,c:
            if name=='settings':c.execute('update settings set body=? where n=1',(encode(settings(req)),))
            elif name=='watch':
                w=watching(req);old=c.execute('select body from watches where id=?',(w['id'],)).fetchone()
                if not old:c.execute('insert into watches(id,body) values(?,?)',(w['id'],encode(w)))
                elif json.loads(old['body'])!=w:c.execute('update watches set body=?,armed=1,last_at=null,last_version=null where id=?',(encode(w),w['id']))
            elif name=='remove-watch':shape(req,'id');c.execute('delete from watches where id=?',(req['id'],))
            elif name=='event-action':
                shape(req,'id action','minutes');a=req['action'];states=dict(read='read',ignore='ignored',snooze='snoozed',unread='unread')
                if a not in states:raise Invalid('无效事件动作')
                mins=req.get('minutes',60)
                if type(mins) is not int or not 1<=mins<=10080:raise Invalid('稍后提醒1–10080分钟')
                if not c.execute('update events set state=?,snooze=? where id=?',(states[a],stamp(t+timedelta(minutes=mins)) if a=='snooze' else None,req['id'])).rowcount:raise Invalid('事件不存在')
            else:raise Invalid('未知监控接口')
        return self.state()
