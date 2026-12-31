"""Research store integrity validation and compatible snapshot profile."""
from pathlib import Path
from contextlib import closing
import json,sys
from .storage import ro
from investpilot.data.domain import hashof,clock
from investpilot.research.evidence import stock
RESEARCH_FILE='research-r3.sqlite3'
def verify(p,ver):
    with closing(ro(p)) as db:
        if db.execute('pragma user_version').fetchone()[0]!=1 or db.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('股票研究数据库版本或完整性异常')
        for r in db.execute('select * from evidence'):
            v=json.loads(r['body']);stock(r['i']);clock(r['seen'])
            if hashof(v)!=r['version'] or v['date']!=r['d'] or clock(v['available_at'])!=clock(r['a']) or clock(r['a'])>clock(r['seen']):raise ValueError('股票研究源记录指纹或时点失配')
        for r in db.execute('select * from notes'):
            stock(r['i']);clock(r['at']);n=json.loads(r['body'])
            if set(n)!={'thesis','watch','exit'} or any(not isinstance(v,str) or len(v)>2000 for v in n.values()):raise ValueError('研究笔记异常')
        for r in db.execute('select * from valuations'):
            v=json.loads(r['body']);stock(r['i']);clock(r['at'])
            digest=hashof(dict(instrument=r['i'],method=v['method'],scenarios=v['requested_scenarios'],input_versions=[(f['key'],f['version']) for f in v['inputs']],profile_version=v['profile_version'],engine='v1'))
            if digest!=r['version'] or digest!=v['version'] or v['created_at']!=r['at']:raise ValueError('股票研究估值快照不完整')
