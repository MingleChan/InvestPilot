"""Funds store integrity validation and compatible snapshot profile."""
from pathlib import Path
from contextlib import closing
import json
from .storage import ro
from investpilot.funds.evidence import FILE,norm,hashof
def verify(p,v):
    with closing(ro(p)) as c:
        if c.execute('pragma user_version').fetchone()[0]!=1 or c.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('基金库版本或完整性异常')
        for row in c.execute('select * from evidence'):
            x=norm(json.loads(row['body']),row['seen'])
            if hashof(x)!=row['v'] or tuple(x[k] for k in ('instrument','kind','date','available_at','source_ref'))!=tuple(row[k] for k in ('i','k','d','a','ref')):
                raise ValueError('记录内容、版本或索引不一致')
