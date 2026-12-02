// S15P31E109-690 (QA C-06): logging in with another account on the same phone must still join the team server.
import assert from "node:assert/strict";
import { test } from "node:test";
import { refusal, signUp, tempNickname } from "../src/lib/joincore";

// a fake POST /users with the server's rules: one account per login, nicknames unique
function fakeServer(taken: string[], registered = false) {
  const names = new Set(taken);
  const sent: string[] = [];
  const post = async (nickname: string) => {
    sent.push(nickname);
    if (registered) throw Object.assign(new Error("409"), { status: 409, code: "already_registered" });
    if (names.has(nickname)) throw Object.assign(new Error("409"), { status: 409, code: "nickname_taken" });
    names.add(nickname); registered = true;
  };
  return { post, sent };
}
const seq = (...xs: string[]) => () => xs.shift()!;

test("the previous login's nickname is taken: join with a new one (the QA C-06 case)", async () => {
  const s = fakeServer(["요리사1320"]);
  assert.equal(await signUp(s.post, "요리사1320", seq("요리사4821")), "created");
  assert.deepEqual(s.sent, ["요리사1320", "요리사4821"]);
});

test("a login that already has an account goes on without changing anything", async () => {
  const s = fakeServer(["요리사1320"], true);
  assert.equal(await signUp(s.post, "요리사1320", seq("요리사4821")), "registered");
  assert.deepEqual(s.sent, ["요리사1320"]);
});

test("a new nickname that is free is created at once", async () => {
  const s = fakeServer([]);
  assert.equal(await signUp(s.post, "요리사5555"), "created");
  assert.deepEqual(s.sent, ["요리사5555"]);
});

test("an older server's 409 without a code keeps the old meaning (go on)", async () => {
  const post = async () => { throw Object.assign(new Error("409"), { status: 409 }); };
  assert.equal(await signUp(post, "요리사1320"), "registered");
});

test("gives up after three more nicknames are taken instead of looping", async () => {
  const s = fakeServer(["a1", "a2", "a3", "a4"]);
  await assert.rejects(signUp(s.post, "a1", seq("a2", "a3", "a4")), (e: any) => e.code === "nickname_taken");
  assert.equal(s.sent.length, 4);
});

test("other errors are not swallowed", async () => {
  const post = async () => { throw Object.assign(new Error("network"), { status: 0 }); };
  await assert.rejects(signUp(post, "요리사1320"), /network/);
});

test("temporary nicknames are 요리사 + four digits", () => {
  assert.equal(tempNickname(() => 0), "요리사1000");
  assert.equal(tempNickname(() => 0.9999), "요리사9999");
});

test("a refused response becomes {status, code}", async () => {
  const e = await refusal({ status: 409, json: async () => ({ error: "nickname_taken" }) });
  assert.equal(e.status, 409); assert.equal(e.code, "nickname_taken");
  const plain = await refusal({ status: 500, json: async () => { throw new Error("not json"); } });
  assert.equal(plain.status, 500); assert.equal(plain.code, undefined);
});

test("connect retries an old server's bare 409 and 401 with a fresh nickname", async () => {
  const { build } = await import("esbuild");
  const { default: Module } = await import("node:module");
  const { default: path } = await import("node:path");
  const g = globalThis as any; let saved = "";
  g.__accountStorage = { getItem: async () => null, setItem: async (_: string, value: string) => { saved = value; } };
  const mocks: Record<string,string> = {
    "@react-native-async-storage/async-storage":"export default globalThis.__accountStorage",
    "expo-constants":"export default {expoConfig:{version:'test'}}", "react-native":"export const Platform={OS:'web'}",
    "./auth":"export const accessToken=async()=>null, renewAfter401=async()=>null",
    "./recruitmentMode":"export const RECRUITMENT_EVALUATION_MODE=false", "./delivery":"export const isEvaluationRecord=()=>false",
    "./deleted":"export const isRecordDeleted=()=>false", "./readtrail":"export const draftBody=()=>{}, ratingBody=()=>{}, stepSourceOf=()=>{}",
  };
  const bundle=await build({entryPoints:[path.resolve("src/lib/appsvc.ts")],bundle:true,platform:"node",format:"cjs",write:false,plugins:[{name:"fixture",setup(b){b.onResolve({filter:/.*/},a=>mocks[a.path]?{path:a.path,namespace:"fixture"}:null); b.onLoad({filter:/.*/,namespace:"fixture"},a=>({contents:mocks[a.path],loader:"js"}));}}]});
  const m=new Module(path.resolve("accountswitch-fixture.cjs"),module) as NodeModule & {_compile:(s:string,p:string)=>void}; m.filename=path.resolve("accountswitch-fixture.cjs"); m._compile(bundle.outputFiles[0].text,m.filename);
  const {connect}=m.exports as typeof import("../src/lib/appsvc"); const original=globalThis.fetch;
  const requests:{path:string;nickname?:string}[]=[];
  globalThis.fetch=async(input,init)=>{const pathname=new URL(String(input)).pathname; const nickname=init?.body?JSON.parse(String(init.body)).nickname:undefined; requests.push({path:pathname,nickname}); if(requests.length===1)return new Response(null,{status:409}); if(requests.length===2)return new Response(null,{status:401}); if(requests.length===3)return Response.json({}); return Response.json({nickname:requests[2].nickname,points:0,records:0});};
  try { await connect({enabled:true,base:"http://127.0.0.1:9999/api/app/v1",ownerId:"fixture",nickname:"이전닉네임",registered:false}); assert.deepEqual(requests.map(x=>x.path),["/api/app/v1/users","/api/app/v1/me","/api/app/v1/users","/api/app/v1/me"]); assert.match(requests[2].nickname!,/^요리사\d{4}$/); assert.equal(JSON.parse(saved).nickname,requests[2].nickname); }
  finally {globalThis.fetch=original; delete g.__accountStorage;}
});

test("account switch refuses stale connection results and serializes overlapping saves", async () => {
  const { execFile } = await import("node:child_process");
  const { promisify } = await import("node:util");
  const { default: path } = await import("node:path");
  const run = promisify(execFile), root = path.resolve(".");
  const fixture = path.join(root,"tests/accountswitch-race.cjs");
  for (const mode of ["late-response","logout","late-save","refresh","jwt-refresh","jwt-other","stale-401","late-save-fail","bound-visibility"]) {
    const { stdout } = await run(process.execPath,[fixture,mode],{cwd:root});
    assert.equal(JSON.parse(stdout).outcome,"PASS",mode);
  }
});
