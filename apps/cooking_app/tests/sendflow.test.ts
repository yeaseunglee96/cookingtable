import { test } from "node:test";
import assert from "node:assert/strict";
import { mmssKo, progressOf, remainingText, screenOffStopsSend, stopReason } from "../src/lib/sendflow";
import { abortAfter } from "../src/lib/authcore";

test("진행 문구를 하나의 큰 숫자로 바꾼다", () => {
  assert.deepEqual(progressOf(""), { phase: "start", pct: 0 });
  assert.deepEqual(progressOf("원본 확인 중… 50%"), { phase: "check", pct: 5 });
  assert.deepEqual(progressOf("원본 영상을 올리는 중…"), { phase: "upload", pct: 10 });
  assert.deepEqual(progressOf("원본 영상 올리는 중… 100%"), { phase: "upload", pct: 98 });
  assert.deepEqual(progressOf("분석 요청 중…"), { phase: "request", pct: 99 });
  // 숫자는 0~100 밖으로 나가지 않는다
  assert.equal(progressOf("원본 영상 올리는 중… 250%").pct, 98);
});

test("남은 시간은 충분히 지켜본 뒤에만 말한다", () => {
  assert.equal(remainingText(null, { t: 10_000, pct: 50 }), null);
  assert.equal(remainingText({ t: 0, pct: 10 }, { t: 5_000, pct: 30 }), null);      // 8초 전
  assert.equal(remainingText({ t: 0, pct: 10 }, { t: 60_000, pct: 11 }), null);     // 2점 미만
  assert.equal(remainingText({ t: 0, pct: 10 }, { t: 60_000, pct: 40 }), "약 2분 남았어요");   // 30점/60초 → 60점 남음 120초
  assert.equal(remainingText({ t: 0, pct: 10 }, { t: 10_000, pct: 90 }), "1분 안에 끝나요");
  assert.equal(remainingText({ t: 0, pct: 10 }, { t: 600_000, pct: 12 }), "1시간 넘게 걸릴 수 있어요");
  assert.equal(remainingText({ t: 0, pct: 10 }, { t: 60_000, pct: 99 }), null);
});

test("멈춘 이유를 화면 꺼짐·연결 끊김·그 밖으로 나눈다", () => {
  assert.equal(stopReason("Load failed", true).title, "보내기가 잠시 멈췄어요");
  assert.equal(stopReason("TypeError: Load failed", false).title, "인터넷 연결이 끊겼어요");
  assert.equal(stopReason("Failed to fetch", false).title, "인터넷 연결이 끊겼어요");
  assert.equal(stopReason("원본 영상 확인 결과가 달라요", false).title, "보내기가 멈췄어요");
});

test("영상 길이를 한국어로", () => {
  assert.equal(mmssKo(205), "3분 25초");
  assert.equal(mmssKo(180), "3분");
  assert.equal(mmssKo(42), "42초");
  assert.equal(mmssKo(4360), "1시간 12분");
});

// S15P31E109-888: the Android app keeps the original going with the screen off (keep-alive service, S15P31E109-795); a web page and iOS are paused
test("화면을 끄지 말라는 안내는 화면이 꺼지면 정말 멈추는 곳(웹·iOS)에만 보인다", () => {
  assert.equal(screenOffStopsSend("android"), false);
  assert.equal(screenOffStopsSend("web"), true);
  assert.equal(screenOffStopsSend("ios"), true);
});

// S15P31E109-976: the capabilities question of S15P31E109-968 runs under authcore.abortAfter, whose "no answer in time" error says "timeout". The web 보내기 screen tells a stopped
// send by that message (send.tsx), and it did not know "timeout": it said "보내기가 멈췄어요" where the 분석 screen (uploadfail.failView) says the connection dropped.
test("앱의 시간 제한 오류(timeout)는 연결 끊김으로 알린다", async () => {
  const e = await abortAfter(5, () => new Promise<never>(() => {})).catch((x: unknown) => x) as { status?: number; message?: string };
  assert.equal(e.status, 0, "답이 아예 없는 오류");
  assert.equal(stopReason(String(e.message), false).title, "인터넷 연결이 끊겼어요");
  assert.equal(stopReason("timeout", false).title, "인터넷 연결이 끊겼어요");
  assert.equal(stopReason("Error: timeout", true).title, "보내기가 잠시 멈췄어요", "화면이 꺼졌던 경우가 먼저");
  // 이미 나눠 둔 것은 그대로
  assert.equal(stopReason("Network request failed", false).title, "인터넷 연결이 끊겼어요");
  assert.equal(stopReason("원본 영상 확인 결과가 달라요", false).title, "보내기가 멈췄어요");
});
