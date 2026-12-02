import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { noticeOpensSteps, shouldAutoOpenSteps } from "../src/lib/analysisNotificationRoute";
import { FOLLOW_SERVER_MS } from "../src/lib/bgnotice";

// S15P31E109-954: 영상을 올리고 떠난 사람이 알림을 누르면 검수(단계 확인) 화면부터 다시 시작한다
const ready = { open: "steps", phase: "ready", hasVideo: true, busy: false, already: false, saved: false };   // saved (S15P31E109-964): the record is not in 내 요리 yet

test("끝났어요 알림은 단계 확인으로, 멈췄어요 알림은 상태 화면으로 간다", () => {
  assert.equal(noticeOpensSteps({ request_id: "x", kind: "ready" }), true);
  assert.equal(noticeOpensSteps({ request_id: "x" }), true); // 종류가 없는 옛 서버의 알림은 끝났다는 알림뿐이었다
  assert.equal(noticeOpensSteps({ request_id: "x", kind: "failed" }), false);
});

test("상태 화면은 요청받았고 결과와 영상이 있을 때 한 번만 단계 확인을 연다", () => {
  assert.equal(shouldAutoOpenSteps(ready), true);
  assert.equal(shouldAutoOpenSteps({ ...ready, open: ["steps"] }), true);
  assert.equal(shouldAutoOpenSteps({ ...ready, open: undefined }), false);   // 홈 카드·뒤로 가기로 온 경우: 아무도 누르지 않은 화면을 열지 않는다(-891)
  assert.equal(shouldAutoOpenSteps({ ...ready, phase: "analysing" }), false);
  assert.equal(shouldAutoOpenSteps({ ...ready, phase: "failed" }), false);
  assert.equal(shouldAutoOpenSteps({ ...ready, hasVideo: null }), false);    // 영상 확인 전에는 기다린다
  assert.equal(shouldAutoOpenSteps({ ...ready, hasVideo: false }), false);   // 이 휴대폰에 영상이 없으면 이유를 보인다
  assert.equal(shouldAutoOpenSteps({ ...ready, busy: true }), false);
  assert.equal(shouldAutoOpenSteps({ ...ready, already: true }), false);      // 단계 확인에서 돌아와도 다시 열지 않는다
  assert.equal(shouldAutoOpenSteps({ ...ready, saved: true }), false);        // 이미 '내 요리'에 저장한 기록은 단계 확인을 새로 만들지 않는다(-964)
  assert.equal(shouldAutoOpenSteps({ ...ready, saved: null }), false);        // 기록장을 읽는 중이면 저장 여부를 모른다
});

test("안드로이드 앱은 업로드 뒤 서버를 3시간까지 따라간다", () => {
  assert.equal(FOLLOW_SERVER_MS, 3 * 60 * 60 * 1000);
});

test("화면 연결: 알림 탭은 open=steps를 붙이고, 상태 화면은 그 값을 읽어 한 번만 연다", () => {
  const layout = readFileSync(new URL("../src/app/_layout.tsx", import.meta.url), "utf8");
  assert.match(layout, /noticeOpensSteps\(response\.notification\.request\.content\.data\)\?\{requestId,open:"steps"\}:\{requestId\}/);
  const status = readFileSync(new URL("../src/app/analysis-status.tsx", import.meta.url), "utf8");
  assert.match(status, /shouldAutoOpenSteps\(\{open,phase:view\.phase,hasVideo,busy,already:autoOpened\.current,saved\}\)/);
  assert.match(status, /autoOpened\.current=true;\s*void openResult\(\);/);
  const send = readFileSync(new URL("../src/app/send.tsx", import.meta.url), "utf8");
  assert.match(send, /다 올라가면 이 화면을 닫아도 돼요/);
});
