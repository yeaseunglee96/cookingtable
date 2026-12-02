// S15P31E109-938 QA: 인스타그램 게시가 여러 번 눌러야 올라감. 11/17 운영 기록에서 실패 세 번은 모두 app-service가 배포로 다시 켜지는 27초 동안
// nginx가 낸 502(HTML)였다. 그런 답만 골라 기다렸다 다시 보내고, 서버가 직접 낸 거절(JSON)과 504는 다시 보내지 않는다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { GATEWAY_WAITS_MS, isGatewayHiccup, retryGateway } from "../src/lib/gatewayretry";
import { refusal } from "../src/lib/joincore";

const html502 = { status: 502, json: async () => JSON.parse("<html><head><title>502 Bad Gateway</title></head></html>") };
const spring502 = { status: 502, json: async () => ({ timestamp: "2026-11-17T02:00:30Z", status: 502, error: "Bad Gateway", path: "/api/app/v1/publish/instagram/reel" }) };

test("서버 앞단(nginx)의 502·503만 '서버가 잠깐 없음'으로 본다", async () => {
  assert.equal(isGatewayHiccup(await refusal(html502)), true, "nginx HTML 502: 요청이 서버에 닿지 않았다");
  assert.equal(isGatewayHiccup(await refusal({ ...html502, status: 503 })), true);
  assert.equal(isGatewayHiccup(await refusal(spring502)), false, "서버가 직접 낸 502(인스타그램 거절)는 JSON이라 code가 있다");
  assert.equal(isGatewayHiccup(await refusal({ ...html502, status: 504 })), false, "504는 서버가 아직 처리 중일 수 있다");
  assert.equal(isGatewayHiccup({ status: 428 }), false);
  assert.equal(isGatewayHiccup(Object.assign(new Error("network"), { status: 0 })), false);
  assert.equal(isGatewayHiccup(null), false);
});

test("배포로 서버가 다시 켜지는 동안: 기다렸다 다시 보내 한 번 누름으로 올라간다", async () => {
  let calls = 0;
  const waited: number[] = [];
  const notes: number[] = [];
  const out = await retryGateway(async () => {
    calls++;
    if (calls < 3) throw await refusal(html502);
    return { url: "https://www.instagram.com/reel/x/" };
  }, (n) => notes.push(n), async (ms) => { waited.push(ms); });
  assert.equal(out.url, "https://www.instagram.com/reel/x/");
  assert.equal(calls, 3);
  assert.deepEqual(waited, GATEWAY_WAITS_MS.slice(0, 2));
  assert.deepEqual(notes, [1, 2]);
  assert.ok(GATEWAY_WAITS_MS.reduce((a, b) => a + b, 0) >= 27_000 + 10_000, "11/17에 서버가 다시 켜지는 데 27초 걸렸다: 그보다 넉넉히 기다린다");
});

test("인스타그램이 거절한 것·끝내 서버가 안 돌아온 것은 그대로 실패로 알린다", async () => {
  let calls = 0;
  await assert.rejects(retryGateway(async () => { calls++; throw await refusal(spring502); }, () => {}, async () => {}), (e: { status?: number }) => e.status === 502);
  assert.equal(calls, 1, "인스타그램 거절은 다시 보내지 않는다");
  calls = 0;
  await assert.rejects(retryGateway(async () => { calls++; throw await refusal(html502); }, () => {}, async () => {}), (e) => isGatewayHiccup(e));
  assert.equal(calls, GATEWAY_WAITS_MS.length + 1, "기다린 횟수만큼만 다시 보낸다");
});

test("화면: 게시·스토리 모두 재시도로 감싸고, 연결 직후 바로 올리며, 앞단 502는 '인스타그램이 받지 않았어요'라고 하지 않는다", () => {
  const src = readFileSync(join(__dirname, "..", "src", "components", "InstagramPublish.tsx"), "utf8");
  assert.equal((src.match(/retryGateway\(/g) || []).length, 2);
  assert.match(src, /if \(fresh\.connected\) await go\(fresh\)/);
  assert.match(src, /failMsg\(code, isGatewayHiccup\(e\)\)/);
  assert.match(src, /onPress=\{\(\) => go\(\)\}/, "버튼이 누름 이벤트를 상태로 넘기지 않는다");
});
