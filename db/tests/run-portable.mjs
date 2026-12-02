import {spawnSync} from 'node:child_process';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const root=path.dirname(fileURLToPath(import.meta.url));
let failed=false;
for(const script of ['review_database.mjs','review_binary.mjs','review_export.mjs','evaluation.test.mjs','token_usage.mjs']){
 const args=script.endsWith('.test.mjs')?['--test',path.join(root,script)]:[path.join(root,script)];
 const result=spawnSync(process.execPath,args,{stdio:'inherit'});
 if(result.error){console.error(result.error.message);failed=true;}
 if(result.status!==0)failed=true;
}
if(failed)process.exitCode=1;
