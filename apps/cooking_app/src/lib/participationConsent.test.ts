import { strict as assert } from "node:assert";
import { test } from "node:test";
import { consentDestination, consentEventBody, needsChoice, type ConsentPolicy } from "./participationConsent";
const policy = (): ConsentPolicy => ({ policy_version: "v2", purposes: [
  { purpose: "testimonial_use", policy_text: "후기", state: "unanswered" },
  { purpose: "video_use", policy_text: "영상", state: "withdrawn" },
] });
test("미응답과 구버전 동의만 다시 선택하고 철회는 유지", () => {
  const p = policy(); assert.deepEqual(needsChoice(p).map(x => x.purpose), ["testimonial_use"]);
  p.purposes[0] = { ...p.purposes[0], state: "granted", last_event: { policy_version: "v1" } };
  assert.equal(needsChoice(p).length, 1);
  p.purposes[0].last_event = { policy_version: "v2" }; assert.equal(needsChoice(p).length, 0);
});
test("불완전한 정책 응답은 통과하지 않음", () => {
  const p = policy(); p.purposes.pop(); assert.throws(() => needsChoice(p));
  const q = policy(); q.purposes[0].policy_text = ""; assert.throws(() => needsChoice(q));
});
test("복귀 경로는 앱 내부만 허용", () => {
  assert.equal(consentDestination("/reviewqueue"), "/reviewqueue");
  assert.equal(consentDestination("//evil.example"), "/");
  assert.equal(consentDestination("/usage-consent"), "/");
});


test("동의 전송은 목적을 URL에만 두고 서버 허용 필드와 같은 키를 재사용한다", () => {
  const event = { purpose: "testimonial_use" as const, state: "granted" as const, policy_version: "v1", client_event_id: "fixture-1" };
  assert.deepEqual(consentEventBody(event), { state: "granted", policy_version: "v1", client_event_id: "fixture-1" });
  assert.deepEqual(consentEventBody(event), consentEventBody(event));
});
