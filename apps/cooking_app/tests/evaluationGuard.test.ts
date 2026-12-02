import { test } from "node:test"; import assert from "node:assert/strict";
import { evaluationKey, evaluationRunning, runEvaluation } from "../src/lib/evaluationGuard";
const deferred=<T,>()=>{let resolve!:(x:T)=>void;const promise=new Promise<T>(r=>{resolve=r});return {promise,resolve};};
test("기한이 끝나면 화면은 풀리지만 실제 작업이 멈춰 있는 키는 재실행하지 않는다",async()=>{
 const key=evaluationKey("record","camp"),waiting=deferred<void>(),events:string[]=[];
 const a=runEvaluation(key,10,async g=>{await waiting.promise;g.check();events.push("late network");});
 await assert.rejects(a,/시간/);assert.equal(evaluationRunning(key),true);
 await assert.rejects(runEvaluation(key,10,async()=>{}),/이전 작업/);
 waiting.resolve();await new Promise(r=>setTimeout(r,0));assert.equal(evaluationRunning(key),false);assert.equal(events.length,0);
 await runEvaluation(key,100,async()=>{events.push("retry")});assert.deepEqual(events,["retry"]);
});
test("다른 기록은 독립적이며 같은 문자열 연결의 충돌을 피한다",async()=>{
 const a=evaluationKey("bc","a"),b=evaluationKey("c","ab");assert.notEqual(a,b);const hold=deferred<void>();const first=runEvaluation(a,100,async()=>hold.promise);assert.equal(await runEvaluation(b,100,async()=>2),2);hold.resolve();await first;
});
test("웹 잠금이 다른 탭에 있으면 작업을 시작하지 않고 지원하지 않으면 안전하게 중단한다",async()=>{const g=globalThis as any, oldDocument=g.document, oldNavigator=Object.getOwnPropertyDescriptor(g,"navigator");g.document={};let calls=0;Object.defineProperty(g,"navigator",{configurable:true,value:{product:'Gecko',locks:{request:async(_key:any,_opt:any,cb:any)=>cb(null)}}});try{await assert.rejects(runEvaluation('web-record',100,async()=>{calls++}),/다른 화면/);assert.equal(calls,0);Object.defineProperty(g,"navigator",{configurable:true,value:{product:'Gecko'}});await assert.rejects(runEvaluation('web-record',100,async()=>{calls++}),/브라우저/);assert.equal(calls,0);}finally{if(oldDocument===undefined)delete g.document;else g.document=oldDocument;if(oldNavigator)Object.defineProperty(g,'navigator',oldNavigator);else delete g.navigator;}});
