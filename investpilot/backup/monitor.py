"""Monitor store integrity validation and compatible snapshot profile."""
from pathlib import Path
from contextlib import closing
import json
from .storage import ro
from investpilot.monitor.monitor import FILE,settings,watching,clock,LEVELS
from investpilot.data.domain import identity
def verify(p,v):
    with closing(ro(p)) as c:
        if c.execute('pragma user_version').fetchone()[0]!=1 or c.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('监控库版本或完整性异常')
        settings(json.loads(c.execute('select body from settings where n=1').fetchone()[0]))
        for r in c.execute('select * from watches'):
            if watching(json.loads(r['body']))['id']!=r['id']:raise ValueError('监控配置损坏')
        for e in c.execute('select * from events'):
            x=json.loads(e['body']);identity(x['instrument']);clock(x['created_at'])
            if x['id']!=e['id'] or x['level'] not in LEVELS or e['state'] not in ('unread','read','ignored','snoozed'):raise ValueError('事件记录异常')
        for r in c.execute('select * from runs'):
            x=json.loads(r['body']);clock(x['at'])
            if x['id']!=r['id']:raise ValueError('运行记录异常')
        if c.execute('select 1 from receipts r left join events e on e.id=r.event_id where e.id is null or r.channel<>\'local\'').fetchone():raise ValueError('回执异常')
