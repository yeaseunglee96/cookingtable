// Login token keeper: one refresh at a time (auth-service ends the login when a used refresh token comes back).
import assert from "node:assert/strict";
import { test } from "node:test";
import { abortAfter, MARGIN_S, REFRESH_WAIT_MS, retryAfter401, tokenKeeper, type Fresh } from "../src/lib/authcore";

function fakeLogin(answers: (Fresh | null | Error)[]) {
  let calls = 0;
  const refresh = async () => {
    const a = answers[Math.min(calls++, answers.length - 1)];
    await new Promise((r) => setTimeout(r, 5));                       // the network takes a moment
    if (a instanceof Error) throw a;
    return a;
  };
  return { refresh, calls: () => calls };
}

test("many callers at once share one refresh", async () => {
  const f = fakeLogin([{ access_token: "t1", expires_in: 3600 }]);
  const k = tokenKeeper(f.refresh);
  const got = await Promise.all([k.token(), k.token(), k.token(), k.renew()]);
  assert.deepEqual(got, ["t1", "t1", "t1", "t1"]);
  assert.equal(f.calls(), 1);
});

test("keeps the token until a minute before it expires", async () => {
  let t = 0;
  const f = fakeLogin([{ access_token: "t1", expires_in: 3600 }, { access_token: "t2", expires_in: 3600 }]);
  const k = tokenKeeper(f.refresh, () => t);
  assert.equal(await k.token(), "t1");
  t = (3600 - MARGIN_S) * 1000 - 1;
  assert.equal(await k.token(), "t1");
  assert.equal(f.calls(), 1);
  t += 1;
  assert.equal(await k.token(), "t2");
  assert.equal(f.calls(), 2);
});

test("null means logged out; a failed refresh lets the next call try again", async () => {
  const f = fakeLogin([null, new Error("offline"), { access_token: "t3", expires_in: 3600 }]);
  const k = tokenKeeper(f.refresh);
  assert.equal(await k.token(), null);
  await assert.rejects(k.token(), /offline/);
  assert.equal(await k.token(), "t3");
  assert.equal(f.calls(), 3);
});

test("forget drops the token so the next call refreshes", async () => {
  const f = fakeLogin([{ access_token: "t1", expires_in: 3600 }, { access_token: "t2", expires_in: 3600 }]);
  const k = tokenKeeper(f.refresh);
  assert.equal(await k.token(), "t1");
  k.forget();
  assert.equal(await k.token(), "t2");
});

// S15P31E109-557: a 401 for a token we sent
function fakeCall(status: number) {
  const sentWith: (string | null)[] = [];
  const send = async (t: string | null) => { sentWith.push(t); return { status }; };
  return { send, sentWith };
}

test("a 401 gets one more try with the fresh token", async () => {
  const f = fakeCall(200);
  const out = await retryAfter401({ status: 401 }, "old", async () => "new", f.send);
  assert.deepEqual(f.sentWith, ["new"]);
  assert.equal(out.res.status, 200);
  assert.equal(out.token, "new");
});

test("when the refresh gives no token the 401 stands and nothing is sent again", async () => {
  const f = fakeCall(200);
  const first = { status: 401 };
  const out = await retryAfter401(first, "old", async () => null, f.send);
  assert.deepEqual(f.sentWith, []);          // no request with an empty owner id or "Bearer null"
  assert.equal(out.res, first);
  assert.equal(out.token, null);             // so the caller does not join again either
});

test("a retry that is 401 again hands back the fresh token, so the caller can join again once", async () => {
  const f = fakeCall(401);
  const out = await retryAfter401({ status: 401 }, "old", async () => "new", f.send);
  assert.equal(out.res.status, 401);
  assert.equal(out.token, "new");
});

test("an answer other than 401, or a call sent without a token, is left alone and nothing is refreshed", async () => {
  let renewed = 0;
  const renew = async () => { renewed++; return "new"; };
  const f = fakeCall(200);
  assert.equal((await retryAfter401({ status: 200 }, "old", renew, f.send)).token, "old");
  assert.equal((await retryAfter401({ status: 404 }, "old", renew, f.send)).res.status, 404);
  assert.equal((await retryAfter401({ status: 401 }, null, renew, f.send)).token, null);   // test server by X-Owner-Id: no login to renew
  assert.equal(renewed, 0);
  assert.deepEqual(f.sentWith, []);
});

// ---------- S15P31E109-733: a refresh that is never answered ----------
// The phone's fetch has no time limit (React Native's OkHttp client has connect/read/write timeouts of 0). Without a limit, one refresh that
// the network swallowed held the keeper's single shared refresh, and every request that needed a token waited behind it.
test("an answer in time passes through untouched, and one that arrives is not cut afterwards", async () => {
  assert.equal(await abortAfter(1000, async () => "t"), "t");
  await assert.rejects(abortAfter(1000, async () => { throw new Error("offline"); }), /offline/);
  let signal: AbortSignal | undefined, failedSignal: AbortSignal | undefined;
  const v = await abortAfter(30, async (s) => { signal = s; await new Promise((r) => setTimeout(r, 5)); return 1; });
  await assert.rejects(abortAfter(30, async (s) => { failedSignal = s; throw new Error("offline"); }), /offline/);   // a refusal or a lost connection that comes back quickly
  await new Promise((r) => setTimeout(r, 80));   // well past the limit
  assert.equal(v, 1);
  assert.equal(signal?.aborted, false, "the limit is on the wait for the answer, not on what follows it");
  assert.equal(failedSignal?.aborted, false, "no timer is left behind to abort a request that is already over");
});

test("a request that is never answered is aborted and settles as no answer (status 0)", async () => {
  let signal: AbortSignal | undefined;
  const never = (s?: AbortSignal) => { signal = s; return new Promise<string>(() => {}); };   // a native request that does not come back
  await assert.rejects(abortAfter(10, never), (e: { status?: number }) => e.status === 0);
  assert.equal(signal?.aborted, true, "the native request is told to stop, so it cannot go out later");
});

test("a refresh that is cut frees the keeper: the callers behind it are let go and the next call starts a new refresh", async () => {
  let calls = 0;
  const refresh = () => abortAfter(10, () => (++calls === 1 ? new Promise<Fresh | null>(() => {}) : Promise.resolve({ access_token: "t2", expires_in: 3600 })));
  const k = tokenKeeper(refresh);
  const behind = [k.token(), k.token(), k.renew()];   // three requests behind the one refresh the network swallowed
  for (const b of behind) await assert.rejects(b, (e: { status?: number }) => e.status === 0);
  assert.equal(calls, 1, "still one shared refresh");
  assert.equal(await k.token(), "t2", "not stuck behind the cut one");
  assert.equal(calls, 2);
});

test("the limit is long enough for a slow phone network and short enough to free the keeper within a retry", () => {
  assert.ok(REFRESH_WAIT_MS >= 10_000 && REFRESH_WAIT_MS <= 30_000, String(REFRESH_WAIT_MS));
});

// S15P31E109-881: a refresh answered after the wait limit is not lost; the rotated token still reaches the caller's store
test("waitButKeep hands a late answer to `late` and settles after it", async () => {
  const { waitButKeep } = await import("../src/lib/authcore");
  const stored: string[] = [];
  const run = waitButKeep(10, () => new Promise<string>((r) => setTimeout(() => r("rotated"), 40)), (v) => { stored.push(v); });
  await assert.rejects(run.answer, (e: { status?: number }) => e.status === 0);
  assert.deepEqual(stored, []);
  await run.settled;
  assert.deepEqual(stored, ["rotated"]);
});

test("waitButKeep answers in time and does not call `late`", async () => {
  const { waitButKeep } = await import("../src/lib/authcore");
  let lateCalls = 0;
  const run = waitButKeep(50, async () => "t1", () => { lateCalls++; });
  assert.equal(await run.answer, "t1");
  await run.settled;
  assert.equal(lateCalls, 0);
});

test("waitButKeep: a failed late request settles without calling `late`", async () => {
  const { waitButKeep } = await import("../src/lib/authcore");
  let lateCalls = 0;
  const run = waitButKeep(5, () => new Promise<string>((_, j) => setTimeout(() => j(new Error("net")), 20)), () => { lateCalls++; });
  await assert.rejects(run.answer);
  await run.settled;
  assert.equal(lateCalls, 0);
});
