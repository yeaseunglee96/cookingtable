import { test } from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";
import Module from "node:module";
import path from "node:path";
async function harness() {
 const mocks: Record<string,string>={"react-native":'export const Platform={OS:"web"}',"./appsvc":'export const svcConfig=async()=>({enabled:true,base:"http://127.0.0.1:18974/api/app/v1"})',"./auth":'export const accessToken=async()=>globalThis.__participationToken ? globalThis.__participationToken() : "fixture-token"'};
 const built=await build({entryPoints:[path.resolve("src/lib/rewardParticipation.ts")],bundle:true,platform:"node",format:"cjs",write:false,plugins:[{name:"mocks",setup(b){b.onResolve({filter:/.*/},a=>mocks[a.path]?{path:a.path,namespace:"mock"}:null);b.onLoad({filter:/.*/,namespace:"mock"},a=>({contents:mocks[a.path],loader:"js"}));}}]});
 const mod=new Module(path.resolve("test-participation.cjs"),module) as NodeModule & {_compile:(s:string,p:string)=>void};mod.filename=path.resolve("test-participation.cjs");mod._compile(built.outputFiles[0].text,mod.filename);return mod.exports as typeof import("../src/lib/rewardParticipation");
}
const reward={submission_id:"fixture",state:"in_review",points:null} as any;
test("모집 캠페인만 같은 계정으로 제출한다",async()=>{const q=await harness();let posts=0; const token=async()=>"a"; const submit=async(t:string,r:string,c:string)=>{assert.deepEqual([t,r,c],["a","record","camp"]);posts++;return reward;};
 for(const c of [null,{id:"camp"},{id:"camp",consent_basis:"legacy_train"},{id:"other",consent_basis:"recruitment_only"}]) await assert.rejects(q.checkParticipationAndSubmit("record","camp",{token,campaign:async()=>c,submit}));
 assert.equal(posts,0);assert.equal(await q.checkParticipationAndSubmit("record","camp",{token,campaign:async()=>({id:"camp",consent_basis:"recruitment_only"}),submit}),reward);assert.equal(posts,1);
 let n=0;await assert.rejects(q.checkParticipationAndSubmit("record","camp",{token:async()=>++n===1?"a":"b",campaign:async()=>({id:"camp",consent_basis:"recruitment_only"}),submit}));assert.equal(posts,1);
});
test("동의 조회 없이 캠페인 확인 후 해당 캠페인으로 제출한다",async()=>{const q=await harness();const calls:{url:string;method:string;body?:string}[]=[];const orig=globalThis.fetch;
 globalThis.fetch=(async(input:any,init:any)=>{calls.push({url:String(input),method:init.method??"GET",body:init.body});return {ok:true,json:async()=>calls.length===1?{campaign:{id:"camp",consent_basis:"recruitment_only"}}:reward} as Response;}) as typeof fetch;
 try{assert.equal(await q.applyWithParticipation("record","camp"),reward);assert.deepEqual(calls.map(c=>c.method),["GET","POST"]);assert.ok(calls[0].url.endsWith("/rewards/me"));assert.deepEqual(JSON.parse(calls[1].body!),{client_id:"record",campaign_id:"camp"});assert.ok(calls.every(c=>!c.url.includes("usage-consents")));}finally{globalThis.fetch=orig;}
});
test("서버 응답 지연 시 중단하고 성공으로 표시하지 않는다",async()=>{const q=await harness();const orig=globalThis.fetch;let calls=0,aborted=0;
 globalThis.fetch=((_input:any,init:any)=>{calls++;return new Promise((_r,reject)=>init.signal.addEventListener("abort",()=>{aborted++;reject(Error("aborted"));}));}) as typeof fetch;
 try{await assert.rejects(q.applyWithParticipation("record","camp",20));assert.equal(calls,1);assert.equal(aborted,1);}finally{globalThis.fetch=orig;}
});
test("신청 응답 지연은 시간 초과로 남기고 서버 처리 성공을 추정하지 않는다",async()=>{const q=await harness();const orig=globalThis.fetch;let calls=0,aborted=0;
 globalThis.fetch=((_input:any,init:any)=>{calls++;if(calls===1)return Promise.resolve({ok:true,json:async()=>({campaign:{id:"camp",consent_basis:"recruitment_only"}})} as Response);return new Promise((_r,reject)=>init.signal.addEventListener("abort",()=>{aborted++;reject(Error("aborted"));}));}) as typeof fetch;
 try{await assert.rejects(q.applyWithParticipation("record","camp",20));assert.equal(calls,2);assert.equal(aborted,1);}finally{globalThis.fetch=orig;}
});

test("원래 계정이 아니면 캠페인 조회와 신청을 보내지 않는다",async()=>{const q=await harness(),orig=globalThis.fetch;const urls:string[]=[];
 globalThis.fetch=(async(input:any)=>{urls.push(String(input));return {ok:true,json:async()=>({user_id:"owner-b"})} as Response;}) as typeof fetch;
 try{await assert.rejects(q.applyWithParticipation("record","camp",1000,"owner-a"),/원래 계정/);assert.equal(urls.length,1);assert.ok(urls[0].endsWith("/me"));}finally{globalThis.fetch=orig;}
});
test("신청 시작 전 장부 저장이 늦어 시간 초과되면 POST 없이 준비 상태를 정리한다",async()=>{
 const q=await harness(),orig=globalThis.fetch;let release!:()=>void,started!:()=>void;const gate=new Promise<void>(r=>{release=r}),entered=new Promise<void>(r=>{started=r});let post=0,unsent=0,begin=0;
 globalThis.fetch=(async(input:any,init:any)=>{if(init.method==="POST")post++;return {ok:true,json:async()=>({campaign:{id:"camp",consent_basis:"recruitment_only"}})} as Response;}) as typeof fetch;
 try { const result=q.applyWithParticipation("record","camp",20,undefined,{beforeSubmit:async()=>{started();await gate;},onStarted:()=>{begin++},onUnsent:async()=>{unsent++}});await entered;await assert.rejects(result);assert.equal(post,0);assert.equal(begin,0);release();await new Promise(r=>setTimeout(r,10));assert.equal(post,0);assert.equal(unsent,1); } finally {globalThis.fetch=orig;}
});
test("신청 POST 응답을 잃으면 미전송 정리를 하지 않는다",async()=>{
 const q=await harness(),orig=globalThis.fetch;let posts=0,unsent=0,started=0;
 globalThis.fetch=((_input:any,init:any)=>{if(init.method!=="POST")return Promise.resolve({ok:true,json:async()=>({campaign:{id:"camp",consent_basis:"recruitment_only"}})} as Response);posts++;return new Promise((_r,reject)=>init.signal.addEventListener("abort",()=>reject(Error("aborted"))));}) as typeof fetch;
 try{await assert.rejects(q.applyWithParticipation("record","camp",20,undefined,{beforeSubmit:async()=>{},onStarted:()=>{started++},onUnsent:async()=>{unsent++}}));assert.equal(posts,1);assert.equal(started,1);assert.equal(unsent,0);}finally{globalThis.fetch=orig;}
});
test("장부 저장 중 계정 전환은 POST 전에 멈추고 미전송 장부를 정리한다",async()=>{
 const q=await harness(),orig=globalThis.fetch;let current="fixture-token",release!:()=>void,entered!:()=>void,posts=0,unsent=0;const gate=new Promise<void>(r=>{release=r}),ready=new Promise<void>(r=>{entered=r});(globalThis as any).__participationToken=async()=>current;
 globalThis.fetch=(async(_input:any,init:any)=>{if(init.method==="POST")posts++;return {ok:true,json:async()=>({campaign:{id:"camp",consent_basis:"recruitment_only"}})} as Response;}) as typeof fetch;
 try{const p=q.applyWithParticipation("record","camp",1000,undefined,{beforeSubmit:async()=>{entered();await gate;},onUnsent:async()=>{unsent++}});await ready;current="new-account-token";release();await assert.rejects(p,/원래 계정/);assert.equal(posts,0);assert.equal(unsent,1);}finally{delete (globalThis as any).__participationToken;globalThis.fetch=orig;}
});
test("장부 저장 후 외부 작업이 만료되면 POST 없이 미전송으로 정리한다",async()=>{
 const q=await harness(),orig=globalThis.fetch;let active=true,release!:()=>void,entered!:()=>void,posts=0,unsent=0;const gate=new Promise<void>(r=>{release=r}),ready=new Promise<void>(r=>{entered=r});
 globalThis.fetch=(async(_input:any,init:any)=>{if(init.method==="POST")posts++;return {ok:true,json:async()=>({campaign:{id:"camp",consent_basis:"recruitment_only"}})} as Response;}) as typeof fetch;
 try{const p=q.applyWithParticipation("record","camp",1000,undefined,{beforeSubmit:async()=>{entered();await gate;},check:()=>{if(!active)throw Error("expired")},onUnsent:async()=>{unsent++}});await ready;active=false;release();await assert.rejects(p,/expired/);assert.equal(posts,0);assert.equal(unsent,1);}finally{globalThis.fetch=orig;}
});
test("v2 지원 시 종료된 모집도 같은 UUID로 재시도한다",async()=>{const q=await harness(),orig=globalThis.fetch;const calls:any[]=[];
 globalThis.fetch=(async(input:any,init:any)=>{const url=String(input);calls.push({url,init});return {ok:true,json:async()=>url.endsWith('/rewards/me')?{submission_idempotency:'v2',campaign:null}:url.endsWith('/me')?{user_id:'owner'}:reward} as Response;}) as typeof fetch;
 try{await q.submitRewardV2('record','camp','fixed-uuid','owner',true,{requestId:'req',stepRevision:1});assert.deepEqual(JSON.parse(calls[2].init.body),{client_id:'record',campaign_id:'camp',submission_id:'fixed-uuid',submission_contract:'v2',expected_request_id:'req',expected_step_revision:1});await assert.rejects(q.submitRewardV2('record','camp','fixed-uuid','owner',false,{requestId:'req',stepRevision:1}));assert.equal(calls.filter(x=>x.init.method==='POST').length,1);}finally{globalThis.fetch=orig;}
});
test("지원표시 없으면 UUID 요청을 전송하지 않는다",async()=>{const q=await harness(),orig=globalThis.fetch;let posts=0;
 globalThis.fetch=(async(input:any,init:any)=>{if(init.method==='POST')posts++;return {ok:true,json:async()=>String(input).endsWith('/rewards/me')?{submission_idempotency:'v1',campaign:{id:'camp',consent_basis:'recruitment_only'}}:{user_id:'owner'}} as Response;}) as typeof fetch;
 try{await assert.rejects(q.submitRewardV2('record','camp','id','owner',true,{requestId:'req',stepRevision:1}));assert.equal(posts,0);}finally{globalThis.fetch=orig;}
});
test("v2 응답 유실 뒤 같은 UUID와 모집으로 다시 보내고 다른 키를 만들지 않는다",async()=>{const q=await harness(),orig=globalThis.fetch;const posts:any[]=[];globalThis.fetch=(async(input:any,init:any)=>{const u=String(input);if(init.method==='POST'){posts.push(JSON.parse(init.body));if(posts.length===1)throw Error('lost');return {ok:true,json:async()=>reward} as Response;}return {ok:true,json:async()=>u.endsWith('/rewards/me')?{submission_idempotency:'v2',campaign:{id:'camp',consent_basis:'recruitment_only'}}:{user_id:'owner'}} as Response;}) as typeof fetch;try{await assert.rejects(q.submitRewardV2('record','camp','same','owner',false,{requestId:'req',stepRevision:1}));await q.submitRewardV2('record','camp','same','owner',true,{requestId:'req',stepRevision:1});assert.deepEqual(posts,[{client_id:'record',campaign_id:'camp',submission_id:'same',submission_contract:'v2',expected_request_id:'req',expected_step_revision:1},{client_id:'record',campaign_id:'camp',submission_id:'same',submission_contract:'v2',expected_request_id:'req',expected_step_revision:1}]);}finally{globalThis.fetch=orig;}});
test("v2 장부 저장 중 계정이 바뀌면 POST 없이 중단한다",async()=>{const q=await harness(),orig=globalThis.fetch;let token='fixture-token',release!:()=>void,ready!:()=>void,posts=0,unsent=0;const held=new Promise<void>(r=>release=r),entered=new Promise<void>(r=>ready=r);(globalThis as any).__participationToken=async()=>token;globalThis.fetch=(async(input:any,init:any)=>{if(init.method==='POST')posts++;return {ok:true,json:async()=>String(input).endsWith('/rewards/me')?{submission_idempotency:'v2',campaign:{id:'camp',consent_basis:'recruitment_only'}}:{user_id:'owner'}} as Response;}) as typeof fetch;try{const p=q.submitRewardV2('record','camp','key','owner',false,{requestId:'req',stepRevision:1},{beforeSubmit:async()=>{ready();await held},onUnsent:async()=>{unsent++}});await entered;token='other';release();await assert.rejects(p);assert.equal(posts,0);assert.equal(unsent,1);}finally{delete (globalThis as any).__participationToken;globalThis.fetch=orig;}});
test("v2 원본 불일치 409를 성공으로 표시하지 않는다",async()=>{const q=await harness(),orig=globalThis.fetch;let posts=0;globalThis.fetch=(async(input:any,init:any)=>{const u=String(input);if(init.method==='POST'){posts++;return {ok:false,status:409,json:async()=>({error:'input_changed'})} as Response;}return {ok:true,json:async()=>u.endsWith('/rewards/me')?{submission_idempotency:'v2',campaign:{id:'camp',consent_basis:'recruitment_only'}}:{user_id:'owner'}} as Response;}) as typeof fetch;try{await assert.rejects(q.submitRewardV2('record','camp','key','owner',true,{requestId:'req',stepRevision:3}),(e:any)=>e.code==='input_changed'&&e.status===409);assert.equal(posts,1);}finally{globalThis.fetch=orig;}});
