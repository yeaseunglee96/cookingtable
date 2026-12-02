const { test } = require('node:test');
const assert = require('node:assert/strict');
const esbuild = require('esbuild');
const Module = require('node:module');
const path = require('node:path');
async function harness() {
 const storage = new Map(), events = [], calls = [], byClient = new Map(), drafts = new Map();
 let seq = 0, owner = 'owner', loseKind = '';
 global.__repeatMock = {
  storage: { getItem: async k => storage.get(k) ?? null, setItem: async (k,v) => storage.set(k,v) },
  uuid: () => `id-${++seq}`,
  call: async (url, opts={}) => {
   const body = opts.body ? JSON.parse(opts.body) : null; calls.push({url,body});
   if (url === '/me') return {user_id:owner};
   if (url.endsWith('/draft')) return opts.method === 'POST' ? {} : {steps:drafts.get(url.split('/')[2])};
   if (url.endsWith('/reviews')) return {review_id:'review-1'};
   if (url.endsWith('/events')) {
    let event=byClient.get(body.client_event_id);
    if (!event) { event={event_id:`event-${++seq}`,kind:body.kind,payload:{...body}}; byClient.set(body.client_event_id,event); events.push(event); }
    if (loseKind===body.kind) { loseKind=''; throw Error('response lost'); }
    return {event_id:event.event_id};
   }
   if (url === '/reviews/review-1') return {events};
   throw Error(`unexpected ${url}`);
  }
 };
 const mocks={ '@react-native-async-storage/async-storage':'export default globalThis.__repeatMock.storage', 'expo-crypto':'export const randomUUID=()=>globalThis.__repeatMock.uuid()', 'react-native':'export const Platform={OS:"web"}', './appsvc':'export const call=(...a)=>globalThis.__repeatMock.call(...a)', './readtrail':'export const draftBody=()=>({})', './chunksource':'export const fileSource=()=>{}', './chunkcore':'export const hashSource=()=>{}', './reviewdecision':'export const sourceRecovery=()=>"ok"' };
 const built=await esbuild.build({entryPoints:[path.resolve('src/lib/reviewqueue.ts')],bundle:true,platform:'node',format:'cjs',write:false,plugins:[{name:'mock',setup(b){b.onResolve({filter:/.*/},a=>mocks[a.path]?{path:a.path,namespace:'mock'}:null);b.onLoad({filter:/.*/,namespace:'mock'},a=>({contents:mocks[a.path],loader:'js'}));}}]});
 const mod=new Module(path.resolve('repeat-test.cjs'),module); mod.filename=path.resolve('repeat-test.cjs');mod.paths=module.paths;mod._compile(built.outputFiles[0].text,mod.filename);
 const step={label:'원본',start:0,end:10}, r={id:'r',readId:'original',origin:'read',duration:10,steps:[step],firstSteps:[step]};
 await mod.exports.observeReview(r); await mod.exports.addReviewFeedback(r,{problem_seconds:[],comment:'처음 요청',relabel:true}); await mod.exports.flushReview(r);
 function result(request,label) { const read=`read-${++seq}`,event={event_id:`result-${++seq}`,kind:'relabel_result',payload:{reference_event_id:request.event_id,result_read_id:read,video_match:'unverified'}}; drafts.set(read,[{label,start_s:0,end_s:10}]); events.push(event);return event; }
 return {api:mod.exports,r,events,calls,result,owner:v=>owner=v,lose:k=>loseKind=k};
}
test('결과별 답변과 두 번의 재요청을 연결하고 이전 결과를 보존한다',async()=>{
 const h=await harness(), first=h.events.find(x=>x.kind==='relabel_requested'), one=h.result(first,'결과 1');
 assert.equal((await h.api.reviewFollowup(h.r)).state,'ready');
 await h.api.sendFollowup(h.r,one.event_id,'dissatisfied');
 assert.equal(h.events.filter(x=>x.kind==='relabel_requested').length,1);
 await h.api.requestRepeatRelabel(h.r,one.event_id,'구간을 다시 나눠 주세요');
 let status=await h.api.reviewFollowup(h.r); assert.equal(status.state,'waiting'); assert.equal(status.results[0].steps[0].label,'결과 1');
 const req2=h.events.filter(x=>x.kind==='relabel_requested').at(-1), feedback=h.events.find(x=>x.event_id===req2.payload.reference_event_id);
 assert.equal(feedback.payload.reference_event_id,one.event_id);
 const two=h.result(req2,'결과 2'); status=await h.api.reviewFollowup(h.r); assert.equal(status.currentResultEventId,two.event_id); assert.equal(status.results.length,2);
 await h.api.sendFollowup(h.r,two.event_id,'dissatisfied'); await h.api.requestRepeatRelabel(h.r,two.event_id,'이름을 고쳐 주세요');
 assert.equal((await h.api.reviewFollowup(h.r)).state,'waiting');
 const req3=h.events.filter(x=>x.kind==='relabel_requested').at(-1), three=h.result(req3,'결과 3');
 status=await h.api.reviewFollowup(h.r); assert.equal(status.currentResultEventId,three.event_id); assert.deepEqual(status.results.map(x=>x.steps[0].label),['결과 1','결과 2','결과 3']); assert.equal(h.r.steps[0].label,'원본');
});
test('응답 유실은 동일 ID 재시도하고 다른 계정에서는 전송하지 않는다',async()=>{
 const h=await harness(), one=h.result(h.events.find(x=>x.kind==='relabel_requested'),'결과');
 h.lose('relabel_requested'); await assert.rejects(h.api.requestRepeatRelabel(h.r,one.event_id,'다시')); let status=await h.api.reviewFollowup(h.r); assert.equal(status.state,'waiting'); assert.equal(status.pendingSend.comment,'다시');
 h.owner('other'); const count=h.calls.length; await assert.rejects(h.api.requestRepeatRelabel(h.r,one.event_id,'다시')); assert.deepEqual(h.calls.slice(count).map(x=>x.url),['/me']); assert.equal(await h.api.reviewFollowup(h.r),null);
 h.owner('owner'); await h.api.requestRepeatRelabel(h.r,one.event_id,'다시'); const sent=h.calls.filter(x=>x.body?.kind==='relabel_requested'); assert.deepEqual(sent.at(-1).body,sent.at(-2).body); assert.equal(h.events.filter(x=>x.kind==='relabel_requested').length,2); assert.equal((await h.api.reviewFollowup(h.r)).state,'waiting');
});

test('완료 후 최초 재요청은 새 검수를 이전 검수에 연결한다',async()=>{
 const h=await harness(); await h.api.completeReview(h.r); await h.api.flushReview(h.r);
 await h.api.addReviewFeedback(h.r,{problem_seconds:[],comment:'완료 뒤 다시 요청',relabel:true});
 assert.equal(await h.api.flushReview(h.r),'sent');
 const reviews=h.calls.filter(x=>x.url.endsWith('/reviews')); assert.equal(reviews.at(-1).body.previous_review_id,'review-1');
 assert.equal(h.events.filter(x=>x.kind==='relabel_requested').length,2);
});
