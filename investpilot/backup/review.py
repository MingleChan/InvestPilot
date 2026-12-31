"""Review store integrity validation and compatible snapshot profile."""
import json,sys
from pathlib import Path
from contextlib import closing
from .storage import ro
from investpilot.review.service import FILE,hashof,clock,journal_record
def verify(p,v):
    with closing(ro(p)) as c:
        if c.execute('pragma user_version').fetchone()[0]!=1 or c.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('复盘数据库版本或完整性异常')
        for r in c.execute('select * from records'):
            x=json.loads(r['body']);clock(x['created_at'])
            if r['kind'] not in ('journal','review','health') or hashof(x)!=r['sha'] or x['id']!=r['id'] or hashof({k:v for k,v in x.items() if k!='id'})!=r['id'] or x['created_at']!=r['at']:raise ValueError('复盘记录完整性异常')
            if r['kind']=='journal':
                journal_record(x['record'])
                if x.get('previous_id') and not c.execute('select 1 from records where id=? and kind=\'journal\'',(x['previous_id'],)).fetchone():raise ValueError('缺少原始修订')
        if c.execute("select 1 from sqlite_master where type='table' and name='weekly'").fetchone():
            if c.execute("select 1 from weekly w left join records r on w.report_id=r.id where r.id is null or r.kind<>'health' limit 1").fetchone():raise ValueError('周快照索引异常')
