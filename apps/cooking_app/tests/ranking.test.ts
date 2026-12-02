// Weekly ranking: score from this week's records and missions, ordering, gap to the next place.
// S15P31E109-715: when the server's ranking cannot be had the screen says why instead of showing example players.
import assert from "node:assert/strict";
import { test } from "node:test";
import { isNoLogin, noLoginError } from "../src/lib/authcore";
import { noAnswer } from "../src/lib/netfail";
import { askPlace, cardRankLine, failureOrSample, rankedRows, rankingFailure, rankRows, rankView, samplePlace, serverPlace, timeLeft, toNext, weeklyCount, withTimeout } from "../src/lib/ranking";
import type { Rec } from "../src/lib/types";

const rec = (date: string, extra: Partial<Rec> = {}): Rec => ({ id: date + Math.random(), dish: "라면", date, duration: 60, train: false, mark: false, mime: "video/mp4", steps: [{ label: "a", start: 0, end: 60 }], ...extra });
const wed = new Date(2026, 9, 28, 12);

test("only this week's records count, one each (S15P31E109-922: dishes, not points)", () => {
  assert.equal(weeklyCount([rec("2026-10-27"), rec("2026-10-28"), rec("2026-10-20")], wed), 2);
});

test("fixes and the share mark add nothing; the sample is not counted", () => {
  const r = rec("2026-10-28", { mark: true, steps: [{ label: "a", start: 0, end: 30, edited: true }, { label: "b", start: 30, end: 60 }] });
  assert.equal(weeklyCount([r, rec("2026-10-28", { sample: true })], wed), 1);
});

test("I am placed by score and ties put me first", () => {
  const others = [{ name: "a", score: 300 }, { name: "b", score: 100 }];
  assert.equal(rankRows(200, others).find((r) => r.me)!.rank, 2);
  assert.equal(rankRows(300, others).find((r) => r.me)!.rank, 1);
  assert.equal(toNext(rankRows(200, others)), 101);
  assert.equal(toNext(rankRows(999, others)), 0);
});

test("the week closes next Monday at midnight", () => {
  assert.equal(timeLeft(new Date(2026, 9, 28, 19, 0)), "4일 5시간 남음");   // Wednesday 19:00
  assert.equal(timeLeft(new Date(2026, 10, 1, 21, 30)), "2시간 남음");      // Sunday 21:30
});

// ---------- S15P31E109-715: the server's ranking cannot be had ----------
const OFFLINE_TITLE = "인터넷에 연결되지 않아 순위를 불러오지 못했어요";
const err = (status: number) => Object.assign(new Error(`앱 서비스 오류(${status})`), { status });

test("a lost connection says so plainly, however it shows up", () => {
  const lost = [
    new TypeError("Network request failed"),                                            // fetch on the phone
    new TypeError("Failed to fetch"),                                                   // fetch in a browser
    Object.assign(new Error("network"), { status: 0 }),                                 // the XMLHttpRequest path, and withTimeout
    noLoginError(),                                                                     // no token to ask with: a signed-in phone offline (the screen asks hasLogin first)
  ];
  for (const e of lost) {
    const f = rankingFailure(e);
    assert.equal(f.kind, "offline");
    assert.equal(f.title, OFFLINE_TITLE);
    assert.match(f.hint, /다시 시도/);
  }
});

test("a busy server, an ended login and anything else each get their own line", () => {
  for (const status of [429, 500, 502, 503]) assert.equal(rankingFailure(err(status)).kind, "busy", String(status));
  for (const status of [401, 403]) assert.equal(rankingFailure(err(status)).kind, "login", String(status));
  for (const e of [err(404), err(418), new Error("앱 서비스 연결이 꺼져 있어요"), new SyntaxError("Unexpected token"), "x", null, undefined]) assert.equal(rankingFailure(e).kind, "other");
  // each says what happened, in a sentence of its own, and never talks about example players
  const lines = [rankingFailure(err(503)), rankingFailure(err(401)), rankingFailure(err(404)), rankingFailure(new TypeError("x"))];
  assert.equal(new Set(lines.map((l) => l.title)).size, 4);
  for (const l of lines) assert.ok(!/예시/.test(l.title + l.hint));
});

test("only the error thrown before any request is taken for a missing login, and it carries no code a screen could take for a refusal", () => {
  assert.equal(isNoLogin(noLoginError()), true);
  assert.equal((noLoginError() as { code?: unknown }).code, undefined, "the reward and admin screens read .code as the server's refusal");
  assert.equal((noLoginError() as { status?: unknown }).status, undefined);
  assert.equal(noLoginError().message, "앱 서비스 연결이 꺼져 있어요");
  for (const e of [new TypeError("Network request failed"), Object.assign(new Error("x"), { status: 0 }), err(401), new Error("앱 서비스 연결이 꺼져 있어요"), null, undefined]) assert.equal(isNoLogin(e), false);
});

test("a request that never answers fails like a lost connection; an answer or an error passes through", async () => {
  assert.equal(await withTimeout(Promise.resolve(7), 1000), 7);
  await assert.rejects(withTimeout(Promise.reject(err(503)), 1000), (e: { status?: number }) => e.status === 503);
  await assert.rejects(withTimeout(new Promise(() => {}), 5), (e: { status?: number }) => e.status === 0);
  assert.equal(rankingFailure(await withTimeout(new Promise(() => {}), 5).catch((e) => e)).kind, "offline");
});

test("the screen is the server's ranking, the reason it failed, or the labelled examples, and a failure wins", () => {
  assert.equal(rankView({ ready: false, server: false, failed: false }), "loading");
  assert.equal(rankView({ ready: false, server: true, failed: true }), "loading");
  assert.equal(rankView({ ready: true, server: true, failed: false }), "server");
  assert.equal(rankView({ ready: true, server: false, failed: true }), "failed");
  assert.equal(rankView({ ready: true, server: true, failed: true }), "failed");
  assert.equal(rankView({ ready: true, server: false, failed: false }), "sample");
});

test("example players appear only in the sample view, never next to a failure", () => {
  const real = [{ name: "민수", score: 300, me: true, rank: 1 }];
  assert.deepEqual(rankedRows("server", real, 300), real);
  for (const view of ["failed", "loading"] as const) assert.deepEqual(rankedRows(view, null, 560), [], view);
  assert.deepEqual(rankedRows("failed", real, 300), []);
  // what the offline phone shows: 5 dishes among made-up names (8, 6, 5 ...), third place (ties put me first)
  const sample = rankedRows("sample", null, 5);
  assert.equal(sample.find((r) => r.me)!.rank, 3);
  assert.ok(sample.filter((r) => !r.me).length > 0 && sample.filter((r) => !r.me).every((r) => r.isExample));
});

// ---------- S15P31E109-733: the phone's fetch throws a FetchError, not a TypeError ----------
// Galaxy S22, release APK: offline, the ranking screen said "순위를 불러오지 못했어요" (the general line) instead of the offline one. The global fetch
// of the phone app is Expo's (expo/src/winter/fetch), which rejects with FetchError: an Error subclass, message "fetch failed: <cause>", no `name`.
// This is that class as Expo SDK 58 writes it.
class FetchError extends Error {
  constructor(message: string) { super(`fetch failed: ${message}`); }
}
// a release build's minifier may rename the class (and Expo sets no name), so the message has to be enough
const Renamed = (() => { const r = class extends Error { constructor(m: string) { super(`fetch failed: ${m}`); } }; Object.defineProperty(r, "name", { value: "r" }); return r; })();

test("Expo's FetchError is a lost connection too, whatever its class is called", () => {
  const lost = [
    new FetchError("Unable to resolve host \"k15e109.p.ssafy.io\": No address associated with hostname"),
    new FetchError("The operation was aborted."),
    new Renamed("Software caused connection abort"),
  ];
  for (const e of lost) {
    assert.equal(e instanceof TypeError, false, "the reason the check on TypeError missed it");
    assert.equal(noAnswer(e), true);
    const f = rankingFailure(e);
    assert.equal(f.kind, "offline");
    assert.equal(f.title, OFFLINE_TITLE);
  }
});

test("an error with a status is an answer, and a plain error is still not taken for a lost connection", () => {
  assert.equal(rankingFailure(Object.assign(new FetchError("x"), { status: 503 })).kind, "busy");
  assert.equal(rankingFailure(Object.assign(new FetchError("x"), { status: 401 })).kind, "login");
  assert.equal(noAnswer(err(500)), false);
  assert.equal(noAnswer(Object.assign(new Error("network"), { status: 0 })), true);
  assert.equal(noAnswer(new TypeError("Failed to fetch")), true);
  for (const e of [new Error("앱 서비스 연결이 꺼져 있어요"), new Error("boom"), new Error("the fetch failed"), new SyntaxError("Unexpected token"), "fetch failed: x", { message: "fetch failed: x" }, null, undefined])
    assert.equal(noAnswer(e), false, String(e));
});

// ---------- S15P31E109-733: my place on the 기록장 header and the recipe card ----------
test("a failed ranking call is the labelled examples only for a phone that is not signed in", async () => {
  const signedIn = async () => true, loggedOut = async () => false, broken = async (): Promise<boolean> => { throw new Error("storage"); };
  // no login token to ask with: what a signed-in phone has offline, and what a logged-out one has
  assert.equal((await failureOrSample(noLoginError(), signedIn))?.kind, "offline");
  assert.equal(await failureOrSample(noLoginError(), loggedOut), null);
  assert.equal(await failureOrSample(noLoginError(), broken), null, "cannot tell: not signed in, as the ranking screen always did");
  // any other failure is told whoever asked, and the login is not even looked at
  let looked = 0;
  const look = async () => { looked++; return false; };
  for (const e of [new FetchError("x"), new TypeError("Network request failed"), err(503), err(401), err(404)]) assert.ok(await failureOrSample(e, look));
  assert.equal(looked, 0);
  assert.equal((await failureOrSample(new FetchError("x"), look))?.kind, "offline");
});

test("my place from the server's answer: no rank without points, a gap only when the place above me is listed", () => {
  const top = [{ rank: 1, score: 900 }, { rank: 2, score: 500 }, { rank: 3, score: 300 }];
  assert.deepEqual(serverPlace({ top, me: { rank: 3, score: 300 } }), { rank: 3, gap: 201 });
  assert.deepEqual(serverPlace({ top, me: { rank: 1, score: 900 } }), { rank: 1, gap: 0 });
  assert.deepEqual(serverPlace({ top, me: { rank: 12, score: 100 } }), { rank: 12, gap: null }, "place 11 is not in the list: not guessed");
  assert.deepEqual(serverPlace({ top, me: { rank: 5, score: 0 } }), { rank: null, gap: null }, "no points this week: no place yet");
  assert.deepEqual(serverPlace({ top: [{ rank: 1, score: 100 }, { rank: 2, score: 100 }], me: { rank: 2, score: 100 } }), { rank: 2, gap: 1 });
});

test("the examples give a place only to someone with points, and the card line says what it can", () => {
  assert.deepEqual(samplePlace(0), { rank: null, gap: null });
  assert.deepEqual(samplePlace(5), { rank: 3, gap: 2 });   // among 8, 6, 5 ... dishes: what a logged-out phone shows
  assert.deepEqual(samplePlace(20), { rank: 1, gap: 0 });
  assert.equal(cardRankLine({ rank: 3, gap: 201 }), "주간 랭킹 3위 → 2위까지 201편 남았어요 ›");
  assert.equal(cardRankLine({ rank: 1, gap: 0 }), "주간 랭킹 1위 · 1위예요! ›");
  assert.equal(cardRankLine({ rank: 12, gap: null }), "주간 랭킹 12위 ›");
  // with no place, the line is only the way in: nothing rank-like
  for (const p of [{ rank: null, gap: null }, { rank: null, gap: 5 }]) {
    assert.equal(cardRankLine(p), "주간 랭킹 보기 ›");
    assert.ok(!/\d+위/.test(cardRankLine(p)));
  }
});

// the whole ask the 기록장 header and the card make, with the phone's pieces replaced by fakes
const answer = { top: [{ rank: 1, score: 900 }, { rank: 2, score: 500 }], me: { rank: 2, score: 500 } };
const ask = (o: { connected?: boolean; ranking?: () => Promise<typeof answer>; login?: boolean } = {}) => askPlace({
  enabled: async () => o.connected ?? true, ranking: o.ranking ?? (async () => answer), hasLogin: async () => o.login ?? true, waitMs: 20,
});

test("a signed-in phone that cannot have the server's rank gets no rank, however the failure shows up", async () => {
  const failures: [string, () => Promise<typeof answer>][] = [
    ["Expo's FetchError (offline, the case found on the Galaxy S22)", async () => { throw new FetchError("Unable to resolve host"); }],
    ["fetch's TypeError", async () => { throw new TypeError("Network request failed"); }],
    ["no token to ask with (signed in, offline)", async () => { throw noLoginError(); }],
    ["a busy server", async () => { throw err(503); }],
    ["a login that ended", async () => { throw err(401); }],
    ["an answer that never comes", () => new Promise<typeof answer>(() => {})],
    ["an answer that is not a ranking", async () => ({}) as typeof answer],
  ];
  for (const [what, ranking] of failures) assert.deepEqual(await ask({ ranking }), { view: "failed" }, what);
});

test("the server's rank is used when it comes, and the labelled examples only when this phone is not connected or not signed in", async () => {
  assert.deepEqual(await ask(), { view: "server", place: { rank: 2, gap: 401 } });
  assert.deepEqual(await ask({ connected: false }), { view: "sample" }, "not connected to the team server");
  assert.deepEqual(await ask({ ranking: async () => { throw noLoginError(); }, login: false }), { view: "sample" }, "logged out: no token and no login");
  assert.deepEqual(await ask({ ranking: async () => { throw noLoginError(); }, login: true }), { view: "failed" }, "signed in but offline: not the examples");
  // a server rank beats the examples even for a person who has made nothing yet, and it says no rank while there are no points
  assert.deepEqual(await ask({ ranking: async () => ({ top: [], me: { rank: 9, score: 0 } }) }), { view: "server", place: { rank: null, gap: null } });
});

test("asking never rejects: settings that cannot be read give no rank", async () => {
  assert.deepEqual(await askPlace({ enabled: async () => { throw new Error("storage"); }, ranking: async () => answer, hasLogin: async () => true }), { view: "failed" });
});
