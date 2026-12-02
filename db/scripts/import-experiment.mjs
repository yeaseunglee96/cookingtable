// Import a validated, sealed experiment snapshot into a NEW local PostgreSQL DB.
// The source is opened only after copying to an isolated temporary directory.
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {PGlite} from '@electric-sql/pglite';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const sourceArg=process.argv[2];
const target=process.argv[3]??'robotable_experiment_import';
if(!sourceArg)throw new Error('Usage: npm run db:import -- <experiment/database path> [new database name]');
if(!/^[a-z][a-z0-9_]{0,62}$/.test(target))throw new Error('Use a lowercase PostgreSQL database name.');
const source=path.resolve(sourceArg);
const schema=await fs.readFile(path.join(root,'schema.sql'),'utf8');
const schemaHash=createHash('sha256').update(schema).digest('hex');
const receipt=JSON.parse(await fs.readFile(path.join(source,'../database_result.json'),'utf8'));
if(receipt.status!=='passed'||receipt.schema_sha256!==schemaHash)throw new Error('Experiment must be validated against this exact schema.');
const tableNames=[...schema.matchAll(/^CREATE TABLE (\w+)/gm)].map(m=>m[1]);
const quoteId=s=>'"'+s.replaceAll('"','""')+'"';
const literal=value=>{
 if(value===null)return 'NULL';
 if(typeof value==='boolean')return value?'TRUE':'FALSE';
 const text=typeof value==='object'?JSON.stringify(value):String(value);
 return "'"+text.replaceAll("'","''")+"'";
};
function psql(database,sql){
 const result=spawnSync('docker',['compose','--project-directory',root,'-f',path.join(root,'compose.yaml'),
  'exec','-T','db','psql','-q','-A','-t','-U','robotable','-d',database,'-v','ON_ERROR_STOP=1'],
  {cwd:root,input:sql,encoding:'utf8',maxBuffer:64*1024*1024});
 if(result.error)throw result.error;
 if(result.status!==0)throw new Error(result.stderr);
 return result.stdout.trim();
}
if(psql('postgres',`SELECT 1 FROM pg_database WHERE datname=${literal(target)};`))throw new Error(`${target} already exists. Existing databases are never overwritten; choose a new name.`);
const temp=await fs.mkdtemp(path.join(os.tmpdir(),'robotable-import-'));
const datasets=[];
try{
 const snapshot=path.join(temp,'database');
 await fs.cp(source,snapshot,{recursive:true});
 const db=new PGlite(snapshot);
 try{
  await db.exec("BEGIN READ ONLY; SET LOCAL TIME ZONE 'UTC'; SET LOCAL DateStyle='ISO, YMD';");
  const actualTables=(await db.query("SELECT table_name FROM information_schema.tables WHERE table_schema='recipe_pilot' AND table_type='BASE TABLE' ORDER BY table_name")).rows.map(r=>r.table_name);
  if(actualTables.length!==tableNames.length||tableNames.some(t=>!actualTables.includes(t)))throw new Error('Source table inventory differs from shared schema.');
  for(const name of tableNames){
   const columns=(await db.query("SELECT column_name,data_type FROM information_schema.columns WHERE table_schema='recipe_pilot' AND table_name=$1 ORDER BY ordinal_position",[name])).rows;
   // Cast exact numerics and timestamps to text: JS Date would truncate microseconds.
   const select=columns.map(c=>['numeric','bigint','timestamp with time zone','timestamp without time zone','date'].includes(c.data_type)?`${quoteId(c.column_name)}::text AS ${quoteId(c.column_name)}`:quoteId(c.column_name)).join(',');
   const rows=(await db.query(`SELECT ${select} FROM recipe_pilot.${quoteId(name)}`)).rows;
   const fingerprint=(await db.query(`SELECT count(*)::int AS n,md5(COALESCE(string_agg(md5(row_to_json(t)::text),'' ORDER BY md5(row_to_json(t)::text)),'')) AS digest FROM recipe_pilot.${quoteId(name)} t`)).rows[0];
   if(receipt.counts[name]!==undefined&&receipt.counts[name]!==rows.length)throw new Error(`Recorded source count differs: ${name}`);
   datasets.push({name,columns:columns.map(c=>c.column_name),rows,fingerprint});
  }
  await db.exec('ROLLBACK');
 }finally{await db.close();}
}finally{
 const checked=path.resolve(temp);
 if(path.dirname(checked)!==path.resolve(os.tmpdir())||!path.basename(checked).startsWith('robotable-import-'))throw new Error('Unsafe snapshot cleanup path');
 await fs.rm(checked,{recursive:true,force:true});
}
// Restore complete sealed history. Ordinary insert triggers reject additions to
// sealed runs/sets, so suspend them locally in this isolated restore transaction.
// CHECK/UNIQUE constraints still execute; all foreign keys are checked below.
const statements=[`-- Validated experiment snapshot. Source schema SHA256: ${schemaHash}\n`,schema,
 "BEGIN; SET LOCAL standard_conforming_strings=on; SET LOCAL TIME ZONE 'UTC'; SET LOCAL session_replication_role=replica;"];
for(const table of datasets){
 for(let offset=0;offset<table.rows.length;offset+=200){
  const values=table.rows.slice(offset,offset+200).map(row=>'('+table.columns.map(c=>literal(row[c])).join(',')+')').join(',\n');
  statements.push(`INSERT INTO recipe_pilot.${quoteId(table.name)} (${table.columns.map(quoteId).join(',')}) VALUES\n${values};`);
 }
}
statements.push(`SET LOCAL session_replication_role=origin;
DO $foreign_key_check$
DECLARE fk record; nonnull text; joins text; orphan boolean;
BEGIN
 FOR fk IN SELECT c.conname,c.conrelid,c.confrelid,c.conkey,c.confkey FROM pg_constraint c
 JOIN pg_namespace n ON n.oid=c.connamespace WHERE n.nspname='recipe_pilot' AND c.contype='f' LOOP
  SELECT string_agg(format('c.%I IS NOT NULL',ca.attname),' AND ' ORDER BY k.ordinality),
    string_agg(format('p.%I = c.%I',pa.attname,ca.attname),' AND ' ORDER BY k.ordinality)
  INTO nonnull,joins
  FROM unnest(fk.conkey,fk.confkey) WITH ORDINALITY AS k(child_key,parent_key,ordinality)
  JOIN pg_attribute ca ON ca.attrelid=fk.conrelid AND ca.attnum=k.child_key
  JOIN pg_attribute pa ON pa.attrelid=fk.confrelid AND pa.attnum=k.parent_key;
  EXECUTE format('SELECT EXISTS(SELECT 1 FROM %s c WHERE %s AND NOT EXISTS(SELECT 1 FROM %s p WHERE %s))',fk.conrelid::regclass,nonnull,fk.confrelid::regclass,joins) INTO orphan;
  IF orphan THEN RAISE EXCEPTION 'Imported data violates foreign key %',fk.conname; END IF;
 END LOOP;
END $foreign_key_check$;
COMMIT;`);
const stamp=new Date().toISOString().replace(/[:.]/g,'-');
const backup=path.join(root,'backups',`${target}-source-${stamp}.sql`);
await fs.mkdir(path.dirname(backup),{recursive:true});
const importSql=statements.join('\n');
await fs.writeFile(backup,importSql,{flag:'wx'});
psql('postgres',`CREATE DATABASE ${quoteId(target)} OWNER robotable;`);
psql(target,importSql);
const union=datasets.map(t=>`SELECT ${literal(t.name)} AS name,count(*)::int AS n,md5(COALESCE(string_agg(md5(row_to_json(t)::text),'' ORDER BY md5(row_to_json(t)::text)),'')) AS digest FROM recipe_pilot.${quoteId(t.name)} t`).join(' UNION ALL ');
const imported=JSON.parse(psql(target,`SET TIME ZONE 'UTC'; SELECT jsonb_object_agg(name,jsonb_build_object('n',n,'digest',digest)) FROM (${union}) checks;`));
for(const table of datasets){
 if(imported[table.name].n!==table.fingerprint.n||imported[table.name].digest!==table.fingerprint.digest)throw new Error(`Source/target content mismatch: ${table.name}`);
}
const result={status:'passed',checked_at_utc:new Date().toISOString(),target_database:target,source_experiment:path.basename(path.dirname(source)),
 schema_sha256:schemaHash,original_source_modified:false,table_count:datasets.length,
 all_counts_and_content_digests_match:true,all_foreign_keys_checked:true,
 counts:Object.fromEntries(datasets.map(t=>[t.name,t.rows.length])),
 limitations:['Video/frame file URIs remain original local paths; media binaries are not stored in these tables.','This is model-generated proposal data, with no human acceptance or training export.']};
await fs.writeFile(path.join(root,'docs',`${target}-import.json`),JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify(result,null,2));
