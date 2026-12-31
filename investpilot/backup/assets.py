"""Assets store integrity validation and compatible snapshot profile."""
from contextlib import closing
from pathlib import Path
import json
from .storage import ro
from investpilot.assets.ledger import Ledger,normalized,replay,key
from investpilot.assets.service import PROFILE
def verify(p,ver):
    with closing(ro(p)) as db:
        if db.execute('pragma integrity_check').fetchone()[0]!='ok' or db.execute('pragma user_version').fetchone()[0]!=ver:raise ValueError('数据库版本或完整性不匹配')
        if p.name=='assets-r2.sqlite3':
            allr=Ledger.read(db,with_cancel=True);ids={r['id'] for r in allr}
            for r in allr:normalized({k:v for k,v in r.items() if k not in ('id','recorded_at')})
            if not {r[0] for r in db.execute('select id from cancellations')}<=ids:raise ValueError('无对应流水的冲销')
            replay(Ledger.read(db));profile=db.execute('select body from profile where n=1').fetchone()
            if profile and not set(json.loads(profile[0]))<=PROFILE:raise ValueError('档案不兼容')
        else:
            for t in ('observations','attempts','activations'):db.execute('select 1 from '+t+' limit 1').fetchall()
            if db.execute('select 1 from activations a where not exists(select 1 from observations o where o.id=a.id and o.version=a.version) limit 1').fetchone():raise ValueError('数据证据版本缺失')
