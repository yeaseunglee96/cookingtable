const assert = require('node:assert/strict');
const path = require('node:path');
const Module = require('node:module');
const crypto = require('node:crypto');
const app = path.resolve('apps/cooking_app');
const esbuild = require(path.join(app,'node_modules/esbuild'));
(async () => {
 const values = new Map(), requests = []; let lose = false;
 global.__fixture = {
  storage: {getItem:async k=>values.get(k)??null,setItem:async(k,v)=>values.set(k,v)},
  uuid:()=>crypto.randomUUID(),
  draft:r=>({steps:r.firstSteps.map(x=>({label:x.label,start_s:x.start,end_s:x.end})),postprocess_version:'fixture',record_id:r.id}),
  call:async (url,opts={})=>{
   assert.ok(/^\/(me|reads\/|reviews\/)/.test(url));
   const body=opts.body ? JSON.parse(opts.body):null;
   const res=await fetch('http://127.0.0.1:18975/api/app/v1'+url,{...opts,headers:{'Content-Type':'application/json','X-Owner-Id':'review-fixture'}});
   const data=await res.json(); requests.push({url,status:res.status,body,response:data});
   if(!res.ok){const err=new Error(`${res.status} ${JSON.stringify(data)}`);err.status=res.status;throw err;}
   if(lose && url.endsWith('/revisions')){lose=false;throw Error('접수 후 응답 유실 주입');}
   return data;
  }
 };
 const mocks={
 '@react-native-async-storage/async-storage':'export default globalThis.__fixture.storage',
 'expo-crypto':'export const randomUUID=()=>globalThis.__fixture.uuid()',
 'react-native':'export const Platform={OS:"web"}',
 './appsvc':'export const call=(...args)=>globalThis.__fixture.call(...args)',
 './readtrail':'export const draftBody=(...args)=>globalThis.__fixture.draft(...args)',
 './chunksource':'export const fileSource=()=>{throw Error("unused")}',
 './chunkcore':'export const hashSource=()=>{throw Error("unused")}',
 './reviewdecision':'export const sourceRecovery=()=>"ok"'
 };
 const built=await esbuild.build({entryPoints:[path.join(app,'src/lib/reviewqueue.ts')],bundle:true,platform:'node',format:'cjs',write:false,plugins:[{name:'fixture',setup(b){b.onResolve({filter:/.*/},a=>mocks[a.path]?{path:a.path,namespace:'mock'}:null);b.onLoad({filter:/.*/,namespace:'mock'},a=>({contents:mocks[a.path],loader:'js'}));}}]});
 const m=new Module(path.join(app,'qa-test.cjs'),module);m.filename=path.join(app,'qa-test.cjs');m.paths=module.paths;m._compile(built.outputFiles[0].text,m.filename);const q=m.exports;
 const first=[{label:'재료 손질',start:0,end:5},{label:'볶기',start:5,end:10}];
 const r={id:'review-fixture-record',readId:'00000000-0000-4000-8000-000000000580',origin:'read',duration:10,firstSteps:first,steps:first};
 await q.observeReview(r);
 const change=async(kind,after)=>{await q.recordReviewChange(r,r.steps,after,kind);r.steps=after;};
 await change('label_change',[{...r.steps[0],label:'양파 손질'},r.steps[1]]);
 await change('boundary_move',[{...r.steps[0],end:4},{...r.steps[1],start:4}]);
 await change('segment_move',[{...r.steps[0],start:0.5,end:4.5},{...r.steps[1],start:4.5}]);
 await change('delete',[r.steps[0]]);
 await q.completeReview(r); lose=true;
 await assert.rejects(q.flushReview(r),/응답 유실/);
 assert.equal(await q.flushReview(r),'sent');
 const rev=requests.filter(x=>x.url.endsWith('/revisions'));
 assert.equal(rev.length,2);assert.deepEqual(rev[0].body,rev[1].body);assert.equal(rev[0].response.review_revision_id,rev[1].response.review_revision_id);
 assert.deepEqual(rev[0].body.changes.map(x=>x.kind),['label_change','boundary_move','segment_move','delete']);
 const review=requests.find(x=>x.url.endsWith('/reviews')).response.review_id;
 const read=await global.__fixture.call(`/reviews/${review}`);
  assert.equal(read.revisions.length,1); assert.equal(read.events.filter(x=>x.kind==='corrected').length,1);
 assert.deepEqual(read.revisions[0].changes.map(x=>x.kind),['label_change','boundary_move','segment_move','delete']);
 await change('label_change',[{...r.steps[0],label:'양파 다지기'}]); await q.completeReview(r); assert.equal(await q.flushReview(r),'sent');
 const review2=requests.filter(x=>x.url.endsWith('/reviews'))[1].response.review_id;
 const read2=await global.__fixture.call(`/reviews/${review2}`);
 assert.equal(read2.previous_review_id,review); assert.equal(read2.revisions[0].parent_revision_id,read.revisions[0].review_revision_id);
 assert.equal(read2.events.filter(x=>x.kind==='corrected').length,1);
 console.log(JSON.stringify({status:'PASS',requests,read,read2},null,2));
})().catch(e=>{console.error(e.stack);process.exitCode=1});
