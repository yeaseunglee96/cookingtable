const assert = require("node:assert/strict");
const { test } = require("node:test");
const esbuild = require("esbuild");
const Module = require("node:module");
const path = require("node:path");
async function harness() {
  const values = new Map(), sends = [];
  const owner = "00000000-0000-4000-8000-000000000574";
  const token = sub => `e30.${Buffer.from(JSON.stringify({sub})).toString("base64url")}.test`;
  let current = token(owner), failing = false, writeFails = false;
  globalThis.__qualityMock = { storage: { getItem: async k => values.get(k) ?? null, setItem: async (k,v) => { if(writeFails) throw Error("저장 실패"); values.set(k,v); } }, token: () => current,
    send: async (...args) => { sends.push(args); if(failing) throw Object.assign(Error("연결 실패"), {status:503}); return {}; } };
  const mocks = {
    "@react-native-async-storage/async-storage": "export default globalThis.__qualityMock.storage",
    "./auth": "export const accessToken = async () => globalThis.__qualityMock.token()",
    "./appsvc": "export const sendRating = (...args) => globalThis.__qualityMock.send(...args)"
  };
  const built = await esbuild.build({entryPoints:[path.resolve("src/lib/rating.ts")],bundle:true,platform:"node",format:"cjs",write:false,plugins:[{name:"mocks",setup(build){build.onResolve({filter:/.*/},a=>mocks[a.path]?{path:a.path,namespace:"mock"}:null);build.onLoad({filter:/.*/,namespace:"mock"},a=>({contents:mocks[a.path],loader:"js"}));}}]});
  const mod = new Module(path.resolve("quality-rating-test.cjs"),module); mod.filename=path.resolve("quality-rating-test.cjs");mod._compile(built.outputFiles[0].text,mod.filename);
  const record = {id:"record",readId:"read-1",origin:"read",steps:[{label:"썰기",start:0,end:10}],firstSteps:[{label:"썰기",start:0,end:10}]};
  return { api:mod.exports, record, sends, values, owner, changeOwner:sub=>current=token(sub), fail:v=>failing=v, failWrite:v=>writeFails=v };
}
const input = {rating_schema:"segment_label_v1",scale:5,segment_score:2,label_score:4};
test("저장 전 초안 평가는 사라지지 않고 나중에 같은 분석 결과로 전송한다",async()=>{
 const h=await harness();await h.api.answer(h.record.id,input,h.record);await h.api.flushRatings(()=>undefined);assert.equal(h.sends.length,0);
 const newer={...h.record,readId:"read-2",stepRev:9};await h.api.flushRatings(()=>newer);assert.equal(h.sends.length,1);assert.equal(h.sends[0][0].readId,"read-1");assert.equal(h.sends[0][0].stepRev,undefined);assert.deepEqual(h.sends[0][1],input);
});
test("계정 전환은 대기 평가를 전송하지 않고 원계정 복귀 뒤 같은 ID로 재시도한다",async()=>{
 const h=await harness();h.record.stepRev=1;await h.api.answer(h.record.id,input,h.record);h.fail(true);await h.api.flushRatings(()=>h.record);h.changeOwner("00000000-0000-4000-8000-000000000999");await h.api.flushRatings(()=>h.record);assert.equal(h.sends.length,1);
 h.changeOwner(h.owner);h.fail(false);await h.api.flushRatings(()=>({...h.record,stepRev:8}));assert.equal(h.sends.length,2);assert.deepEqual(h.sends[0][2],h.sends[1][2]);assert.equal(h.sends[1][0].stepRev,1);
});
test("건너뛰기는 별점 전송을 만들지 않고 다른 분석 결과에는 다시 묻는다",async()=>{
 const h=await harness();await h.api.answer(h.record.id,undefined,h.record);assert.deepEqual(await h.api.askedIds(),["record:read-1"]);await h.api.flushRatings(()=>({...h.record,stepRev:1}));assert.equal(h.sends.length,0);
});
test("저장 실패와 손상된 이전 큐를 성공으로 바꾸거나 덮어쓰지 않는다",async()=>{
 const h=await harness();h.failWrite(true);await assert.rejects(h.api.answer(h.record.id,input,h.record));h.failWrite(false);h.values.set("cooking-rating-v1","corrupt");await assert.rejects(h.api.answer(h.record.id,input,h.record));assert.equal(h.values.get("cooking-rating-v1"),"corrupt");
});

test("다른 계정으로 화면을 바꿔도 원본 분석의 계정 경계를 유지한다",async()=>{
 const h=await harness();h.record.stepRev=1;h.record.readOwnerSubject=h.owner;h.changeOwner("00000000-0000-4000-8000-000000000999");
 await h.api.answer(h.record.id,input,h.record);await h.api.flushRatings(()=>h.record);assert.equal(h.sends.length,0);h.changeOwner(h.owner);await h.api.flushRatings(()=>h.record);assert.equal(h.sends.length,1);
 assert.deepEqual(await h.api.savedQuality(h.record),input);
});
test("같은 기록의 두 분석 결과 평가는 서로 덮어쓰지 않는다",async()=>{
 const h=await harness();h.record.stepRev=1;await h.api.answer(h.record.id,input,h.record);await h.api.answer(h.record.id,{...input,segment_score:5},{...h.record,readId:"read-2",stepRev:2});
 await h.api.flushRatings(()=>({...h.record,readId:"read-2",stepRev:8}));assert.deepEqual(h.sends.map(x=>[x[0].readId,x[1].segment_score,x[0].stepRev]),[["read-1",2,1],["read-2",5,2]]);
});
test("다시 평가하면 가장 최근 평가가 보이고, 서버에는 새 평가가 하나 더 가며 지난 평가는 그대로다",async()=>{
 const h=await harness();h.record.stepRev=1;
 await h.api.answer(h.record.id,input,h.record);await h.api.flushRatings(()=>h.record);
 assert.equal(h.sends.length,1);assert.deepEqual(await h.api.savedQuality(h.record),input);
 const again={...input,segment_score:5,label_score:5};
 await h.api.answer(h.record.id,again,h.record);
 assert.deepEqual(await h.api.savedQuality(h.record),again,"the screen reads the latest rating");
 await h.api.flushRatings(()=>h.record);
 assert.deepEqual(h.sends.map(x=>[x[1].segment_score,x[1].label_score]),[[2,4],[5,5]],"both reached the server, in order");
 assert.notEqual(h.sends[0][2].nonce,h.sends[1][2].nonce,"a new rating id: the server adds a row and keeps the first");
});
