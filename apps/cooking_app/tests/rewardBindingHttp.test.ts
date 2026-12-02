// 합성 인증 헤더만 주입하고 실제 앱 어댑터의 fetch를 로컬 Spring 서버로 보낸다.
import assert from "node:assert/strict";
import { build } from "esbuild";
import Module from "node:module";
import path from "node:path";

async function main() {
  const port=Number(process.argv[2]), owner=process.argv[3];
  assert.ok(port>0 && owner);
  const base=`http://127.0.0.1:${port}/api/app/v1`;
  const mocks:Record<string,string>={"react-native":'export const Platform={OS:"web"}',"./appsvc":`export const svcConfig=async()=>({enabled:true,base:${JSON.stringify(base)}})`,"./auth":'export const accessToken=async()=>"fixture-token"'};
  const bundle=await build({entryPoints:[path.resolve("src/lib/rewardParticipation.ts")],bundle:true,platform:"node",format:"cjs",write:false,plugins:[{name:"fixture",setup(x){x.onResolve({filter:/.*/},a=>mocks[a.path]?{path:a.path,namespace:"fixture"}:null);x.onLoad({filter:/.*/,namespace:"fixture"},a=>({contents:mocks[a.path],loader:"js"}));}}]});
  const m=new Module(path.resolve("test-binding-http.cjs"),module) as NodeModule & {_compile:(s:string,p:string)=>void};m.filename=path.resolve("test-binding-http.cjs");m._compile(bundle.outputFiles[0].text,m.filename);
  const adapter=m.exports as typeof import("../src/lib/rewardParticipation");
  const original=globalThis.fetch;let posts=0;
  globalThis.fetch=async (input,init)=>{const u=new URL(String(input));assert.equal(u.origin,`http://127.0.0.1:${port}`);const headers=new Headers(init?.headers);assert.equal(headers.get("Authorization"),"Bearer fixture-token");headers.set("X-Owner-Id","fixture-owner");if(u.pathname.endsWith("/rewards/submissions"))posts++;return original(input,{...init,headers});};
  try {
    const id="00000000-0000-4000-8000-000000000621", req="00000000-0000-4000-8000-000000000611";
    const first=await adapter.submitRewardV2("fixture-1","fixture",id,owner,false,{requestId:req,stepRevision:1});assert.equal(first.submission_id,id);assert.equal(first.state,"screened_out");
    const replay=await adapter.submitRewardV2("fixture-1","fixture",id,owner,true,{requestId:req,stepRevision:1});assert.equal(replay.submission_id,id);assert.equal(replay.state,"screened_out");
    await assert.rejects(adapter.submitRewardV2("fixture-2","fixture","00000000-0000-4000-8000-000000000622",owner,false,{requestId:req,stepRevision:1}),(e:any)=>e.status===409 && e.code==="input_changed");
    await assert.rejects(adapter.submitRewardV2("fixture-3","fixture","00000000-0000-4000-8000-000000000623",owner,false,{requestId:"00000000-0000-4000-8000-000000000613",stepRevision:1}),(e:any)=>e.status===409 && e.code==="input_changed");
    assert.equal(posts,4);console.log("실제 앱 어댑터 로컬 HTTP 시험 통과: 최초·재조회·판독 변경·단계 변경");
  } finally {globalThis.fetch=original;}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
