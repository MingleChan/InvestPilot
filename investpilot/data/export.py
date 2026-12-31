"""Optional read-only DuckDB→Parquet analytical export. Never place exports in source packages."""
import argparse,json,os,tempfile
from pathlib import Path
from contextlib import closing
from .store import Store
from investpilot.paths import evidence_database as pathdb
def export(path,dst):
    import duckdb
    dst=Path(dst)
    if dst.exists():raise FileExistsError('目标已存在；不会覆盖')
    with closing(Store(path).conn()) as db,closing(duckdb.connect(':memory:')) as analytical:
        rows=db.execute('select id,version,instrument,kind,bday,available,first_seen,payload from observations order by n')
        analytical.execute('create table evidence(id varchar,version varchar,instrument varchar,kind varchar,business_date date,available_at timestamptz,first_seen_at timestamptz,evidence_json varchar)')
        while batch:=rows.fetchmany(500):analytical.executemany('insert into evidence values(?,?,?,?,?,?,?,?)',[tuple(x) for x in batch])
        with tempfile.TemporaryDirectory(dir=dst.parent) as d:
            tmp=Path(d)/'out.parquet';analytical.execute('copy evidence to ? (format parquet)',[str(tmp)])
            # Exclusive publication: refuse collisions with any preexisting user document.
            with tmp.open('rb') as src,dst.open('xb') as target:
                import shutil;shutil.copyfileobj(src,target)
        return analytical.execute('select count(*) from evidence').fetchone()[0]
if __name__=='__main__':
    parser=argparse.ArgumentParser(description='仅限授权的本地分析，不是再分发许可')
    parser.add_argument('output');args=parser.parse_args();print('导出本地证据版本：',export(pathdb(),args.output))

