import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
const folder=path.dirname(fileURLToPath(import.meta.url));
let failed=false;
for(const name of ['review_database.mjs','review_binary.mjs','review_export.mjs','review_learning.mjs','render_review.mjs']) {
  const result=spawnSync(process.execPath,[path.join(folder,name)],{stdio:'inherit'});
  if(result.status!==0)failed=true;
}
if(failed)process.exitCode=1;
