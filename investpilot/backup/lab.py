"""Lab store integrity validation and compatible snapshot profile."""
import json
from pathlib import Path
from contextlib import closing
from .storage import ro
from investpilot.lab.service import FILE,hashof,clock,identity
def verify(p,v):
    with closing(ro(p)) as c:
        if c.execute('pragma user_version').fetchone()[0]!=1 or c.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('研究报告仓版本或完整性异常')
        for r in c.execute('select * from reports'):
            x=json.loads(r['body']);identity(x['instrument']);clock(x['created_at']);clock(x['as_of'])
            if hashof(x)!=r['sha'] or x['id']!=r['id'] or hashof({k:v for k,v in x.items() if k!='id'})!=r['id'] or r['at']!=x['created_at']:raise ValueError('报告完整性异常')
            for e in x['evidence']:
                if hashof({k:v for k,v in e.items() if k!='id'})!=e['id'] or clock(e['available_at'])>clock(x['as_of']) or e['instrument']!=x['instrument']:raise ValueError('证据异常')
