"""Strategies store integrity validation and compatible snapshot profile."""
import json
from pathlib import Path
from contextlib import closing
from .storage import ro
from investpilot.strategies.service import FILE,hashof,clock,request
def verify(p,v):
    with closing(ro(p)) as c:
        if c.execute('pragma user_version').fetchone()[0]!=1 or c.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('策略实验仓版本或完整性异常')
        for r in c.execute('select * from experiments'):
            x=json.loads(r['body']);clock(x['created_at'])
            if hashof(x)!=r['sha'] or hashof({k:v for k,v in x.items() if k!='id'})!=r['id'] or x['id']!=r['id'] or x['created_at']!=r['at'] or hashof(x['request'])!=x['digest'] or hashof(x['request']['dataset'])!=x['dataset_digest']:raise ValueError('实验完整性不匹配')
            request(x['request'])
