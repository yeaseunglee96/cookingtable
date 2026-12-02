const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL,fileURLToPath}=require('node:url');
const recorded=require('../tools/dataset/path_support.cjs');
test('Windows receipt paths reach reorganized evidence without mutation',()=>{
 const old=path.join(recorded.root,'experiments/hs_v_ablation/summary.json');
 const input={path:old,notes:['preserve']};const output=recorded.rebase(input);
 assert.notEqual(output.path,input.path);assert.ok(fs.existsSync(output.path));assert.deepEqual(output.notes,input.notes);
});
test('file URI and pre-first-migration script aliases resolve',()=>{
 const uri=pathToFileURL(path.join(recorded.root,'experiments/recipe_schema_v1/schema.sql')).href;
 assert.ok(fs.existsSync(fileURLToPath(recorded.resolvePath(uri))));
 assert.ok(fs.existsSync(recorded.resolvePath('scripts/fixed_camera_pilot.py')));
});
test('external URLs and non-path text are unchanged',()=>{
 assert.equal(recorded.resolvePath('https://example.com/experiments/hs_v_ablation'), 'https://example.com/experiments/hs_v_ablation');
 assert.deepEqual(recorded.rebase({score:1,label:'마늘 볶기'}),{score:1,label:'마늘 볶기'});
});
