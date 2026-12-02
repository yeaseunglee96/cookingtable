import { strict as assert } from "node:assert";
import { test } from "node:test";
import { analysisKey, estimatedAnalysis, pointersFor, reconcilePointer, savePointer, viewStatus, type AnalysisPointer, type RequestStatus } from "../src/lib/durableAnalysis";

const p: AnalysisPointer = { owner: "user-a", recordId: "r1", uploadId: "u1", inputRef: "media:u1", durationSeconds: 600, createdAt: "2026-11-13T00:00:00Z" };
const storage = () => { let value: string | null = null; return { getItem: async () => value, setItem: async (_: string, v: string) => { value = v; } }; };
const queued: RequestStatus = { request_id: "request-1", state: "queued", revision: 1 };

test("10분 사용자 가정은 순수 분석 200초로 표시하고 대기·업로드 시간을 더하지 않는다", () => {
  assert.deepEqual(estimatedAnalysis(600), { analysisSeconds: 200, lowSeconds: 200, highSeconds: 200, basis: "user_assumption" });
  assert.deepEqual(estimatedAnalysis(600, { low: 17, high: 29 }), { analysisSeconds: 200, lowSeconds: 170, highSeconds: 290, basis: "measured" });
});
test("계정별 주소만 복구하고 같은 키 재시도에서 새 작업을 만들지 않는다", async () => {
  const store = storage();
  await savePointer(store, p);
  let creates = 0;
  const api = { create: async (input: string, key: string) => { creates++; assert.equal(input, "media:u1"); assert.equal(key, analysisKey(p)); return queued; }, status: async (id: string) => { assert.equal(id, queued.request_id); return queued; } };
  assert.equal(await reconcilePointer(store, api, p, "user-b"), null);
  assert.deepEqual(await pointersFor(store, "user-b"), []);
  await reconcilePointer(store, api, p, "user-a");
  const [saved] = await pointersFor(store, "user-a");
  assert.equal(saved.requestId, queued.request_id);
  await reconcilePointer(store, api, saved, "user-a");
  assert.equal(creates, 1);
  await savePointer(store, p); // a late upload callback cannot erase the request address
  assert.equal((await pointersFor(store, "user-a"))[0].requestId, queued.request_id);
});
test("기존 영상 주소를 다른 업로드로 덮지 않는다", async () => {
  const store = storage(); await savePointer(store, p);
  await assert.rejects(savePointer(store, { ...p, uploadId: "u2", inputRef: "media:u2" }));
});
test("서버가 성공해도 요리 단계와 출처가 없으면 완료 화면을 열지 않는다", () => {
  const result = viewStatus({ ...queued, state: "succeeded", result: { analysis: { kind: "media-analysis-only" } } }, true);
  assert.equal(result.phase, "awaiting_steps");
  assert.equal(viewStatus({ ...queued, state: "running", progress: { completed_units: 1, total_units: 4 } }, true).percent, 25);
  assert.equal(viewStatus({ ...queued, state: "failed", error: { retryable: true }, allowed_actions: ["retry"] }, true).retryable, true);
});

test("S15P31E109-880: a video the server read as not cooking says so and offers no retry", () => {
  const v = viewStatus({ request_id: "r", state: "failed", revision: 2, allowed_actions: ["retry"], error: { code: "recipe_not_cooking", retryable: false } }, true);
  assert.equal(v.notCooking, true);
  assert.equal(v.retryable, false);
  assert.match(v.stage, /요리 영상이 아니에요/);
  assert.equal(viewStatus({ request_id: "r", state: "failed", revision: 2, error: { code: "recipe_process_uncertain" } }, true).notCooking, undefined);
});
