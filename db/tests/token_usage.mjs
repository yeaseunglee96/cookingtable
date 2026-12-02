import {readFile} from 'node:fs/promises';
import {PGlite} from '@electric-sql/pglite';
import assert from 'node:assert/strict';
const db=new PGlite();
try {
 await db.exec(await readFile(new URL('../schema.sql',import.meta.url),'utf8'));
 // Applying the migration twice must remain safe for restored databases.
 const migration=await readFile(new URL('../migrations/001_model_call_usage.sql',import.meta.url),'utf8');
 await db.exec(migration);await db.exec(migration);
 const insert=(id,attempt,status,outcome,input,cache,output)=>db.query(`INSERT INTO recipe_pilot.model_call_usage
 (id,experiment_key,condition_key,attempt_index,model_id,usage_source,usage_status,outcome,input_tokens,cached_input_tokens,output_tokens,source_path,payload_sha256,raw_usage_snapshot,metadata_snapshot)
 VALUES($1,'test','method',$2,'model','cli_receipt',$3,$4,$5,$6,$7,'fixture',repeat('a',64),'{}','{}')`,[id,attempt,status,outcome,input,cache,output]);
 await insert('failed',0,'measured','failed',100,30,10);
 await insert('valid',1,'measured','valid',200,100,20);
 let r=(await db.query('SELECT * FROM recipe_pilot.model_usage_by_round')).rows[0];
 assert.equal(Number(r.measured_total_tokens),330);assert.equal(Number(r.measured_cached_input_tokens),130);assert.equal(Number(r.unsuccessful_attempts),1);
 await insert('unknown',2,'unavailable','failed',null,null,null);
 r=(await db.query('SELECT * FROM recipe_pilot.model_usage_by_round')).rows[0];assert.equal(r.complete_total_tokens,null);assert.equal(Number(r.measured_total_tokens),330);
 await assert.rejects(()=>insert('bad-cache',3,'measured','valid',1,2,0));
 await assert.rejects(()=>db.exec("UPDATE recipe_pilot.model_call_usage SET input_tokens=1 WHERE id='valid'"),/append-only/);
 await assert.rejects(()=>db.exec("DELETE FROM recipe_pilot.model_call_usage WHERE id='valid'"),/append-only/);
 await db.exec(`INSERT INTO recipe_pilot.model_call_usage
 (id,experiment_key,condition_key,attempt_index,model_id,usage_source,usage_status,outcome,input_tokens,output_tokens,source_path,payload_sha256,raw_usage_snapshot,metadata_snapshot)
 VALUES('recovered','test','method',2,'model','provider_receipt','measured','failed',40,0,'events',repeat('b',64),'{}','{"supersedes_usage_id":"unknown"}');`);
 const effective=(await db.query('SELECT sum(measured_total_tokens) AS total,sum(unavailable_attempts) AS unknown FROM recipe_pilot.model_usage_by_round')).rows[0];
 assert.equal(Number(effective.total),370);assert.equal(Number(effective.unknown),0);
 console.log('passed: retries, cached subset, unavailable coverage, append-only, idempotent migration');
}finally{await db.close();}
