"""Append-only, per-user evidence. Do not use the demo browser store or demo fixtures."""
import json, sqlite3
from pathlib import Path
from contextlib import closing
from .domain import *

class Store:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self.conn()) as db:
            ver=db.execute('pragma user_version').fetchone()[0]
            if ver not in (0,1,2):raise Invalid('数据库版本不兼容，已拒绝写入')
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS observations(n INTEGER PRIMARY KEY,id TEXT NOT NULL,version TEXT NOT NULL, instrument TEXT NOT NULL,kind TEXT NOT NULL,bday TEXT NOT NULL, available TEXT NOT NULL, first_seen TEXT NOT NULL, payload TEXT NOT NULL, UNIQUE(id,version));
            CREATE INDEX IF NOT EXISTS obs_scope ON observations(instrument,kind,bday,first_seen,available);
            CREATE TABLE IF NOT EXISTS attempts(n INTEGER PRIMARY KEY,instrument TEXT,kind TEXT,target TEXT,provider TEXT,mode TEXT,status TEXT,detail TEXT,at TEXT);
            CREATE INDEX IF NOT EXISTS attempts_scope ON attempts(instrument,kind,target,at);
            CREATE TABLE IF NOT EXISTS activations(n INTEGER PRIMARY KEY, id TEXT NOT NULL,version TEXT NOT NULL,at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS act_scope ON activations(id,at DESC,n DESC);
            INSERT INTO activations(id,version,at) SELECT id,version,first_seen FROM observations WHERE NOT EXISTS (SELECT 1 FROM activations LIMIT 1) ORDER BY n;
            PRAGMA user_version=2;
            """)
    def conn(self):
        c=sqlite3.connect(self.path,timeout=4);c.row_factory=sqlite3.Row;return c
    def apply(self, rows, attempts, at):
        with closing(self.conn()) as db,db:
            inserted=0
            for r in rows:
                added=db.execute('insert or ignore into observations(id,version,instrument,kind,bday,available,first_seen,payload) values(?,?,?,?,?,?,?,?)',
                    (r['id'],r['version'],r['instrument'],r['kind'],r['date'],r['available_at'],at,json.dumps(r,ensure_ascii=False))).rowcount
                inserted+=added
                if added or r['mode']=='network':
                    prev=db.execute('select version from activations where id=? order by at desc,n desc limit 1',(r['id'],)).fetchone()
                    if prev is None or prev[0]!=r['version']:
                        db.execute('insert into activations(id,version,at) values(?,?,?)',(r['id'],r['version'],at))
            for i,k,d,p,m,s,detail in attempts:
                db.execute('insert into attempts(instrument,kind,target,provider,mode,status,detail,at) values(?,?,?,?,?,?,?,?)',(i,k,d,p,m,s,detail,at))
            return dict(inserted=inserted,duplicates=len(rows)-inserted,received=len(rows),at=at)
    def ingest(self,body,at=None):
        obj(body); at=stamp(at or now())
        if body.get('authorized') is not True:raise Invalid('仅可导入有合法使用权的数据，须先确认')
        if type(body.get('schema_version',1)) is not int or body.get('schema_version',1)!=1:raise Invalid('不支持此文件版本')
        if set(body)-{'records','schema_version','authorized'}:raise Invalid('仅支持该版本的授权文件，不能覆盖来源模式')
        rr=body.get('records')
        if not isinstance(rr,list) or not 1<=len(rr)<=LIMIT:raise Invalid('每批须包含 1–500 条记录')
        rows=[]
        for n,r in enumerate(rr,1):
            try: rows.append(normalized(r,at,'user_file','local-import'))
            except Invalid as e: raise Invalid(f'第 {n} 条：{e}') from e
        groups=sorted({(x['instrument'],x['kind'],x['date']) for x in rows})
        return self.apply(rows,[(i,k,d,'local-import','user_file','available','已校验文件字段；来源真实性由导入者确认') for i,k,d in groups],at)
    def read(self,i,k,target=None,as_of=None,provider=None):
        query(i,k)
        if provider not in (None,'local-import','baostock','akshare','sse-calendar'):raise Invalid('未知来源')
        cutoff=clock(as_of) if as_of else now()
        if cutoff>now()+timedelta(seconds=3):raise Invalid('不能查询未来时刻')
        today=cutoff.astimezone(CST).date(); d=day(target) if target else today
        if d>today and k!='calendar':raise Invalid('查询日不得晚于可得时点')
        dt=d.isoformat();t=stamp(cutoff)
        with closing(self.conn()) as db:
            def select(kind, valid=False):
                sql="""with eligible as (
                   select o.id,o.version,o.payload,o.bday,o.available,o.first_seen,a.at as activated,
                     row_number() over(partition by o.id order by a.at desc,a.n desc) as rank
                   from observations o join activations a on o.id=a.id and o.version=a.version
                   where o.instrument=? and o.kind=? and o.bday<=? and o.first_seen<=? and o.available<=? and a.at<=?
                     and (? is null or json_extract(o.payload,'$.provider')=?)
                ) select payload,activated from eligible where rank=1 """
                if valid:sql+="and coalesce(json_extract(payload,'$.data.suspended'),0)=0 "
                sql+='order by bday desc,activated desc,available desc,first_seen desc,id limit '+('1' if valid else '101')
                return [dict(json.loads(r[0]),activated_at=r[1]) for r in db.execute(sql,(i,kind,dt,t,t,t,provider,provider))]
            history=select(k); last=history[0] if history else None
            a=db.execute('select provider,mode,status,detail,at,target from attempts where instrument=? and kind=? and target=? and at<=? and (? is null or provider=?) order by at desc,n desc limit 1',(i,k,dt,t,provider,provider)).fetchone()
            attempts=[dict(r) for r in db.execute('select provider,mode,status,detail,at,target from attempts where instrument=? and kind=? and at<=? and (? is null or provider=?) order by at desc,n desc limit 10',(i,k,t,provider,provider))]
            exact=[x for x in history if x['date']==dt]
            c=select('calendar') if k=='quote' else []
            is_closed=bool(c and c[0]['date']==dt and not c[0]['data']['is_open'])
            if a and a['status']!='available':s,detail=a['status'],a['detail']
            elif exact:
                if k=='quote' and exact[0]['data']['suspended']:s,detail='suspended','来源标记停牌；保留的前收盘价不是当天成交价'
                elif k=='calendar' and not exact[0]['data']['is_open']:s,detail='closed','来源交易日历标记休市'
                else:s,detail='available','查询日有已校验记录；不表示实时价格或全量公告'
            elif is_closed:s,detail='closed','已采集的交易日历标记该日休市'
            elif last:s,detail='stale','仅有更早业务日的记录；不代表查询日已更新或不存在公告'
            else:s,detail='unknown','未取得可核验记录，无法判断是否存在变化'
            latest_valid=(select(k,True) or [None])[0] if k=='quote' else last
            problems=[dict(r) for r in db.execute('''with recent as (select *,row_number() over(partition by provider order by at desc,n desc) rn from attempts where instrument=? and kind=? and target=? and at<=?) select provider,status,at,detail from recent where rn=1 and status in ('error','pending','unknown') order by provider''',(i,k,dt,t))]
            revisions=[json.loads(x[0]) for x in db.execute('''select payload from observations where id=? and bday<=? and available<=? and first_seen<=? order by first_seen desc,n desc limit 20''',(last['id'],dt,t,t))] if last else []
            return dict(instrument=i,kind=k,source_issues=problems,revisions=revisions,target=dt,as_of=t,status=s,label=STATES[s],detail=detail,latest=last,last_valid=latest_valid,latest_attempt=dict(a) if a else None,attempts=attempts,history=history[:100],truncated=len(history)>100)
    def instruments(self):
        with closing(self.conn()) as db:
            return [x[0] for x in db.execute('select instrument from observations union select instrument from attempts order by 1 limit 1000')]

