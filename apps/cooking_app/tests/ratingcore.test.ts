// 평가 모달 (S15P31E109-528): when to ask, what is sent, and how a waiting rating is retried
import assert from "node:assert/strict";
import { test } from "node:test";
import { afterTry, answered, EMPTY, MAX_TRIES, outcomeOf, problemSteps, ready, REASONS, shouldAsk, toInput } from "../src/lib/ratingcore";
import { ratingBody } from "../src/lib/readtrail";

test("asks only once, and only about steps the AI made", () => {
  assert.equal(shouldAsk({ id: "a", origin: "read" }, []), true);
  assert.equal(shouldAsk({ id: "a", origin: "read" }, ["a"]), false);
  assert.equal(shouldAsk({ id: "a", origin: "manual" }, []), false);
  assert.equal(shouldAsk({ id: "a", origin: "sample", sample: true }, []), false);
  assert.equal(shouldAsk({ id: "a" }, []), false);   // records from before -511 have no origin
});

test("맘에 들어요 is 2 of 2 with no reasons; 아쉬워요 keeps known reasons and the note", () => {
  assert.deepEqual(toInput(true, ["label_wrong"], "메모"), { score: 2, scale: 2, reasons: [] });
  assert.deepEqual(toInput(false, ["label_wrong", "label_wrong", "nope", "extra_step"], "  볶기가 늦어요 "),
    { score: 1, scale: 2, reasons: ["label_wrong", "extra_step"], comment: "볶기가 늦어요" });
  assert.deepEqual(toInput(false, [], "   "), { score: 1, scale: 2, reasons: [] });
  for (const [code] of REASONS) assert.match(code, /^[a-z0-9_]{1,40}$/);   // the server's reason format
});

test("picked steps go out as number and seconds; 맘에 들어요 carries none", () => {
  const steps = [{ start: 0, end: 12 }, { start: 12, end: 30 }, { start: 30, end: 30 }];
  assert.deepEqual(problemSteps(steps, [1, 0, 1, 2, 7, -1, 0.5]), [{ index: 0, start_s: 0, end_s: 12 }, { index: 1, start_s: 12, end_s: 30 }]);
  const picked = problemSteps(steps, [1]);
  assert.deepEqual(toInput(false, ["label_wrong"], "", picked), { score: 1, scale: 2, reasons: ["label_wrong"], problem_steps: picked });
  assert.deepEqual(toInput(true, [], "", picked), { score: 2, scale: 2, reasons: [] });
  const body = ratingBody({ id: "r1", steps: [], origin: "read", readId: "11111111-1111-1111-1111-111111111111" }, toInput(false, [], "", picked), null);
  assert.deepEqual(body.problem_steps, picked);
  assert.equal("problem_steps" in ratingBody({ id: "r1", steps: [], origin: "read", readId: "11111111-1111-1111-1111-111111111111" }, toInput(false, [], ""), null), false);
});

test("a skip is remembered without anything to send; an answer replaces an older one for the same record", () => {
  let s = answered(EMPTY, "a");
  assert.deepEqual(s, { asked: ["a"], pending: [] });
  const input = toInput(false, ["missing_step"], "");
  s = answered(s, "b", { input, at: "2026-11-09T08:00:00.000Z", nonce: "n1" });
  s = answered(s, "b", { input, at: "2026-11-09T08:01:00.000Z", nonce: "n2" });
  assert.deepEqual(s.asked, ["a", "b"]);
  assert.equal(s.pending.length, 1);
  assert.equal(s.pending[0].nonce, "n2");
});

test("a retry sends the same rating: same client_rating_id and time", () => {
  const rec = { id: "r1", readId: "11111111-1111-1111-1111-111111111111", steps: [], stepRev: 2, origin: "read" as const };
  const input = toInput(true, [], "");
  const at = new Date("2026-11-09T08:00:00.000Z");
  const a = ratingBody(rec, input, "1.4.0", at, "abc"), b = ratingBody(rec, input, "1.4.0", at, "abc");
  assert.deepEqual(a, b);
  assert.equal(a.read_id, rec.readId);
  assert.equal(a.rated_revision, 2);
});

test("what happens to a waiting rating after a try", () => {
  const base = answered(EMPTY, "a", { input: toInput(true, [], ""), at: "t", nonce: "n" });
  assert.equal(afterTry(base, "a", "sent").pending.length, 0);
  assert.equal(afterTry(base, "a", "drop").pending.length, 0);
  assert.equal(afterTry(base, "a", "wait").pending[0].tries, 0);
  assert.equal(afterTry(base, "a", "retry").pending[0].tries, 1);
  let s = base;
  for (let i = 0; i < MAX_TRIES; i++) s = afterTry(s, "a", "retry");
  assert.equal(s.pending.length, 0);
  assert.equal(outcomeOf(0), "wait");     // not logged in / offline
  assert.equal(outcomeOf(404), "wait");   // the server has no ratings route yet
  assert.equal(outcomeOf(422), "drop");
  assert.equal(outcomeOf(503), "retry");
  assert.equal(ready({ stepRev: 1 }), true);
  assert.equal(ready({}), false);
});

test("구간 2점과 라벨 4점을 평균 없이 각각 보존하고 범위를 검증한다", async () => {
  const { qualityInput, shouldAskResult } = await import("../src/lib/ratingcore");
  const input = qualityInput(2, 4);
  assert.deepEqual(input, {rating_schema:"segment_label_v1",scale:5,segment_score:2,label_score:4});
  for (const value of [0, 6, 2.5, NaN]) assert.throws(() => qualityInput(value, 4));
  const r = {id:"r",readId:"read-a",origin:"read" as const,steps:[],stepRev:1};
  assert.equal(shouldAskResult(r,["r:read-a"]),false);
  assert.equal(shouldAskResult({...r,readId:"read-b"},["r:read-a"]),true);
  const body=ratingBody(r,input,null,new Date("2026-11-13T00:00:00Z"),"fixed");
  assert.equal(body.segment_score,2);assert.equal(body.label_score,4);assert.equal("score" in body,false);assert.equal(body.read_id,"read-a");
});

test("평가 창은 도착했을 때 열리지 않고, 카드로 넘어갈 때(단계를 본 뒤)나 버튼을 눌렀을 때만 열린다 (S15P31E109-760)", async () => {
  const { ratingDue } = await import("../src/lib/ratingcore");
  const read = { id: "r", readId: "read-a", origin: "read" as const };
  // arriving on the result screen: never, whatever the state
  assert.equal(ratingDue("arrive", read, [], false), false);
  assert.equal(ratingDue("arrive", read, [], true), false);
  // moving on to the card: only after looking at the steps, once per result
  assert.equal(ratingDue("card", read, [], true), true);
  assert.equal(ratingDue("card", read, [], false), false, "nothing was looked at: nothing to rate");
  assert.equal(ratingDue("card", read, ["r:read-a"], true), false, "already answered or skipped for this result");
  assert.equal(ratingDue("card", { ...read, readId: "read-b" }, ["r:read-a"], true), true, "a new result of the same record is asked again");
  // what is not a server reading is never asked
  assert.equal(ratingDue("card", { ...read, origin: "manual" as const }, [], true), false);
  assert.equal(ratingDue("card", { ...read, sample: true }, [], true), false);
  assert.equal(ratingDue("card", { id: "r", origin: "read" as const }, [], true), false, "no read_id");
  // the button always opens it for a server reading, even after an answer (the person asked)
  assert.equal(ratingDue("button", read, ["r:read-a"], false), true);
  assert.equal(ratingDue("button", { ...read, origin: "manual" as const }, [], false), false);
  assert.equal(ratingDue("button", { ...read, sample: true }, [], false), false);
});
