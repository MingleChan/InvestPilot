"""Validated, staged SQLite snapshots. Caller selects an exact file manifest."""
import hashlib
import json
import sqlite3
import tempfile
from pathlib import Path
from contextlib import closing

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ro(path):
    if not path.is_file() or path.is_symlink():raise ValueError('缺少普通数据库文件')
    c=sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;return c
def copy_snapshot(mode,src,dst,files,verify_db):
    if dst.exists():raise ValueError('目标目录已经存在，不覆盖')
    src=src.resolve();dst=dst.absolute()
    if src in dst.parents or not src.is_dir():raise ValueError('来源不存在，或目标在来源目录内')
    mf=None
    if mode=='restore':
        mf=json.loads((src/'backup.json').read_text(encoding='utf8'))
        if mf.get('version')!=1 or set(mf.get('files',{}))!=set(files):raise ValueError('备份清单不匹配')
    dst.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
        stage=Path(tmp)/'checked';stage.mkdir()
        for name,ver in files.items():
            f=src/name;t=stage/name
            if mf and mf['files'][name]!=digest(f):raise ValueError('摘要不一致：'+name)
            verify_db(f,ver)
            with closing(ro(f)) as a,closing(sqlite3.connect(t)) as b:a.backup(b)
            verify_db(t,ver)
        if mode=='backup':(stage/'backup.json').write_text(json.dumps({'version':1,'files':{k:digest(stage/k) for k in files}},indent=2),'utf8')
        if dst.exists():raise ValueError('目标目录刚刚被创建，不覆盖')
        stage.rename(dst)
