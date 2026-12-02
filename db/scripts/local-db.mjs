import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {randomBytes} from 'node:crypto';
import {spawnSync} from 'node:child_process';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const action=process.argv[2];
const allowed=['init','up','down','seed','check','queries','backup'];
if(!allowed.includes(action))throw new Error(`Choose one of: ${allowed.join(', ')}`);
const database=process.argv[3]??(['seed','queries'].includes(action)?'robotable_demo':'robotable_research');
if(!/^[a-z][a-z0-9_]{0,62}$/.test(database))throw new Error('Use a lowercase PostgreSQL database name.');
if(process.argv[3]&&!['check','backup'].includes(action))throw new Error('A database argument is supported only for check and backup. Seed always targets the synthetic demo database.');
const compose=['compose','--project-directory',root,'-f',path.join(root,'compose.yaml')];
async function init(){
 try {
  await fs.writeFile(path.join(root,'.env'),`# Private local development settings\nPOSTGRES_PASSWORD=${randomBytes(24).toString('hex')}\nPOSTGRES_PORT=15432\nPOSTGRES_IMAGE=postgres:18\nADMINER_PORT=18080\nADMINER_IMAGE=adminer:6.1.1\n`,{flag:'wx',mode:0o600});
  console.log('Created db/.env with a random password. Existing Docker volumes keep their original credentials.');
 }catch(error){if(error.code!=='EEXIST')throw error;console.log('Existing db/.env preserved.');}
}
function docker(args,input,capture=false){
 const result=spawnSync('docker',[...compose,...args],{cwd:root,input,encoding:'utf8',maxBuffer:64*1024*1024,stdio:capture||input!==undefined?['pipe','pipe','pipe']:'inherit'});
 if(result.error)throw new Error(`Docker could not start: ${result.error.message}. Install/start Docker Desktop with Linux containers.`);
 if(result.status!==0){if(result.stderr)process.stderr.write(result.stderr);throw new Error(`Docker command failed (${result.status}). Check Docker Desktop is running and this project's container is ready.`);}
 if(!capture && result.stdout)process.stdout.write(result.stdout);
 return result.stdout;
}
const psql=['exec','-T','db','psql','-U','robotable','-d',database,'-v','ON_ERROR_STOP=1'];
try{
 if(action==='init')await init();
 else if(action==='up'){
  await init();
  docker(['config','--quiet']);
  docker(['up','-d','--wait','--wait-timeout','180']);
  const envText=await fs.readFile(path.join(root,'.env'),'utf8');
  const webPort=process.env.ADMINER_PORT??envText.match(/^ADMINER_PORT=(\d+)\s*$/m)?.[1]??'18080';
  console.log(`Local PostgreSQL and Adminer started. Browser: http://127.0.0.1:${webPort}/?pgsql=db&username=robotable&db=robotable_research&ns=recipe_pilot`);
  console.log('For a new volume, restore research data with: python tools/handoff/handoff.py restore-db (repository root). The schema-only demo DB is robotable_demo.');
  console.log('Log in with your local db/.env POSTGRES_PASSWORD. PostgreSQL port 15432 is for database clients.');
 }else if(action==='down'){
  docker(['down']);
  console.log('Project containers stopped; PostgreSQL data volume preserved.');
 }else if(action==='seed'){
  docker(psql,await fs.readFile(path.join(root,'seed_example.sql'),'utf8'));
  console.log('Synthetic fixture inserted. Repeating the seed fails on duplicate IDs; it does not reset existing data.');
 }else if(action==='queries'){
  docker(psql,await fs.readFile(path.join(root,'queries.sql'),'utf8'));
 }else if(action==='check'){
  docker(psql,`DO $$ DECLARE n integer; v integer; expected_n integer; expected_v integer; BEGIN
   SELECT count(*) INTO n FROM information_schema.tables WHERE table_schema='recipe_pilot' AND table_type='BASE TABLE';
   SELECT count(*) INTO v FROM information_schema.views WHERE table_schema='recipe_pilot';
   expected_n := CASE WHEN to_regclass('recipe_pilot.model_call_usage') IS NULL THEN 29 ELSE 30 END;
   expected_v := CASE WHEN to_regclass('recipe_pilot.model_call_usage') IS NULL THEN 2 ELSE 3 END;
   IF n<>expected_n OR v<>expected_v THEN RAISE EXCEPTION 'Expected % tables and % views, got % and %',expected_n,expected_v,n,v; END IF;
  END $$;
  SELECT version();
  SELECT count(*) AS base_tables FROM information_schema.tables WHERE table_schema='recipe_pilot' AND table_type='BASE TABLE';
  SELECT count(*) AS views FROM information_schema.views WHERE table_schema='recipe_pilot';
  SELECT id,is_fixture,dataset_split FROM recipe_pilot.video ORDER BY id;
  `);
 }else if(action==='backup'){
  const dump=docker(['exec','-T','db','pg_dump','-U','robotable','-d',database,'--schema=recipe_pilot','--no-owner','--no-privileges','--format=plain'],undefined,true);
  const target=path.join(root,'backups',`${database}-${new Date().toISOString().replace(/[:.]/g,'-')}.sql`);
  await fs.mkdir(path.dirname(target),{recursive:true});
  await fs.writeFile(target,dump,{flag:'wx'});
  console.log(`Logical SQL backup saved: ${target}`);
 }
}catch(error){console.error(error.message);process.exitCode=1;}
