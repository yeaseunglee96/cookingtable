import assert from "node:assert/strict";
import { test } from "node:test";
import { RESEND_PAUSES_MS, auditBatches, isWaiting, nextPending, recoveryState, refusedAgain, resendDue, resendPause, resendVerdict, secondRoundRow, waitingFollowups, waitingReviews } from "../src/lib/reviewaudit";

test("반복 수정은 순서를 유지하며 백 건씩 나눈다", () => {
  const edits = Array.from({ length: 201 }, (_, i) => i);
  const batches = auditBatches(edits);
  assert.deepEqual(batches.map(x => x.length), [100, 100, 1]);
  assert.deepEqual(batches.flat(), edits);
  assert.deepEqual(auditBatches([]), []);
});
test("오프라인에서 연속 확인한 경우 이전 확인부터 재전송한다", () => {
  const rows = [{ id: 1, completion: { sent: true } }, { id: 2, completion: { sent: false } }, { id: 3, completion: { sent: false } }];
  assert.equal(nextPending(rows)?.id, 2);
  rows[1].completion.sent = true;
  assert.equal(nextPending(rows)?.id, 3);
  rows[2].completion.sent = true;
  assert.equal(nextPending(rows)?.id, 3);
});

test("저널 저장 뒤 초안 반영 전에 종료되면 저장된 변경을 복구한다", () => {
  const before = [{ label: "자르기", start_s: 0, end_s: 5 }];
  const after = [{ label: "썰기", start_s: 0, end_s: 5 }];
  assert.equal(recoveryState(before, before, after), "restore");
  assert.equal(recoveryState(after, before, after), "current");
  assert.equal(recoveryState([{ label: "다름", start_s: 0, end_s: 5 }], before, after), "conflict");
});
test("S15P31E109-852: 보내지 못한 확인 완료, 사유, 다시 판독 요청이 남은 검수만 기다리는 것으로 본다", () => {
  assert.equal(isWaiting({ completion: { sent: false } }), true);
  assert.equal(isWaiting({ completion: { sent: true } }), false);
  assert.equal(isWaiting({ pendingPreviousClientId: "review-1" }), true);
  assert.equal(isWaiting({ feedback: [{ sent: true, relabel: true, requestSent: false }] }), true);
  assert.equal(isWaiting({ feedback: [{ sent: true, relabel: true, requestSent: true }] }), false);
  assert.equal(isWaiting({}), false);   // 결과 화면을 보기만 한 검수는 보낼 것이 없다
});
test("S15P31E109-852: 다시 보낼 기록과 판독은 처음 나온 순서대로 한 번씩, 손님 판독은 빼고 고른다", () => {
  const rows = [
    { recordId: "a", readId: "r1", completion: { sent: true } },
    { recordId: "b", readId: "r2", completion: { sent: false } },
    { recordId: "a", readId: "r1", pendingPreviousClientId: "x" },
    { recordId: "b", readId: "r2", feedback: [{ sent: false }] },
    { recordId: "c", completion: { sent: false } },
    { recordId: "a", readId: "r0", completion: { sent: false } },
  ];
  assert.deepEqual(waitingReviews(rows), [{ recordId: "b", readId: "r2" }, { recordId: "a", readId: "r1" }, { recordId: "a", readId: "r0" }]);
  assert.deepEqual(waitingReviews([{ recordId: "a", readId: "r1", completion: { sent: true } }]), []);
});

// ---------- S15P31E109-857 ----------
const MIN = 60_000;
test("S15P31E109-857: 거절된 기록의 간격은 1분, 5분, 30분, 2시간으로 늘고 마지막 값이 반복된다", () => {
  assert.deepEqual(RESEND_PAUSES_MS, [MIN, 5 * MIN, 30 * MIN, 120 * MIN]);
  assert.deepEqual([1, 2, 3, 4, 5, 9].map(resendPause), [MIN, 5 * MIN, 30 * MIN, 120 * MIN, 120 * MIN, 120 * MIN]);
  assert.equal(resendPause(0), MIN);   // 횟수가 0 이하여도 가장 짧은 간격
  let state = refusedAgain(undefined, 1000, { status: 422, code: "bad_request" });
  assert.deepEqual(state, { tries: 1, until: 1000 + MIN, status: 422, code: "bad_request" });
  state = refusedAgain(state, 5000, { status: 500 });
  assert.deepEqual(state, { tries: 2, until: 5000 + 5 * MIN, status: 500 });   // 코드는 이번 거절의 것만 담는다
  for (let i = 0; i < 6; i++) state = refusedAgain(state, 0, {});
  assert.equal(state.until, 120 * MIN);   // 너무 오래 기다리게 하지 않는다
});
test("S15P31E109-857: 거절된 적이 없거나 간격이 지났으면 보내고, 시계를 뒤로 돌려도 가장 긴 간격보다 오래 기다리지 않는다", () => {
  const refusal = refusedAgain(undefined, 10_000, { status: 422 });
  assert.equal(resendDue(undefined, 0), true);
  assert.equal(resendDue(refusal, 10_000 + MIN - 1), false);
  assert.equal(resendDue(refusal, 10_000 + MIN), true);
  assert.equal(resendDue(refusal, 10_000 + MIN + 1), true);
  assert.equal(resendDue(refusal, 10_000 - 3 * 60 * MIN), true);   // 시계가 3시간 뒤로 갔다: 2시간 넘게 기다리게 하지 않는다
  assert.equal(resendDue(refusal, 10_000 - 5 * MIN), false);       // 조금 뒤로 간 것은 간격 안이다
});
test("S15P31E109-857: 실패의 종류 — 닿지 못함은 멈추고, 상태 코드가 있는 거절은 간격을 두고, 앱이 보류한 것과 로그인 문제는 건너뛴다", () => {
  const abort = Object.assign(new Error("Aborted"), { name: "AbortError" });
  const timeout = Object.assign(new Error("timeout"), { name: "TimeoutError" });
  for (const e of [new TypeError("Network request failed"), new Error("fetch failed: ECONNRESET"), Object.assign(new Error("앱 서비스 시간 초과"), { status: 0 }), abort, timeout]) assert.equal(resendVerdict(e), "unreachable");
  for (const status of [400, 404, 409, 410, 422, 429, 500, 503]) assert.equal(resendVerdict(Object.assign(new Error(`앱 서비스 오류(${status})`), { status })), "refused");
  for (const status of [401, 403]) assert.equal(resendVerdict(Object.assign(new Error(`앱 서비스 오류(${status})`), { status })), "held");   // 로그인이 바뀌면 바로 풀린다
  for (const e of [new Error("이전에 확인한 영상과 원본이 달라요"), new Error("요청한 계정으로 로그인해 주세요"), null, undefined, "문자열"]) assert.equal(resendVerdict(e), "held");
});
test("S15P31E109-857: 후속 답변과 다시 나누기 요청이 남은 기록과 판독만, 같은 기록은 마지막 줄 기준으로 한 번씩 고른다", () => {
  const open = { reviewId: "rv", ownerId: "me", feedback: [{ relabel: true, requestSent: true }] };
  const rows = [
    { recordId: "a", readId: "r1", ...open, followups: [{ resultEventId: "e0", satisfaction: "satisfied" as const }] },   // 같은 기록의 이전 줄: 마지막 줄만 본다
    { recordId: "a", readId: "r1", ...open, followups: [{ resultEventId: "e1", satisfaction: "satisfied" as const, sent: true }, { resultEventId: "e2", satisfaction: "dissatisfied" as const }],
      repeatRequests: [{ resultEventId: "e2", comment: "다시 나눠 주세요" }, { resultEventId: "e1", comment: "이미 접수", requestEventId: "ev" }] },
    { recordId: "b", readId: "r2", ...open, followup: { resultEventId: "x", satisfaction: "satisfied" as const } },   // 예전 형식: 답변 하나
    { recordId: "c", readId: "r3", followups: [{ resultEventId: "y", satisfaction: "satisfied" as const }] },            // 서버 검수가 열리지 않았다: 보낼 수 없다
    { recordId: "d", readId: "r4", ...open, followups: [{ resultEventId: "z", satisfaction: "satisfied" as const, sent: true }], repeatRequests: [{ resultEventId: "z", comment: "끝", requestEventId: "ev2" }] },   // 다 들어갔다
    { recordId: "e", ...open, followups: [{ resultEventId: "w", satisfaction: "satisfied" as const }] },                   // 판독이 없다
  ];
  assert.deepEqual(waitingFollowups(rows), [
    { recordId: "a", readId: "r1", answers: [{ resultEventId: "e2", satisfaction: "dissatisfied" }], requests: [{ resultEventId: "e2", comment: "다시 나눠 주세요" }] },
    { recordId: "b", readId: "r2", answers: [{ resultEventId: "x", satisfaction: "satisfied" }], requests: [] },
  ]);
  assert.equal(secondRoundRow(rows, "a", "r1"), rows[1]);
  assert.equal(secondRoundRow(rows, "c", "r3"), undefined);
  assert.equal(secondRoundRow(rows, "a", "other"), undefined);
  assert.deepEqual(waitingFollowups([]), []);
});
