import { strict as assert } from "node:assert";
import { test } from "node:test";
import { canOpenNotificationResult, requestFromNotice } from "../src/lib/analysisNotificationRoute";
import type { AnalysisPointer, RequestStatus } from "../src/lib/durableAnalysis";

const id="e15221f1-5167-4d91-bcbd-ac553f9d92bc";
const p:AnalysisPointer={owner:"alice",recordId:"r1",uploadId:"u1",requestId:id,durationSeconds:600,createdAt:"2026-11-13T00:00:00Z"};
test("알림 탭은 현재 계정이 보관한 요청만 연다",()=>{
  assert.equal(requestFromNotice({request_id:id},"alice",[p]),id);
  assert.equal(requestFromNotice({request_id:id},"bob",[p]),null);
  assert.equal(requestFromNotice({request_id:"not-an-id"},"alice",[p]),null);
});
test("영상 분석만 성공한 상태는 결과 화면으로 보내지 않는다",()=>{
  const base:RequestStatus={request_id:id,revision:2,state:"succeeded",result:{analysis:{kind:"media-analysis-only"}}};
  assert.equal(canOpenNotificationResult(base),false);
  assert.equal(canOpenNotificationResult({...base,result:{analysis:{source_request_id:id,read_id:id,analyzer:"pipeline-v1",steps:[{start:0,end:10,label:"볶기"}]}}}),true);
});
