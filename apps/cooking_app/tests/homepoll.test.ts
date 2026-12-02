// S15P31E109-938 (QA 4회차 a3): 비행기 모드에서 홈 진행 카드가 마지막 상태("분석 중")를 계속 보여 주던 문제.
// 서버가 대답하지 않으면 카드는 남기되 "인터넷 연결을 확인하는 중이에요 · 마지막 확인 hh:mm"으로 바뀌고, 10초마다 다시 묻는다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { afterStatusError, cardWhenNoAnswer, clockText, HOME_OFFLINE_POLL_MS, HOME_POLL_MS, homePollMs, isGoingPhase, offlineCardText } from "../src/lib/homepoll";

const card = { recordId: "rec-1", owner: "me", checkedAt: 1 };

test("대답이 아예 없으면(연결 없음·시간 초과·Expo fetch 실패) 오프라인, 서버가 거절하면 예전처럼 카드를 내린다", () => {
  assert.equal(afterStatusError(new TypeError("Network request failed")), "offline");
  assert.equal(afterStatusError(new Error("fetch failed: UnknownHostException")), "offline");
  assert.equal(afterStatusError(Object.assign(new Error("timeout"), { status: 0 })), "offline");
  assert.equal(afterStatusError(Object.assign(new Error("분석 서버 오류(500)"), { status: 500 })), "drop");
  assert.equal(afterStatusError(new Error("원래 계정으로 다시 로그인해 주세요")), "drop");
});

test("보이던 같은 계정·같은 분석 카드만 오프라인으로 남기고, 모르는 카드는 지어내지 않는다", () => {
  assert.deepEqual(cardWhenNoAnswer(card, "me", "rec-1"), { ...card, offline: true });
  assert.deepEqual(cardWhenNoAnswer(card, "me"), { ...card, offline: true }, "토큰을 못 받아 분석 id를 모를 때도 계정이 같으면 남긴다");
  assert.equal(cardWhenNoAnswer(null, "me", "rec-1"), null, "앱을 오프라인으로 켰으면 카드 없음");
  assert.equal(cardWhenNoAnswer(card, "other", "rec-1"), null);
  assert.equal(cardWhenNoAnswer(card, null), null, "로그인이 없으면 카드 없음");
  assert.equal(cardWhenNoAnswer(card, "me", "rec-2"), null, "다른 분석의 카드는 남기지 않는다");
  const off = { ...card, offline: true };
  assert.equal(cardWhenNoAnswer(off, "me", "rec-1"), off, "이미 오프라인이면 같은 객체(다시 그리지 않음)");
});

test("오프라인 카드 글: 마지막 확인 시각을 hh:mm으로 쓴다", () => {
  const at = new Date(2026, 10, 17, 9, 5).getTime();
  assert.equal(clockText(at), "09:05");
  assert.deepEqual(offlineCardText("김치찌개", at), { title: "김치찌개 분석 상태를 지금은 확인할 수 없어요", sub: "인터넷 연결을 확인하는 중이에요 · 마지막 확인 09:05" });
  assert.equal(offlineCardText(undefined, null).sub, "인터넷 연결을 확인하는 중이에요");
  assert.match(offlineCardText(undefined, null).title, /^오늘의 요리 /);
});

test("다시 묻는 간격: 오프라인 10초, 진행 중 20초, 끝난 카드는 묻지 않는다", () => {
  assert.equal(homePollMs({ phase: "analysing", offline: true }), HOME_OFFLINE_POLL_MS);
  assert.equal(homePollMs({ phase: "analysing" }), HOME_POLL_MS);
  assert.equal(homePollMs({ phase: "ready" }), null);
  assert.equal(homePollMs({ phase: "ready", offline: true }), HOME_OFFLINE_POLL_MS);
  assert.equal(homePollMs(null), null);
  for (const p of ["uploading", "queued", "analysing", "publishing"] as const) assert.ok(isGoingPhase(p));
  for (const p of ["ready", "awaiting_steps", "failed", "cancelled"] as const) assert.ok(!isGoingPhase(p));
});

test("홈 카드가 이 규칙을 쓴다: 상태 질문에 시간 제한, 대답 없으면 오프라인 카드와 멈춘 그림", () => {
  const src = readFileSync(join(__dirname, "..", "src", "components", "AnalysisCards.tsx"), "utf8");
  assert.match(src, /abortAfter\(HOME_STATUS_WAIT_MS, \(\) => requestApi\(owner\)\.status\(requestId\)\)/);
  assert.match(src, /afterStatusError\(e\) === "offline"/);
  assert.match(src, /art=\{cut \? "warn" : phaseArt/);
  assert.match(src, /homePollMs\(/);
});
