// S15P31E109-766 (QA C-14): a logout in airplane mode ended the login on the phone only.
import assert from "node:assert/strict";
import { test } from "node:test";
import { addPending, finishAll, finished, LATER_NOTE, logoutLine, MAX_PENDING, stillPending } from "../src/lib/logoutcore";

test("any answer from the login service ends the matter, except busy and its own failure; no answer does not", () => {
  for (const s of [200, 204, 400, 401, 404]) assert.equal(finished(s), true, String(s));
  for (const s of [0, 429, 500, 502, 503]) assert.equal(finished(s), false, String(s));
});

test("the QA case: offline the logout is kept, and once online it is sent and nothing is left", async () => {
  // airplane mode: the logout got no answer, so the token is kept
  const kept = addPending([], "rt-A");
  const offline = await finishAll(kept, async () => 0);
  assert.deepEqual(offline, { done: [], left: ["rt-A"] });
  // connected again: the login service answers 204 and the kept token goes
  const sent: string[] = [];
  const online = await finishAll(kept, async (t) => { sent.push(t); return 204; });
  assert.deepEqual(sent, ["rt-A"]);
  assert.deepEqual(stillPending(kept, online.done), []);
});

test("offline, sending stops at the first logout without an answer instead of waiting for each one", async () => {
  let calls = 0;
  const r = await finishAll(["a", "b", "c"], async () => { calls++; return 0; });
  assert.equal(calls, 1);
  assert.deepEqual(r.left, ["a", "b", "c"]);
});

test("a throw counts as no answer, and the server's own failure is tried again later", async () => {
  const r = await finishAll(["a", "b", "c"], async (t) => { if (t === "b") throw new TypeError("Network request failed"); return 204; });
  assert.deepEqual(r, { done: ["a"], left: ["b", "c"] });
  const busy = await finishAll(["a"], async () => 503);
  assert.deepEqual(busy.left, ["a"]);
});

test("a logout added while a round was sending is kept", () => {
  assert.deepEqual(stillPending(["a", "b", "new"], ["a", "b"]), ["new"]);
});

test("the same token is kept once, and only the last few are kept", () => {
  assert.deepEqual(addPending(["a", "b"], "a"), ["b", "a"]);
  const many = Array.from({ length: MAX_PENDING + 2 }, (_, i) => `t${i}`).reduce<string[]>((l, t) => addPending(l, t), []);
  assert.equal(many.length, MAX_PENDING);
  assert.equal(many[many.length - 1], `t${MAX_PENDING + 1}`);
});

test("the settings line says when the server part comes later", () => {
  assert.equal(logoutLine("done"), "로그아웃했어요");
  assert.match(logoutLine("later"), /인터넷에 연결되면 서버에서도 로그인을 끝낼게요/);
  assert.equal(LATER_NOTE, "인터넷에 연결되면 서버에서도 로그인을 끝낼게요");   // the toast's second line
});
