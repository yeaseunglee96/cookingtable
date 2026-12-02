"""Restore to a NEW dedicated DB and NEW directory only. No DROP/TRUNCATE/overwrite."""
import argparse,gzip,hashlib,io,json,os,pathlib,re,tarfile
import psycopg2
from psycopg2 import sql

def sha(b):return hashlib.sha256(b).hexdigest()
def tablebytes(q,table):
    b=io.StringIO();q.copy_expert(sql.SQL("COPY {} TO STDOUT WITH (FORMAT text)").format(sql.Identifier(*table.split('.'))).as_string(q),b);return b.getvalue().encode('utf-8')
def main():
    a=argparse.ArgumentParser();a.add_argument('--bundle',type=pathlib.Path,required=True);a.add_argument('--sha256',required=True);a.add_argument('--new-db',required=True);a.add_argument('--new-artifact-root',type=pathlib.Path,required=True);args=a.parse_args()
    if not re.fullmatch(r'robotable_service_restore_[a-z0-9_]{1,30}',args.new_db):raise ValueError('New dedicated restore DB prefix required')
    if os.environ.get('PGHOST','127.0.0.1')!='127.0.0.1':raise ValueError('Loopback required')
    if args.new_artifact_root.exists():raise ValueError('Refuse existing artifact directory')
    raw=args.bundle.read_bytes()
    if sha(raw)!=args.sha256:raise ValueError('Bundle SHA mismatch')
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as t:
        entries={}
        for item in t:
            p=pathlib.PurePosixPath(item.name)
            if not item.isfile() or p.is_absolute() or '..' in p.parts or item.name in entries or '\\' in item.name:raise ValueError('Unsafe archive entry')
            if item.size>33554432:raise ValueError('Entry too large')
            entries[item.name]=t.extractfile(item).read()
    m=json.loads(entries['manifest.json']);assert m['format']=='robotable.local-service-recovery.v1'
    for f,v in m['files'].items():
        if not re.fullmatch(r'artifacts/(?:inputs|published|staged)/[a-zA-Z0-9._-]+',f) or sha(entries[f])!=v['sha256'] or len(entries[f])!=v['bytes']:raise ValueError('Artifact hash/path mismatch')
    for v in m['tables'].values():
        if sha(gzip.decompress(entries[v['file']]))!=v['copy_sha256']:raise ValueError('COPY hash mismatch')
    for v in m['migrations']:
        if sha(entries[v['file']])!=v['sha256']:raise ValueError('Migration SHA mismatch')
    opts=dict(host='127.0.0.1',port=os.environ['PGPORT'],user=os.environ['PGUSER'],password=os.environ.get('PGPASSWORD',''))
    admin=psycopg2.connect(dbname='postgres',**opts);admin.autocommit=True
    with admin.cursor() as q:
        q.execute('SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname=%s)',(args.new_db,))
        if q.fetchone()[0]:raise ValueError('Refuse existing DB')
        q.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0 ENCODING 'UTF8'").format(sql.Identifier(args.new_db)))
    admin.close()
    db=psycopg2.connect(dbname=args.new_db,**opts)
    with db:
        with db.cursor() as q:
            q.execute("SET LOCAL timezone='UTC'")
            for v in m['migrations']:q.execute(entries[v['file']].decode())
            q.execute(entries['database/flyway-schema.sql'].decode());q.execute('SET CONSTRAINTS ALL DEFERRED')
            for table in m['copy_order']:
                v=m['tables'][table];data=gzip.decompress(entries[v['file']]).decode('utf-8')
                q.copy_expert(sql.SQL('COPY {} FROM STDIN WITH (FORMAT text)').format(sql.Identifier(*table.split('.'))).as_string(q),io.StringIO(data))
            for name,v in m['sequences'].items():q.execute('SELECT setval(%s::regclass,%s,%s)',(name,v['last_value'],v['is_called']))
            for table,v in m['tables'].items():
                q.execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(*table.split('.'))));assert q.fetchone()[0]==v['rows']
                assert sha(tablebytes(q,table))==v['copy_sha256'],table
    args.new_artifact_root.mkdir(parents=True,exist_ok=False)
    for d in ['inputs','published','staged','worker-private']:(args.new_artifact_root/d).mkdir()
    for f,v in m['files'].items():
        dest=args.new_artifact_root/pathlib.PurePosixPath(f).relative_to('artifacts')
        with dest.open('xb') as stream:stream.write(entries[f])
        assert sha(dest.read_bytes())==v['sha256']
    print(json.dumps({'restored_db':args.new_db,'tables_verified':len(m['tables']),'files_verified':len(m['files']),'bundle_sha256':args.sha256,'source_modified':False,'worker_jobs_started':0,'existing_db_overwritten':False},indent=2))
if __name__=='__main__':main()
