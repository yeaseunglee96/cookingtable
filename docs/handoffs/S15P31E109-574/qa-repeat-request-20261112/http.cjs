const assert=require('node:assert/strict'),path=require('node:path'),Module=require('node:module'),crypto=require('node:crypto');
const app=path.resolve('apps/cooking_app'),esbuild=require(path.join(app,'node_modules/esbuild'));
(async()=>{
 const values=new Map(),requests=[];let owner='review-fixture',lose='';
 global.__fixture={storage:{getItem:async k=>values.get(k)??null,setItem:async(k,v)=>values.set(k,v)},uuid:()=>crypto.randomUUID(),draft:r=>({steps:r.firstSteps.map(x=>({label:x.label,start_s:x.start,end_s:x.end})),postprocess_version:'fixture',record_id:r.id}),call:async(url,opts={})=>{
  const body=opts.body?JSON.parse(opts.body):null,res=await fetch('http://127.0.0.1:18975/api/app/v1'+url,{...opts,headers:{'Content-Type':'application/json','X-Owner-Id':owner}}),data=await res.json();requests.push({url,status:res.status,body,response:data});
  if(!res.ok){const e=Error(`${res.status} ${JSON.stringify(data)}`);e.status=res.status;throw e;} if(body?.kind===lose){lose='';throw Error('접수 후 응답 유실');}return data;
 }};
 const mocks={'@react-native-async-storage/async-storage':'export default globalThis.__fixture.storage','expo-crypto':'export const randomUUID=()=>globalThis.__fixture.uuid()','react-native':'export const Platform={OS:"web"}','./appsvc':'export const call=(...a)=>globalThis.__fixture.call(...a)','./readtrail':'export const draftBody=(...a)=>globalThis.__fixture.draft(...a)','./chunksource':'export const fileSource=()=>{}','./chunkcore':'export const hashSource=()=>{}','./reviewdecision':'export const sourceRecovery=()=>"ok"'};
 const built=await esbuild.build({entryPoints:[path.join(app,'src/lib/reviewqueue.ts')],bundle:true,platform:'node',format:'cjs',write:false,plugins:[{name:'fixture',setup(b){b.onResolve({filter:/.*/},a=>mocks[a.path]?{path:a.path,namespace:'mock'}:null);b.onLoad({filter:/.*/,namespace:'mock'},a=>({contents:mocks[a.path],loader:'js'}));}}]});
 const m=new Module(path.join(app,'qa-repeat.cjs'),module);m.filename=path.join(app,'qa-repeat.cjs');m.paths=module.paths;m._compile(built.outputFiles[0].text,m.filename);const q=m.exports;
 const steps=[{label:'재료 손질',start:0,end:5},{label:'볶기',start:5,end:10}],r={id:'review-fixture-record',readId:'00000000-0000-4000-8000-000000000573',origin:'read',duration:10,firstSteps:steps,steps};
 await q.observeReview(r);await q.addReviewFeedback(r,{problem_seconds:[],comment:'처음 다시 나누기',relabel:true});assert.equal(await q.flushReview(r),'sent');
 const review=requests.find(x=>x.url.endsWith('/reviews')).response.review_id;
 async function result(request,read){return global.__fixture.call(`/reviews/${review}/events`,{method:'POST',body:JSON.stringify({client_event_id:crypto.randomUUID(),kind:'relabel_result',reference_event_id:request,result_read_id:read})});}
 async function server(){return global.__fixture.call(`/reviews/${review}`);}
 let data=await server(),req=data.events.find(x=>x.kind==='relabel_requested'),one=await result(req.event_id,'00000000-0000-4000-8000-000000000582');
 assert.equal((await q.reviewFollowup(r)).currentResultEventId,one.event_id);await q.sendFollowup(r,one.event_id,'dissatisfied');assert.equal((await server()).events.filter(x=>x.kind==='relabel_requested').length,1);
 lose='relabel_requested';await assert.rejects(q.requestRepeatRelabel(r,one.event_id,'첫 번째 수정 이유'));assert.equal((await q.reviewFollowup(r)).state,'waiting');
 owner='review-other';await assert.rejects(q.requestRepeatRelabel(r,one.event_id,'첫 번째 수정 이유'));assert.equal(await q.reviewFollowup(r),null);owner='review-fixture';await q.requestRepeatRelabel(r,one.event_id,'첫 번째 수정 이유');
 let sends=requests.filter(x=>x.body?.kind==='relabel_requested');assert.deepEqual(sends.at(-1).body,sends.at(-2).body);assert.equal(sends.at(-2).status,201);assert.equal(sends.at(-1).status,200);assert.equal((await q.reviewFollowup(r)).state,'waiting');
 data=await server();req=data.events.filter(x=>x.kind==='relabel_requested').at(-1);const two=await result(req.event_id,'00000000-0000-4000-8000-000000000584');let state=await q.reviewFollowup(r);assert.equal(state.currentResultEventId,two.event_id);assert.equal(state.results.length,2);
 await q.sendFollowup(r,two.event_id,'dissatisfied');await q.requestRepeatRelabel(r,two.event_id,'두 번째 수정 이유');assert.equal((await q.reviewFollowup(r)).state,'waiting');data=await server();req=data.events.filter(x=>x.kind==='relabel_requested').at(-1);const three=await result(req.event_id,'00000000-0000-4000-8000-000000000585');state=await q.reviewFollowup(r);assert.equal(state.currentResultEventId,three.event_id);assert.equal(state.results.length,3);assert.deepEqual(r.steps,steps);data=await server();assert.equal(data.events.filter(x=>x.kind==='relabel_result').every(x=>x.payload.video_match==='unverified'),true);
 console.log(JSON.stringify({status:'PASS',requests,events:data.events},null,2));
})().catch(e=>{console.error(e.stack);process.exitCode=1});
