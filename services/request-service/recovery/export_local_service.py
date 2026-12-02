"""Explicit dedicated local-service export. Never reads label/research databases or credentials."""
import argparse,gzip,hashlib,io,json,os,pathlib,re,tarfile,datetime
import psycopg2
from psycopg2 import sql

def sha(b): return hashlib.sha256(b).hexdigest()
def canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),default=str).encode()
def connection():
    host=os.environ.get("PGHOST","127.0.0.1")
    if host!="127.0.0.1": raise ValueError("Loopback required")
    return psycopg2.connect(host=host,port=os.environ["PGPORT"],dbname=os.environ["PGDATABASE"],user=os.environ["PGUSER"],password=os.environ.get("PGPASSWORD",""))
def tablebytes(q,table):
    b=io.StringIO();q.copy_expert(sql.SQL("COPY {} TO STDOUT WITH (FORMAT text)").format(sql.Identifier(*table.split('.'))).as_string(q),b);return b.getvalue().encode('utf-8')
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--artifact-root",type=pathlib.Path,required=True);ap.add_argument("--output",type=pathlib.Path,required=True);a=ap.parse_args()
    if a.output.exists(): raise ValueError("Refuse overwrite")
    root=a.artifact_root.resolve(strict=True)
    if root.is_symlink() or root!=a.artifact_root.absolute(): raise ValueError("Real explicit artifact root required")
    db=connection();db.set_session(isolation_level='REPEATABLE READ',readonly=True)
    entries={};manifest={'format':'robotable.local-service-recovery.v1','created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'service_source':'7a7bc71bec43fa878410007411d852414da25734','scope':'Dedicated local service DB only; not label/research DB. No worker-private receipts,auth logs,credentials,PG datadir or model data.','tables':{},'files':{},'sequences':{},'migrations':[]}
    with db.cursor() as q:
        q.execute("SELECT current_database(),current_setting('server_version'),pg_postmaster_start_time()")
        name,version,start=q.fetchone()
        if not(name.startswith('task209_') or name.startswith('robotable_service_')): raise ValueError('Dedicated DB name required')
        q.execute("SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='recipe_pilot')")
        if q.fetchone()[0]:raise ValueError('Label/research namespace refused')
        q.execute("SELECT count(*) FROM robotable_service.request WHERE state IN ('queued','running','publishing')")
        if q.fetchone()[0]:raise ValueError('Active jobs: defer export')
        q.execute("SELECT count(*) FROM robotable_service.artifact WHERE state!='published'")
        if q.fetchone()[0]:raise ValueError('Unpublished artifact refs require explicit review')
        manifest.update(source_database=name,postgres_version=version,source_pg_started_at=start.isoformat())
        q.execute("SELECT schemaname,tablename FROM pg_tables WHERE schemaname='robotable_service' OR (schemaname='public' AND tablename='flyway_schema_history') ORDER BY 1,2")
        tables=['.'.join(x) for x in q.fetchall()];deps={t:set() for t in tables}
        q.execute("SELECT ns.nspname||'.'||rel.relname,tns.nspname||'.'||t.relname FROM pg_constraint c JOIN pg_class rel ON rel.oid=c.conrelid JOIN pg_namespace ns ON ns.oid=rel.relnamespace JOIN pg_class t ON t.oid=c.confrelid JOIN pg_namespace tns ON tns.oid=t.relnamespace WHERE c.contype='f' AND NOT c.condeferrable AND ns.nspname='robotable_service'")
        for child,parent in q.fetchall():
            if child!=parent:deps[child].add(parent)
        order=[]
        while len(order)<len(tables):
            ready=sorted(t for t in tables if t not in order and deps[t]<=set(order))
            if not ready:raise ValueError('Nondeferrable FK cycle requires explicit recovery review')
            order+=ready
        manifest['copy_order']=order
        for t in tables:
            raw=tablebytes(q,t)
            if re.search(rb'(?:[A-Za-z]:[\\/](?:Users|Program)|Bearer [A-Za-z0-9]|-----BEGIN .*PRIVATE KEY|GEMINI_API_KEY=)',raw):raise ValueError('Private content in export: '+t)
            q.execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(*t.split('.'))));count=q.fetchone()[0]
            f='database/'+t+'.copy.gz';entries[f]=gzip.compress(raw,mtime=0);manifest['tables'][t]={'rows':count,'copy_sha256':sha(raw),'file':f}
        q.execute("SELECT sequencename FROM pg_sequences WHERE schemaname='robotable_service' ORDER BY sequencename")
        for (seq,) in q.fetchall():
            q.execute(sql.SQL('SELECT last_value,is_called FROM {}').format(sql.Identifier('robotable_service',seq)));v,called=q.fetchone();manifest['sequences']['robotable_service.'+seq]={'last_value':v,'is_called':called}
        q.execute("SELECT a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,pg_get_expr(d.adbin,d.adrelid) FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum WHERE a.attrelid='public.flyway_schema_history'::regclass AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum")
        cols=[]
        for col,typ,nn,default in q.fetchall():cols.append(sql.Identifier(col).as_string(q)+' '+typ+(' DEFAULT '+default if default else '')+(' NOT NULL' if nn else ''))
        q.execute("SELECT conname,pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='public.flyway_schema_history'::regclass")
        for n,definition in q.fetchall():cols.append('CONSTRAINT '+sql.Identifier(n).as_string(q)+' '+definition)
        ddl='CREATE TABLE public.flyway_schema_history ('+', '.join(cols)+');\n'
        q.execute("SELECT indexdef FROM pg_indexes WHERE schemaname='public' AND tablename='flyway_schema_history' AND indexname NOT IN (SELECT conname FROM pg_constraint WHERE conrelid='public.flyway_schema_history'::regclass)")
        ddl+=';\n'.join(x[0] for x in q.fetchall())+';\n';entries['database/flyway-schema.sql']=ddl.encode()
        migrations=pathlib.Path(__file__).resolve().parents[1]/'src/main/resources/db/migration'
        for f in sorted(migrations.glob('V*.sql')):
            rel='migrations/'+f.name;entries[rel]=f.read_bytes();manifest['migrations'].append({'file':rel,'sha256':sha(entries[rel])})
        if len(manifest['migrations'])!=6:raise ValueError('Expected exactV1..V6')
        q.execute("SELECT id FROM robotable_service.media_input");input_ids={str(x[0]) for x in q.fetchall()}
        q.execute("SELECT id,sha256,size_bytes FROM robotable_service.artifact");artifacts={str(i):(h.strip(),n) for i,h,n in q.fetchall()}
        # Every stored input/published file retained, including expired evidence; no private worker dirs.
        for directory in ['inputs','published','staged']:
            base=root/directory
            if not base.is_dir() or base.is_symlink() or base.resolve()!=base:raise ValueError('Missing/aliased essential child')
            for f in sorted(base.iterdir()):
                if not f.is_file() or f.is_symlink() or f.resolve()!=f:raise ValueError('Unexpected artifact entry')
                rel='artifacts/'+directory+'/'+f.name;raw=f.read_bytes();entries[rel]=raw;manifest['files'][rel]={'bytes':len(raw),'sha256':sha(raw)}
        for aid,(h,n) in artifacts.items():
            v=manifest['files'].get('artifacts/published/'+aid)
            if v!={'bytes':n,'sha256':h}:raise ValueError('Published DB/file mismatch')
        for rel,meta in manifest['files'].items():
            f=root/pathlib.PurePosixPath(rel).relative_to('artifacts')
            if sha(f.read_bytes())!=meta['sha256']:raise ValueError('Concurrent artifact write')
        # Recheck all table bytes in a second transaction to detect writes across filesystem snapshot.
        db.commit();db.set_session(isolation_level='REPEATABLE READ',readonly=True)
        for table,meta in manifest['tables'].items():
            if sha(tablebytes(q,table))!=meta['copy_sha256']:raise ValueError('Concurrent DB write; export refused')
    entries['manifest.json']=json.dumps(manifest,ensure_ascii=False,indent=2).encode()
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with tarfile.open(a.output,'x:gz') as tar:
        for name,raw in entries.items():
            info=tarfile.TarInfo(name);info.size=len(raw);info.mode=0o600;info.mtime=0;tar.addfile(info,io.BytesIO(raw))
    print(json.dumps({'bundle':a.output.name,'bytes':a.output.stat().st_size,'sha256':sha(a.output.read_bytes()),'tables':len(manifest['tables']),'essential_files':len(manifest['files']),'rows':{k:v['rows'] for k,v in manifest['tables'].items()}},indent=2))
if __name__=='__main__': main()
