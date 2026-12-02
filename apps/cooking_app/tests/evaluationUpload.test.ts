import { test } from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";
import Module from "node:module";
import path from "node:path";
const G=globalThis as any;
async function harness() {
 const mocks:Record<string,string>={
  "@react-native-async-storage/async-storage":`export default {getAllKeys:async()=>[...globalThis.__evStore.keys()],getItem:async k=>globalThis.__evStore.get(k)||null,setItem:async(k,v)=>{if(globalThis.__evSetHook)await globalThis.__evSetHook(k,v);globalThis.__evStore.set(k,v)},removeItem:async k=>globalThis.__evStore.delete(k)}`,
  "./appsvc":'export const registerVideo=async()=>{}',
  "react-native":'export const Platform={OS:"web"}',
  "./auth":'export const accessToken=async()=>globalThis.__tokenHook ? globalThis.__tokenHook() : globalThis.__evToken; export const renewAfter401=async()=>null',
  "./authcore":'export async function retryAfter401(r){return {res:r}}',
  // S15P31E109-783: upload.ts also starts the 27B recipe analysis; its transport loads native notification modules this stand-in cannot
  "./analysisTransport":'export const analysisPointers={getItem:async()=>null,setItem:async()=>{}};export const requestApi=()=>({})',
  "./chunksource":'export const fileSource=async()=>({size:2,read:async()=>new Uint8Array([1,2])})',
  // S15P31E109-882: upload.ts and uploadfail.ts also name limitIssues / fmtBytes / issueText / limitLine / span; this stand-in answers them with nothing
  "./limits":'export const LIMITS={};export const problems=()=>[];export const applyCaps=()=>true;export const limitIssues=()=>[];export const fmtBytes=()=>"";export const issueText=()=>"";export const limitLine=()=>"";export const span=()=>""',
  "./chunkhttp":`export function httpTransport(call){return {create:async()=>{let r=await call('/v1/uploads',{method:'POST'});let j=await r.json();return {id:j.upload_id,chunk:2,parts:[]}},status:async()=>[],put:async(id)=>{await call('/v1/uploads/'+id+'/parts/0',{method:'PUT'});globalThis.__evOrder.push('bytes')},finalize:async(id)=>({input_ref:'media:'+id})}}`,
  "./chunkcore":`export async function uploadResumable(src,t){let x=await t.create(2,'sha');await t.put(x.id,0,new Uint8Array([1,2]),'sha');return {id:x.id,result:await t.finalize(x.id)}}`,
 };
 const built=await build({entryPoints:[path.resolve('src/lib/upload.ts')],bundle:true,platform:'node',format:'cjs',write:false,plugins:[{name:'mock',setup(b){b.onResolve({filter:/.*/},a=>mocks[a.path]?{path:a.path,namespace:'mock'}:null);b.onLoad({filter:/.*/,namespace:'mock'},a=>({contents:mocks[a.path],loader:'js'}));}}]});
 const mod=new Module(path.resolve('test-evaluation.cjs'),module) as NodeModule & {_compile:(s:string,p:string)=>void};mod.filename=path.resolve('test-evaluation.cjs');mod._compile(built.outputFiles[0].text,mod.filename);return mod.exports as typeof import('../src/lib/upload');
}
const rec={id:'rec',dish:'요리',date:'2026-11-12',duration:120,mark:true,mime:'video/mp4',bytes:2} as any;
function setup(owner='owner-a') {G.__evStore=new Map();G.__evSetHook=null;G.__tokenHook=null;G.__evOrder=[];G.__evToken='token-a';G.location={origin:'http://fixture'};G.__owner=owner;}
function response(data:any,status=200){return {ok:status>=200&&status<300,status,json:async()=>data} as Response;}
test('평가 업로드는 기록 등록 후 바이트를 보내고 요청을 연결한다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;
 globalThis.fetch=(async(input:any,init:any={})=>{let u=String(input),m=init.method||'GET';G.__evOrder.push(m+' '+new URL(u).pathname);if(u.endsWith('/app/v1/me'))return response({user_id:G.__owner});if(u.endsWith('/v1/capabilities'))return response({});if(u.endsWith('/v1/uploads'))return response({upload_id:'up-1'});if(u.endsWith('/video'))return response({});if(u.includes('/parts/'))return response({});if(u.endsWith('/v1/requests'))return response({request_id:'req-1',state:'queued'});if(u.endsWith('/records/rec'))return response({});throw Error(u);}) as typeof fetch;
 try{let out=await q.sendEvaluation(rec,'fixture','camp');assert.equal(out.request_id,'req-1');assert.equal(out.purpose,'evaluation');assert.equal(out.ownerId,'owner-a');let idx=G.__evOrder.findIndex((x:string)=>x.endsWith('/video'));let link=G.__evOrder.findIndex((x:string)=>x.endsWith('/records/rec'));assert.ok(link>=0&&link<idx&&idx<G.__evOrder.indexOf('bytes'));let raw=[...G.__evStore.values()][0] as string;assert.ok(raw.includes('owner-a')&&raw.includes('req-1'));assert.ok(!raw.includes('token-a'));await q.clearEvaluationPending('rec','camp');assert.equal(G.__evStore.size,0);}finally{globalThis.fetch=orig;}
});
test('온라인 모집은 명시 선택 연결 뒤 평가 영상을 보내고 요청 응답 유실에도 같은 업로드를 재개한다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let linked=false,uploads=0,requests=0;const order:string[]=[];
 globalThis.fetch=(async(input:any,init:any={})=>{const u=String(input),m=init.method||'GET';order.push(m+' '+new URL(u).pathname);G.__evOrder.push(m+' '+new URL(u).pathname);
  if(u.endsWith('/app/v1/me'))return response({user_id:'owner-a'});
  if(u.endsWith('/participation/me/records')&&m==='POST'){linked=true;return response({duplicate:false,record_id:'server-rec'},201);}
  if(u.endsWith('/v1/capabilities'))return response({});
  if(u.endsWith('/v1/uploads')){uploads++;return response({upload_id:'up-online'});}
  if(u.endsWith('/video'))return linked?response({}):response({error:'participation_reservation_required'},409);
  if(u.includes('/parts/'))return response({});
  if(u.endsWith('/v1/requests')){requests++;return requests===1?response({},503):response({request_id:'req-online',state:'queued'});}
  if(u.endsWith('/records/rec'))return response({record_id:'server-rec'});
  throw Error(u);
 }) as typeof fetch;
 try {
  await globalThis.fetch('http://fixture/api/app/v1/participation/me/records',{method:'POST',body:JSON.stringify({record_id:'server-rec'})});
  await assert.rejects(q.sendEvaluation(rec,'fixture','ssafy-20261113-online'));
  const out=await q.sendEvaluation(rec,'fixture','ssafy-20261113-online');
  assert.equal(out.request_id,'req-online');assert.equal(uploads,1);assert.equal(requests,2);
  const selected=order.findIndex(x=>x.endsWith('/participation/me/records'));
  const video=order.findIndex(x=>x.endsWith('/video'));
  assert.ok(selected>=0&&selected<video);
  assert.ok(G.__evOrder.findIndex((x:string)=>x.endsWith('/video'))<G.__evOrder.indexOf('bytes'));
  assert.equal((JSON.parse((await q.verifyEvaluationPending('rec','ssafy-20261113-online'))!)).phase,'requested');
 } finally {globalThis.fetch=orig;}
});
test('계정이 바뀌면 이전 상태의 정리·업로드·요청을 시작하지 않는다',async()=>{setup('owner-b');G.__evToken='token-b';const key='evaluation-upload-v1:camp:rec';G.__evStore.set(key,JSON.stringify({ownerId:'owner-a',recordId:'rec',campaignId:'camp',uploadId:'up-1',phase:'finalized',inputRef:'media:up-1'}));const q=await harness(),orig=globalThis.fetch;let calls:string[]=[];
 globalThis.fetch=(async(input:any)=>{calls.push(String(input));return response({user_id:'owner-b'});}) as typeof fetch;
 try{await assert.rejects(q.sendEvaluation(rec,'fixture','camp'),/원래 계정/);assert.equal(calls.length,1);assert.ok(calls[0].endsWith('/app/v1/me'));assert.ok(G.__evStore.has(key));}finally{globalThis.fetch=orig;}
});
test('처리 요청 응답 유실은 같은 업로드와 멱등 키로 다시 확인한다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let requests=0,uploads=0,keys:string[]=[];
 globalThis.fetch=(async(input:any,init:any={})=>{let u=String(input);if(u.endsWith('/app/v1/me'))return response({user_id:'owner-a'});if(u.endsWith('/v1/capabilities'))return response({});if(u.endsWith('/v1/uploads')){uploads++;return response({upload_id:'up-1'});}if(u.endsWith('/video'))return response({});if(u.includes('/parts/'))return response({});if(u.endsWith('/v1/requests')){keys.push(init.headers['Idempotency-Key']);return ++requests===1?response({},503):response({request_id:'req-1',state:'queued'});}if(u.endsWith('/records/rec'))return response({});throw Error(u);}) as typeof fetch;
 try{await assert.rejects(q.sendEvaluation(rec,'fixture','camp'));assert.equal((await q.sendEvaluation(rec,'fixture','camp')).request_id,'req-1');assert.equal(uploads,1);assert.deepEqual(keys,['evaluation-up-1','evaluation-up-1']);}finally{globalThis.fetch=orig;}
});
test('등록 실패 후 정리 실패는 기기에 남고 다음 시도에서 정리부터 한다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let uploads=0,registration=0,cancels=0;
 globalThis.fetch=(async(input:any,init:any={})=>{let u=String(input),method=init.method||'GET';if(u.endsWith('/app/v1/me'))return response({user_id:'owner-a'});if(u.endsWith('/v1/capabilities'))return response({});if(u.endsWith('/v1/uploads'))return response({upload_id:'up-'+(++uploads)});if(u.endsWith('/video'))return ++registration===1?response({},409):response({});if(u.includes('/parts/'))return response({});if(method==='DELETE'){cancels++;return response({},cancels===1?503:200);}if(u.endsWith('/v1/requests'))return response({request_id:'req-2',state:'queued'});if(u.endsWith('/records/rec'))return response({});throw Error(u);}) as typeof fetch;
 try{await assert.rejects(q.sendEvaluation(rec,'fixture','camp'));assert.equal(uploads,1);assert.equal(cancels,1);assert.equal(G.__evOrder.includes('bytes'),false);assert.equal(G.__evStore.size,1);assert.equal((await q.sendEvaluation(rec,'fixture','camp')).request_id,'req-2');assert.equal(cancels,2);assert.equal(uploads,2);}finally{globalThis.fetch=orig;}
});
test('중간에 토큰이 바뀌면 이전 영상으로 새 계정 요청을 보내지 않는다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let posts=0;
 globalThis.fetch=(async(input:any,init:any={})=>{let u=String(input);if(u.endsWith('/app/v1/me'))return response({user_id:'owner-a'});if(u.endsWith('/v1/capabilities'))return response({});if(u.endsWith('/v1/uploads'))return response({upload_id:'up-1'});if(u.endsWith('/video')){G.__evToken='token-b';return response({});}if(u.endsWith('/records/rec'))return response({});if(u.endsWith('/v1/requests')){posts++;return response({request_id:'wrong'});}throw Error(u);}) as typeof fetch;
 try{await assert.rejects(q.sendEvaluation(rec,'fixture','camp'),/계정이 바뀌었어요/);assert.equal(posts,0);assert.equal(G.__evStore.size,1);assert.ok(![...G.__evStore.values()][0].includes('token'));}finally{globalThis.fetch=orig;}
});

test('시간 제한은 대기 중 요청을 중단하고 결과 불명확을 반환한다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let aborted=false;
 globalThis.fetch=((_input:any,init:any)=>new Promise((_resolve,reject)=>init.signal.addEventListener('abort',()=>{aborted=true;reject(Error('aborted'));}))) as typeof fetch;
 try{await assert.rejects(q.evaluationFetch('/v1/requests','token-a',{},5));assert.equal(aborted,true);}finally{globalThis.fetch=orig;}
});

test('평가 단계 응답 유실은 revision과 출처가 같은 경우만 재조회해 복구한다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let revision=0,posts=0;const step={label:'자르기',start_s:0,end_s:20,wrong:false,edited:false,confirmed:true};
 const record={...rec,steps:[{label:'자르기',start:0,end:20,confirmed:true}],confirmMode:'step',upload:{ownerId:'owner-a'}};
 globalThis.fetch=(async(input:any,init:any={})=>{const u=String(input);if(u.endsWith('/app/v1/me'))return response({user_id:'owner-a'});if(u.endsWith('/app/v1/records'))return response({records:[{client_id:'rec',step_revision:revision,steps:revision?[step]:[],confirm_mode:revision?'step':null,read_id:null}]});if(u.includes('/evaluation-steps')){posts++;revision=1;throw Error('response lost');}throw Error(u);}) as typeof fetch;
 try{assert.equal(await q.syncEvaluationSteps(record,'camp'),1);assert.equal(posts,1);}finally{globalThis.fetch=orig;}
});
test('다른 기기 단계나 다른 read_id는 덮거나 재전송하지 않는다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let posts=0;
 const record={...rec,steps:[{label:'자르기',start:0,end:20,confirmed:true}],confirmMode:'step',stepRev:0,upload:{ownerId:'owner-a'}};
 globalThis.fetch=(async(input:any)=>{const u=String(input);if(u.endsWith('/app/v1/me'))return response({user_id:'owner-a'});if(u.endsWith('/app/v1/records'))return response({records:[{client_id:'rec',step_revision:1,steps:[{label:'자르기',start_s:0,end_s:20,confirmed:true}],confirm_mode:'step',read_id:'other-read'}]});posts++;throw Error(u);}) as typeof fetch;
 try{await assert.rejects(q.syncEvaluationSteps(record,'camp'),/다른 기기/);assert.equal(posts,0);}finally{globalThis.fetch=orig;}
});

test('응답 본문이 멈추면 시간 제한으로 종료한다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;
 globalThis.fetch=(async()=>({ok:true,status:200,json:()=>new Promise(()=>{})})) as unknown as typeof fetch;
 try{const r=await q.evaluationFetch('/fixture','token-a',{},5);await assert.rejects(r.json(),/응답을 확인하지 못했어요/);}finally{globalThis.fetch=orig;}
});

test('계정이 다르면 평가 요청 상태와 단계 저장을 조회하거나 보내지 않는다',async()=>{setup('owner-b');G.__evToken='token-b';const q=await harness(),orig=globalThis.fetch;let calls:string[]=[];
 globalThis.fetch=(async(input:any)=>{calls.push(String(input));return response({user_id:'owner-b'});}) as typeof fetch;
 try{await assert.rejects(q.evaluationStatus('req','owner-a'),/원래 계정/);await assert.rejects(q.syncEvaluationSteps({...rec,steps:[],upload:{ownerId:'owner-a'}},'camp'),/원래 계정/);assert.equal(calls.length,2);assert.ok(calls.every(x=>x.endsWith('/app/v1/me')));}finally{globalThis.fetch=orig;}
});

test('인증 조회가 멈춰도 전체 제한 뒤 대기 표시를 풀고 늦은 전송을 막는다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let resume:(value:string)=>void=()=>{},calls=0;
 G.__evToken=new Promise<string>(resolve=>{resume=resolve;});globalThis.fetch=(async()=>{calls++;return response({});}) as typeof fetch;
 try{await assert.rejects(q.sendEvaluation(rec,'fixture','camp',()=>{},5),/전송 시간이 지났어요/);
 G.__evToken=null;resume('token-a');await new Promise(resolve=>setTimeout(resolve,10));assert.equal(calls,0);
 await assert.rejects(q.sendEvaluation(rec,'fixture','camp',()=>{},100),/로그인 후/);}finally{globalThis.fetch=orig;}
});

test('시간 초과 뒤 늦은 저장이 새 시도의 pending을 덮지 않는다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let release:()=>void=()=>{},started:()=>void=()=>{},uploads=0;const began=new Promise<void>(r=>{started=r;});const held=new Promise<void>(r=>{release=r;});let stages:string[]=[];
 G.__evSetHook=async()=>{G.__evSetHook=null;started();await held;};
 globalThis.fetch=(async(input:any,init:any={})=>{const u=String(input),method=init.method||'GET';if(u.endsWith('/app/v1/me'))return response({user_id:'owner-a'});if(u.endsWith('/records/rec'))return response({});if(u.endsWith('/v1/capabilities'))return response({});if(u.endsWith('/v1/uploads'))return response({upload_id:'up-'+(++uploads)});if(method==='DELETE'||u.endsWith('/video')||u.includes('/parts/'))return response({});if(u.endsWith('/v1/requests'))return response({request_id:'req-2',state:'queued'});throw Error(u);}) as typeof fetch;
 try{const first=q.sendEvaluation(rec,'fixture','camp',x=>stages.push(x),30);await began;await assert.rejects(first,/전송 시간이 지났어요/);const count=stages.length;const second=q.sendEvaluation(rec,'fixture','camp',()=>{},1000);await new Promise(r=>setTimeout(r,15));assert.equal(uploads,1);release();const result=await second;assert.equal(result.request_id,'req-2');assert.equal(uploads,2);assert.equal(stages.length,count);const saved=[...G.__evStore.values()][0] as string;assert.ok(saved.includes('up-2'));}finally{release();globalThis.fetch=orig;}
});

test('학습 설정은 평가 영상을 제외하고 기존 학습 영상과 빈 슬롯은 유지한다',async()=>{setup();const q=await harness();assert.equal(q.trainingUploadAllowed({request_id:'evaluation',state:'queued',sent:'now',purpose:'evaluation'}),false);assert.equal(q.trainingUploadAllowed({request_id:'training',state:'queued',sent:'now'}),true);assert.equal(q.trainingUploadAllowed(undefined),true);});

for(const delayedWrite of [2,3]) test(`단계 ${delayedWrite} 저장 지연 후 같은 업로드 요청을 중복하지 않는다`,async()=>{setup();const q=await harness(),orig=globalThis.fetch;let release:()=>void=()=>{},started:()=>void=()=>{},writes=0,uploads=0,posts=0;const began=new Promise<void>(r=>{started=r;});const held=new Promise<void>(r=>{release=r;});
 G.__evSetHook=async()=>{if(++writes===delayedWrite){started();await held;}};
 globalThis.fetch=(async(input:any,init:any={})=>{const u=String(input),m=init.method||'GET';if(u.endsWith('/app/v1/me'))return response({user_id:'owner-a'});if(u.endsWith('/records/rec'))return response({});if(u.endsWith('/v1/capabilities'))return response({});if(u.endsWith('/v1/uploads'))return response({upload_id:'up-'+(++uploads)});if(m==='DELETE'||u.endsWith('/video')||u.includes('/parts/'))return response({});if(u.endsWith('/v1/requests')){posts++;return response({request_id:'req-1',state:'queued'});}throw Error(u);}) as typeof fetch;
 try{const first=q.sendEvaluation(rec,'fixture','camp',()=>{},50);await began;await assert.rejects(first,/전송 시간이 지났어요/);const second=q.sendEvaluation(rec,'fixture','camp',()=>{},1000);await new Promise(r=>setTimeout(r,15));release();assert.equal((await second).request_id,'req-1');assert.equal(uploads,1);assert.equal(posts,1);const saved=[...G.__evStore.values()][0] as string;assert.ok(saved.includes('requested'));}finally{release();globalThis.fetch=orig;}
});

test('두 번째 인증 확인이 전체 기한 뒤 돌아와도 fetch를 시작하지 않는다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let resume:(v:string)=>void=()=>{},started:()=>void=()=>{},tokens=0,calls=0;const began=new Promise<void>(r=>{started=r;});
 G.__tokenHook=()=>++tokens===1?'token-a':new Promise<string>(r=>{resume=r;started();});globalThis.fetch=(async()=>{calls++;return response({});}) as typeof fetch;
 try{const first=q.sendEvaluation(rec,'fixture','camp',()=>{},30);await began;await assert.rejects(first,/전송 시간이 지났어요|계정을 확인하지 못했어요/);resume('token-a');await new Promise(r=>setTimeout(r,20));assert.equal(calls,0);}finally{globalThis.fetch=orig;}
});

test('모집 모드의 일반 학습 전송 함수는 네트워크 요청 전에 차단된다',async()=>{setup();const q=await harness(),orig=globalThis.fetch;let calls=0;globalThis.fetch=(async()=>{calls++;return response({});}) as typeof fetch;try{await assert.rejects(q.send(rec,'fixture'),/학습 영상을 보내지 않아요/);await assert.rejects(q.deliver(rec,'fixture'),/학습 영상을 보내지 않아요/);assert.equal(calls,0);}finally{globalThis.fetch=orig;}});
test("신청 장부는 준비·시작 단계를 보존하고 다른 요청이 지우지 못한다",async()=>{setup();const q=await harness();const marker={ownerId:"owner-a",recordId:"rec",campaignId:"camp",actionId:"action-1",phase:"prepared" as const};
 await q.prepareEvaluationSubmission(marker,()=>false);assert.equal((await q.readEvaluationSubmission("rec","camp"))?.phase,"prepared");await q.startEvaluationSubmission(marker,()=>false);assert.equal((await q.readEvaluationSubmission("rec","camp"))?.phase,"started");
 await q.clearEvaluationSubmission({...marker,actionId:"other"});assert.equal((await q.readEvaluationSubmission("rec","camp"))?.phase,"started");await q.confirmEvaluationSubmission(marker,"submission-1","screened_out",()=>false);const confirmed=await q.readEvaluationSubmission("rec","camp");assert.equal(confirmed?.phase,"confirmed");assert.equal(confirmed?.submissionId,"submission-1");await q.clearEvaluationSubmission(marker);assert.equal(await q.readEvaluationSubmission("rec","camp"),null);
});
test("장부 기록이 늦게 끝나도 미전송 준비를 확인해 안전하게 정리한다",async()=>{setup();const q=await harness();let release!:()=>void,entered!:()=>void,expired=false;const gate=new Promise<void>(r=>{release=r}),ready=new Promise<void>(r=>{entered=r});G.__evSetHook=async()=>{entered();await gate};const marker={ownerId:"owner-a",recordId:"rec",campaignId:"camp",actionId:"action-2",phase:"prepared" as const};
 const p=q.prepareEvaluationSubmission(marker,()=>expired);await ready;expired=true;release();await assert.rejects(p);G.__evSetHook=null;assert.equal((await q.readEvaluationSubmission("rec","camp"))?.phase,"prepared");await q.clearEvaluationSubmission(marker);assert.equal(await q.readEvaluationSubmission("rec","camp"),null);
});
test("탈락 결과 교체는 이전 결과를 보관하고 미전송이면 복원한다",async()=>{setup();const q=await harness();const old={ownerId:"owner-a",recordId:"rec",campaignId:"camp",actionId:"old",phase:"prepared" as const,protocol:"v1" as const,inputFingerprint:"old"};await q.prepareEvaluationSubmission(old,()=>false);await q.startEvaluationSubmission(old,()=>false);await q.confirmEvaluationSubmission(old,"old","screened_out",()=>false);const prior=(await q.readEvaluationSubmission("rec","camp"))!;const next={...old,actionId:"new",inputFingerprint:"new",prior};await q.prepareEvaluationSubmission(next,()=>false,prior);assert.equal((await q.readEvaluationSubmission("rec","camp"))?.actionId,"new");assert.ok(G.__evStore.has('evaluation-submit-v1:camp:rec:history:old'));await q.clearEvaluationSubmission(next);assert.equal((await q.readEvaluationSubmission("rec","camp"))?.actionId,"old");});
test("앱 재시작에서 v2 started만 찾고 legacy와 보관 이력은 제외한다",async()=>{setup();const q=await harness();for(const m of [{ownerId:'a',recordId:'rec',campaignId:'old',actionId:'same',phase:'started',protocol:'v2'},{ownerId:'a',recordId:'rec',campaignId:'legacy',actionId:'legacy',phase:'started',protocol:'v1'}])G.__evStore.set(`evaluation-submit-v1:${m.campaignId}:rec`,JSON.stringify(m));assert.deepEqual((await q.pendingV2Submissions(['rec'])).map(x=>x.actionId),['same']);});
