import { test } from "node:test";
import assert from "node:assert/strict";
import { createStorageBarrier } from "../src/lib/storageBarrier";
import { build } from "esbuild";
import Module from "node:module";
import path from "node:path";
const deferred = <T,>() => { let resolve!: (v:T)=>void; let reject!: (e:unknown)=>void; const promise=new Promise<T>((a,b)=>{resolve=a;reject=b}); return {promise,resolve,reject}; };
test("제한된 대기자가 포기해도 진행 중 쓰기는 장벽을 유지하고 뒤 쓰기는 순서대로 실행된다",async()=>{
 const gate=createStorageBarrier(), first=deferred<void>(), events:string[]=[];
 const a=gate.run(async()=>{events.push("first:start");await first.promise;events.push("first:end");return 1;});
 const b=gate.run(async()=>{events.push("second:start");return 2;});
 await Promise.resolve(); const timed=await Promise.race([b.then(()=>"wrong"),new Promise<string>(r=>setTimeout(()=>r("timeout"),10))]);
 assert.equal(timed,"timeout");assert.deepEqual(events,["first:start"]);assert.equal(gate.pending(),2);
 first.resolve();assert.equal(await a,1);assert.equal(await b,2);assert.deepEqual(events,["first:start","first:end","second:start"]);
});
test("실패한 작업은 장벽을 망가뜨리지 않고 다음 쓰기를 진행한다",async()=>{
 const gate=createStorageBarrier();const a=gate.run(async()=>{throw Error("storage");});const b=gate.run(async()=>"saved");await assert.rejects(a);assert.equal(await b,"saved");
});
async function loadStore(){
 const mocks:Record<string,string>={"@react-native-async-storage/async-storage":'export default globalThis.__storageMock',"expo-file-system":'export class Directory {} export class File {} export const Paths={document:""}',"react-native":'export const Platform={OS:"web"}'};
 const built=await build({entryPoints:[path.resolve("src/lib/store.ts")],bundle:true,platform:"node",format:"cjs",write:false,plugins:[{name:"mocks",setup(b){b.onResolve({filter:/.*/},a=>mocks[a.path]?{path:a.path,namespace:"mock"}:null);b.onLoad({filter:/.*/,namespace:"mock"},a=>({contents:mocks[a.path],loader:"js"}));}}]});
 const m=new Module(path.resolve("test-store.cjs"),module) as NodeModule & {_compile:(s:string,p:string)=>void};m.filename=path.resolve("test-store.cjs");m._compile(built.outputFiles[0].text,m.filename);return m.exports as typeof import("../src/lib/store");
}
test("늦은 전체 저장 뒤 다음 편집이 이기고 확인 읽기는 두 저장 뒤에 실행된다",async()=>{
 const first=deferred<void>(), events:string[]=[];let raw:string|null=null,calls=0;
 (globalThis as any).__storageMock={setItem:async(_k:string,v:string)=>{calls++;const index=calls;events.push(`write${index}:start`);if(index===1)await first.promise;raw=v;events.push(`write${index}:end`);},getItem:async()=>{events.push("read");return raw;}};
 const store=await loadStore();const initial={records:[],points:0,markDefault:true,badges:[],missions:[],remind:{on:false,hour:18},pending:[],deleted:[],deleting:[]} as any;
 const a=store.save({...initial,points:1}),b=store.save({...initial,points:2}),read=store.loadStrict();await new Promise(r=>setTimeout(r,10));assert.deepEqual(events,["write1:start"]);
 first.resolve();assert.equal(await a,true);assert.equal(await b,true);assert.equal((await read).points,2);assert.deepEqual(events,["write1:start","write1:end","write2:start","write2:end","read"]);
});
test("쓰기 실패는 false이고 확인 읽기 오류는 빈 데이터가 아니라 오류다",async()=>{
 (globalThis as any).__storageMock={setItem:async()=>{throw Error("quota")},getItem:async()=>{throw Error("blocked")}};
 const store=await loadStore();assert.equal(await store.save({} as any),false);await assert.rejects(store.loadStrict(),/blocked/);
});
