// S15P31E109-882: sendRecipeAnalysis (the upload of the original and the 27B request) against a fake upload server: what the line says at each step, that a video over
// the limit is refused before anything is sent and says the limit, that a session that is gone is not failed on for good, and that errors carry their status.
import assert from "node:assert/strict";
import { build } from "esbuild";
import { readFileSync } from "node:fs";
import Module from "node:module";
import path from "node:path";
import { test } from "node:test";
import { failView } from "../src/lib/uploadfail";

const G = globalThis as any;
const OWNER = "11111111-1111-4111-8111-111111111111";
const jwt = `e30.${Buffer.from(JSON.stringify({ sub: OWNER })).toString("base64url")}.sig`;
const GB = 1073741824;

async function harness() {
  const mocks: Record<string, string> = {
    "@react-native-async-storage/async-storage": "export default { getItem: async k => globalThis.__ra.store.get(k) ?? null, setItem: async (k, v) => { globalThis.__ra.store.set(k, v); }, removeItem: async k => { globalThis.__ra.store.delete(k); }, getAllKeys: async () => [...globalThis.__ra.store.keys()] }",
    "react-native": "export const Platform = { OS: 'web' }",
    "./auth": "export const accessToken = async () => globalThis.__ra.token; export const renewAfter401 = async () => null",
    "./authcore": "export async function retryAfter401(r) { return { res: r }; }",
    "./appsvc": "export const registerVideo = async () => {}",
    "./chunksource": "export const fileSource = async () => globalThis.__ra.source()",
    "./analysisTransport": "export const analysisPointers = { getItem: async k => globalThis.__ra.pointers.get(k) ?? null, setItem: async (k, v) => { globalThis.__ra.pointers.set(k, v); } }; export const requestApi = () => ({ create: async (inputRef, key, recordId) => { globalThis.__ra.created.push({ inputRef, key, recordId }); return { request_id: 'req-1', state: 'queued', revision: 1 }; }, status: async () => ({}) })",
  };
  const built = await build({ entryPoints: [path.resolve("src/lib/upload.ts")], bundle: true, platform: "node", format: "cjs", write: false, logLevel: "silent",
    plugins: [{ name: "mock", setup(b) {
      b.onResolve({ filter: /.*/ }, (a) => mocks[a.path] ? { path: a.path, namespace: "mock" } : null);
      b.onLoad({ filter: /.*/, namespace: "mock" }, (a) => ({ contents: mocks[a.path], loader: "js" }));
    } }] });
  const mod = new Module(path.resolve("test-recipeanalysis.cjs"), module) as NodeModule & { _compile: (s: string, p: string) => void };
  mod.filename = path.resolve("test-recipeanalysis.cjs");
  mod._compile(built.outputFiles[0].text, mod.filename);
  return mod.exports as typeof import("../src/lib/upload");
}

type Server = { calls: string[]; uploads: number; oldStatus?: number };
// a fake request-service: capabilities, numbered pieces (4 bytes each), finalize
function serve(o: { verified?: number; capStatus?: number; oldSession?: number } = {}): Server {
  const state: Server = { calls: [], uploads: 0 };
  const parts = new Map<number, boolean>();
  const json = (data: any, status = 200) => ({ ok: status >= 200 && status < 300, status, json: async () => data }) as Response;
  G.fetch = (async (input: any, init: any = {}) => {
    const url = new URL(String(input)), m = init.method || "GET", p = url.pathname.replace(/^\/api/, "");
    state.calls.push(`${m} ${p}`);
    if (p === "/v1/capabilities") return o.capStatus ? json({ error: { code: "x" } }, o.capStatus) : json({ recipe_steps_available: true, recipe_steps_verified_max_duration_s: o.verified ?? 1290,
      resumable_upload: { chunk_max_bytes: 4, max_total_bytes: 4 * GB, max_duration_s: 3600 } });
    if (p === "/v1/uploads" && m === "POST") { state.uploads++; return json({ upload_id: "u1", chunk_bytes: 4, part_count: 3, parts: [] }, 201); }
    if (p === "/v1/uploads/old") return json({ error: { code: "not_found" } }, o.oldSession ?? 404);
    if (p === "/v1/uploads/u1" && m === "GET") return json({ parts: [...parts.keys()].map((index) => ({ index })) });
    const put = /^\/v1\/uploads\/u1\/parts\/(\d+)$/.exec(p);
    if (put && m === "PUT") { parts.set(Number(put[1]), true); return json({ index: Number(put[1]) }, 201); }
    if (p === "/v1/uploads/u1/finalize") return json({ input_ref: "media:u1", state: "finalized" });
    throw new Error(`unexpected ${m} ${p}`);
  }) as typeof fetch;
  return state;
}
function setup(size = 10) {
  const bytes = new Uint8Array(size).map((_, i) => i + 1);
  G.__ra = { store: new Map(), pointers: new Map(), created: [], token: jwt, source: () => ({ size, read: async (o: number, l: number) => bytes.slice(o, o + l) }) };
  G.location = { origin: "http://fixture" };
}
const rec = { id: "rec", dish: "김치찌개", date: "2026-11-16", duration: 120, steps: [], train: false, mark: false, mime: "video/mp4", bytes: 10, made: "2026-11-16T00:00:00Z" } as any;

test("the line goes from the check, through each piece with the amount, to the analysis request, and the upload is not repeated", async () => {
  setup(); const srv = serve(); const up = await harness(), lines: string[] = [], orig = G.fetch;
  try {
    const pointer = await up.sendRecipeAnalysis(rec, "file:///a.mp4", (t) => lines.push(t));
    assert.equal(pointer.inputRef, "media:u1");
    assert.equal(srv.uploads, 1);
    assert.match(lines[0], /^원본 확인 중… \(영상 0\.0MB\)$/, "the file is read for its fingerprint first and the line says so, with no made-up number");
    const ups = lines.filter((l) => l.startsWith("원본 영상 올리는 중…"));
    assert.equal(ups.length, 4, "the start (0%) and one line per piece");
    assert.match(ups[0], /^원본 영상 올리는 중… 0% · 0\.0\/0\.0MB$/);
    assert.match(ups.at(-1)!, /^원본 영상 올리는 중… 100% /);
    const pct = ups.map((l) => Number(/(\d+)%/.exec(l)![1]));
    assert.deepEqual([...pct].sort((a, b) => a - b), pct, "never goes back");
    assert.equal(lines.at(-1), "27B 분석 요청 중…");
    assert.equal(G.__ra.store.size, 0, "the kept session is forgotten once the request is made");
    assert.equal(G.__ra.created.length, 1);
  } finally { G.fetch = orig; }
});

test("a video over the limit is refused before anything is sent, and the message states the limit and the video's own size", async () => {
  setup(); G.__ra.source = () => ({ size: 5 * GB, read: async () => { throw new Error("must not be read"); } });
  const srv = serve(); const up = await harness(), orig = G.fetch;
  try {
    const e: any = await up.sendRecipeAnalysis({ ...rec, bytes: undefined }, "file:///big.mp4").catch((x) => x);
    assert.equal(e.kind, "limit");
    assert.match(e.message, /^보낼 수 없어요: 4GB 이하만 받아요\(이 영상 5GB\)$/);
    assert.equal(srv.uploads, 0);
    assert.ok(!srv.calls.some((c) => c.includes("/parts/")));
    const v = failView(e);
    assert.deepEqual([v.kind, v.title, v.retry], ["too_large", "영상이 너무 커요", false]);
    assert.match(v.why, /4GB 이하/);
    assert.match(v.why, /5GB/);
  } finally { G.fetch = orig; }
});

test("a video longer than the server has verified for the automatic split is told with that length, not as 'cannot start'", async () => {
  setup(); serve({ verified: 600 }); const up = await harness(), orig = G.fetch;
  try {
    const e: any = await up.sendRecipeAnalysis({ ...rec, duration: 700 }, "file:///long.mp4").catch((x) => x);
    assert.equal(e.kind, "limit");
    assert.equal(e.message, "보낼 수 없어요: 자동 단계 나누기는 10분 이하만 받아요(이 영상 11.7분)");
    assert.match(failView(e).why, /자동으로 단계를 나눌 수 있는 영상은 10분 이하예요/);
  } finally { G.fetch = orig; }
});

test("a session of an earlier try that the server no longer has is dropped and the video is sent again from the start", async () => {
  setup(); G.__ra.store.set("recipe-analysis-upload-v1:rec", JSON.stringify({ owner: OWNER, uploadId: "old" }));
  const srv = serve(); const up = await harness(), lines: string[] = [], orig = G.fetch;
  try {
    const pointer = await up.sendRecipeAnalysis(rec, "file:///a.mp4", (t) => lines.push(t));
    assert.equal(pointer.uploadId, "u1");
    assert.equal(srv.uploads, 1, "one new session, made after the old one answered 404");
    assert.ok(srv.calls.indexOf("GET /v1/uploads/old") < srv.calls.indexOf("POST /v1/uploads"));
    assert.equal(lines[0], "멈춘 곳에서 이어서 올릴 준비 중…");
    assert.ok(lines.some((l) => l.startsWith("원본 확인 중…")), "and it is checked again");
    assert.equal(G.__ra.store.size, 0);
  } finally { G.fetch = orig; }
});

test("a session that is still there is continued, not made again", async () => {
  setup(); G.__ra.store.set("recipe-analysis-upload-v1:rec", JSON.stringify({ owner: OWNER, uploadId: "u1" }));
  const srv = serve(); const up = await harness(), orig = G.fetch;
  try {
    const pointer = await up.sendRecipeAnalysis(rec, "file:///a.mp4");
    assert.equal(pointer.uploadId, "u1");
    assert.equal(srv.uploads, 0, "no new session");
    assert.ok(srv.calls.includes("GET /v1/uploads/u1"));
  } finally { G.fetch = orig; }
});

test("an answer other than 404 or 410 for the kept session is not hidden by starting over", async () => {
  setup(); G.__ra.store.set("recipe-analysis-upload-v1:rec", JSON.stringify({ owner: OWNER, uploadId: "old" }));
  const srv = serve({ oldSession: 503 }); const up = await harness(), orig = G.fetch;
  try {
    const e: any = await up.sendRecipeAnalysis(rec, "file:///a.mp4").catch((x) => x);
    assert.equal(e.status, 503);
    assert.equal(e.code, "not_found", "the server's own code travels with the error");
    assert.equal(srv.uploads, 0);
    assert.ok(G.__ra.store.has("recipe-analysis-upload-v1:rec"), "the session is kept for the next try");
    assert.equal(failView(e).kind, "busy");
  } finally { G.fetch = orig; }
});

test("the status of a refused capabilities request reaches the person as a login or a busy server", async () => {
  setup(); const up = await harness(), orig = G.fetch;
  try {
    serve({ capStatus: 401 });
    const login: any = await up.sendRecipeAnalysis(rec, "file:///a.mp4").catch((x) => x);
    assert.equal(login.status, 401);
    assert.equal(failView(login).kind, "login");
    serve({ capStatus: 503 });
    const busy: any = await up.sendRecipeAnalysis(rec, "file:///a.mp4").catch((x) => x);
    assert.equal(failView(busy).kind, "busy");
  } finally { G.fetch = orig; }
});

test("a file the phone cannot read (no size) is a device error, not an upload of nothing", async () => {
  setup(0); serve(); const up = await harness(), orig = G.fetch;
  try {
    const e: any = await up.sendRecipeAnalysis({ ...rec, bytes: undefined }, "file:///gone.mp4").catch((x) => x);
    assert.equal(e.kind, "device");
    assert.equal(failView(e).kind, "device");
  } finally { G.fetch = orig; }
});

// ---------- S15P31E109-906 (team QA 11/17): a video longer than the automatic split reads was told as "자동 단계 나누기가 꺼져 있어요" ----------
// recipeStepsAvailable (lib/analysisTransport.ts) is the first question sendWholeOriginal asks, before the video is copied, saved or sent. The harness builds the
// real file with the phone's login and storage modules replaced, like the one above does for upload.ts.
async function transportHarness() {
  const mocks: Record<string, string> = {
    "@react-native-async-storage/async-storage": "export default {}",
    "react-native": "export const Platform = { OS: 'web' }",
    "./auth": "export const accessToken = async () => globalThis.__ra.token; export const renewAfter401 = async () => null",
    // S15P31E109-968: ./authcore is the real file now (pure, no imports): recipeStepsCaps cuts its request with the real abortAfter, which the timeout test below exercises
    "./analysisNotifications": "export const registerAnalysisNotifications = async () => 'unsupported'",
  };
  const built = await build({ entryPoints: [path.resolve("src/lib/analysisTransport.ts")], bundle: true, platform: "node", format: "cjs", write: false, logLevel: "silent",
    plugins: [{ name: "mock", setup(b) {
      b.onResolve({ filter: /.*/ }, (a) => mocks[a.path] ? { path: a.path, namespace: "mock" } : null);
      b.onLoad({ filter: /.*/, namespace: "mock" }, (a) => ({ contents: mocks[a.path], loader: "js" }));
    } }] });
  const mod = new Module(path.resolve("test-analysistransport.cjs"), module) as NodeModule & { _compile: (s: string, p: string) => void };
  mod.filename = path.resolve("test-analysistransport.cjs");
  mod._compile(built.outputFiles[0].text, mod.filename);
  return mod.exports as typeof import("../src/lib/analysisTransport");
}
/** a request service that answers /v1/capabilities only */
function capabilities(o: { verified?: number; available?: boolean; status?: number } = {}) {
  const calls: string[] = [];
  G.fetch = (async (input: any) => {
    calls.push(new URL(String(input)).pathname.replace(/^\/api/, ""));
    if (o.status) return { ok: false, status: o.status, json: async () => ({}) } as Response;
    return { ok: true, status: 200, json: async () => ({ recipe_steps_available: o.available ?? true, recipe_steps_verified_max_duration_s: o.verified ?? 3600 }) } as Response;
  }) as typeof fetch;
  return calls;
}

test("906: the server's limit is read as the longest video it verified; none verified (off) is no limit to speak of", async () => {
  setup(); const t = await transportHarness(), orig = G.fetch;
  try {
    capabilities({ verified: 600 });
    assert.deepEqual(await t.recipeStepsCaps(OWNER), { available: true, maxS: 600 });
    capabilities({ verified: 0, available: false });
    assert.deepEqual(await t.recipeStepsCaps(OWNER), { available: false, maxS: null });
    capabilities({ status: 503 });
    assert.equal(await t.recipeStepsCaps(OWNER), null, "an answer that is not ok is not an answer");
    // S15P31E109-976: a connection that fails at once was null here too ("no connection is not an answer either"). It is no answer at all and is thrown now (976 tests below)
    G.fetch = (async () => { throw new TypeError("Failed to fetch"); }) as typeof fetch;
    await assert.rejects(t.recipeStepsCaps(OWNER), (e: unknown) => e instanceof TypeError);
  } finally { G.fetch = orig; }
});

test("906: a video longer than the server verified is refused as too long, before anything is copied or sent; one that fits goes on", async () => {
  setup(); const t = await transportHarness(), orig = G.fetch;
  try {
    capabilities({ verified: 600 });
    const e: any = await t.recipeStepsAvailable(OWNER, 700).catch((x) => x);
    assert.equal(e.kind, "limit");
    assert.deepEqual(e.issues, [{ kind: "length", limit: 600, actual: 700, analysis: true }]);
    assert.equal(e.message, "보낼 수 없어요: 자동 단계 나누기는 10분 이하만 받아요(이 영상 11.7분)");
    const v = failView(e);
    assert.deepEqual([v.kind, v.title, v.retry], ["too_large", "영상이 너무 길어요", false]);
    assert.match(v.why, /자동으로 단계를 나눌 수 있는 영상은 10분 이하예요\. 이 영상은 11\.7분 길이예요/);
    assert.equal(await t.recipeStepsAvailable(OWNER, 480), true);
    assert.equal(await t.recipeStepsAvailable(OWNER, 600), true, "exactly the limit fits");
    assert.equal(await t.recipeStepsAvailable(OWNER, 0), true, "a video whose length is not known yet is not refused here");
  } finally { G.fetch = orig; }
});

test("906: the split being off, or not being asked, is still just 'not available', never 'too long'", async () => {
  setup(); const t = await transportHarness(), orig = G.fetch;
  try {
    capabilities({ verified: 0, available: false });
    assert.equal(await t.recipeStepsAvailable(OWNER, 700), false, "off");
    capabilities({ status: 503 });
    assert.equal(await t.recipeStepsAvailable(OWNER, 700), false, "no answer");
    const calls = capabilities({ verified: 3600 });
    G.__ra.token = null;
    assert.equal(await t.recipeStepsAvailable(OWNER, 700), false, "no login");
    G.__ra.token = jwt;
    assert.equal(await t.recipeStepsAvailable("22222222-2222-4222-8222-222222222222", 700), false, "another account's token is not used");
    assert.deepEqual(calls, [], "neither of those two asked the server");
  } finally { G.fetch = orig; }
});

test("906: the 분석 screen's send flow asks that question before it copies the video, and a thrown limit error ends on the failure screen that says why", () => {
  const read = (...p: string[]) => readFileSync(path.join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
  const send = read("lib", "sendOriginal.ts");
  assert.ok(send.includes("if (!await recipeStepsAvailable(owner, o.duration)) return { kind: \"unread\", why: \"off\" };"));
  assert.ok(send.indexOf("recipeStepsAvailable(owner, o.duration)") < send.indexOf("await Store.putVideo("), "before the copy");
  // the 분석 screen's catch turns any error of the send into the failure screen with failView's words (a limit error has no 다시 시도, only 다른 영상 고르기)
  const analyze = read("app", "analyze.tsx");
  assert.match(analyze, /failView\(e, \{ bytes: Number\(bytes\) \|\| undefined \}\)/);
  assert.match(analyze, /why\?\.retry === false \? <Button title="다른 영상 고르기"/);
  // the web 보내기 screen sends it to its own "blocked" step: the reason and 처음으로, not 이어서 보내기
  const web = read("app", "send.tsx");
  assert.ok(web.includes('if ((e as { kind?: unknown } | null)?.kind === "limit") {'));
  assert.ok(web.includes("setBlocked({ title: why.title, body: why.why });"));
  assert.ok(web.indexOf('kind === "limit"') < web.indexOf("setStop(stopReason(message, hidden.current));"), "before the generic 'stopped' answer");
});

// ---------- S15P31E109-968: a capabilities request that is never answered ----------
// recipeStepsCaps is the first thing the 분석 screen asks after 단계 나누기 is pressed. The phone's fetch has no time limit of its own, so a request the network took and
// never answered left the screen on one picture for minutes, and a request that was cut would have been null, which the screen shows as "자동 단계 나누기가 꺼져 있어요".
/** a connection that takes the request and never answers; `aborted` says whether the request itself was told to stop */
function silence() {
  const seen = { calls: 0, aborted: false };
  G.fetch = ((_input: any, init: any = {}) => new Promise(() => {
    seen.calls++;
    init.signal?.addEventListener("abort", () => { seen.aborted = true; });
  })) as typeof fetch;
  return seen;
}

test("968: a capabilities request that is never answered is cut at the limit and reads as a lost connection, not as 'the split is off'", async () => {
  setup(); const t = await transportHarness(), orig = G.fetch;
  try {
    const seen = silence(), began = Date.now();
    const e: any = await t.recipeStepsCaps(OWNER, 50).catch((x) => x);
    const took = Date.now() - began;
    assert.equal(e.status, 0, "the status 0 of abortAfter: no answer at all, not null");
    assert.ok(took >= 40 && took < 2000, `cut at the limit, neither before it nor never (${took} ms)`);
    assert.equal(seen.calls, 1);
    assert.equal(seen.aborted, true, "and the request itself was told to stop");
    const v = failView(e);
    assert.deepEqual([v.kind, v.title, v.retry], ["network", "인터넷 연결이 끊겼어요", true], "the existing failure view says the connection dropped");
  } finally { G.fetch = orig; }
});

test("968: the headers coming but the body never coming is cut at the same limit; recipeStepsAvailable passes the lost connection on instead of answering false", async () => {
  setup(); const t = await transportHarness(), orig = G.fetch;
  try {
    G.fetch = (async () => ({ ok: true, status: 200, json: () => new Promise(() => {}) }) as unknown as Response) as typeof fetch;
    const slowBody: any = await t.recipeStepsCaps(OWNER, 50).catch((x) => x);
    assert.equal(slowBody.status, 0);
    silence();
    const e: any = await t.recipeStepsAvailable(OWNER, 700, 50).catch((x) => x);
    assert.equal(e.status, 0, "thrown, so sendWholeOriginal ends on the failure screen (failView) and not on 'unread: off'");
    assert.equal(failView(e).kind, "network");
  } finally { G.fetch = orig; }
});

test("968: an answer inside the limit is read as before, the limit is 10 seconds, and the other ways of not getting an answer still read as null", async () => {
  setup(); const t = await transportHarness(), orig = G.fetch;
  try {
    assert.equal(t.CAPS_WAIT_MS, 10_000);
    G.fetch = (async () => { await new Promise((r) => setTimeout(r, 20)); return { ok: true, status: 200, json: async () => ({ recipe_steps_available: true, recipe_steps_verified_max_duration_s: 600 }) } as Response; }) as typeof fetch;
    assert.deepEqual(await t.recipeStepsCaps(OWNER, 1000), { available: true, maxS: 600 });
    assert.equal(await t.recipeStepsAvailable(OWNER, 480, 1000), true);
    capabilities({ status: 503 });
    assert.equal(await t.recipeStepsCaps(OWNER, 1000), null, "an answer that is not ok is still not an answer");
    // (a connection that fails at once was null here until S15P31E109-976 and is thrown like the wait that never ends: see the 976 tests below)
    G.fetch = (async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError("not json"); } }) as unknown as Response) as typeof fetch;
    assert.equal(await t.recipeStepsCaps(OWNER, 1000), null, "so is a body that is not JSON");
  } finally { G.fetch = orig; }
});

// ---------- S15P31E109-976: a connection that fails at once ----------
// S15P31E109-968 made the wait that never ends read as a lost connection and left a fetch that fails at once as null, which the 분석 screen showed as "지금은 자동 단계 나누기가
// 꺼져 있어요" (with only 다른 영상 고르기) to a phone whose connection had just dropped. What each runtime throws when the request cannot be made at all (netfail.ts):
const noConnection: [string, () => Error][] = [
  ["a browser", () => new TypeError("Failed to fetch")],
  ["Safari", () => new TypeError("Load failed")],
  ["React Native's own fetch", () => new TypeError("Network request failed")],
  ["the phone's Expo fetch", () => new (class FetchError extends Error {})("fetch failed: Unable to resolve host")],
];

test("976: a connection that fails at once is no answer at all: thrown and told as a lost connection, not answered as null or 'the split is off'", async () => {
  setup(); const t = await transportHarness(), orig = G.fetch;
  try {
    for (const [who, make] of noConnection) {
      let calls = 0;
      G.fetch = (async () => { calls++; throw make(); }) as typeof fetch;
      const e: any = await t.recipeStepsCaps(OWNER).catch((x) => x);
      assert.ok(e instanceof Error, `${who}: thrown, not null`);
      assert.equal(calls, 1, `${who}: asked once, no second try`);
      const v = failView(e);
      assert.deepEqual([v.kind, v.title, v.retry], ["network", "인터넷 연결이 끊겼어요", true], `${who}: the words of the failure screen, with 다시 시도`);
      // the question sendWholeOriginal asks passes it on instead of answering false, which it turns into "unread: off"
      const a: any = await t.recipeStepsAvailable(OWNER, 700).catch((x) => x);
      assert.notEqual(a, false, `${who}: not the answer 'off'`);
      assert.equal(failView(a).kind, "network", `${who}: recipeStepsAvailable`);
    }
  } finally { G.fetch = orig; }
});

test("976: the headers coming and the body failing because the connection dropped is thrown too; a body that is not JSON, a refusal, 'off' and a missing login are still the answers they were", async () => {
  setup(); const t = await transportHarness(), orig = G.fetch;
  try {
    G.fetch = (async () => ({ ok: true, status: 200, json: async () => { throw new TypeError("network error"); } }) as unknown as Response) as typeof fetch;
    const dropped: any = await t.recipeStepsCaps(OWNER).catch((x) => x);
    assert.equal(failView(dropped).kind, "network", "the body never came");
    // the server did answer, or there was nothing to ask: "not available" is what is known, as before
    G.fetch = (async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError("Unexpected token < in JSON at position 0"); } }) as unknown as Response) as typeof fetch;
    assert.equal(await t.recipeStepsCaps(OWNER), null, "not JSON");
    assert.equal(await t.recipeStepsAvailable(OWNER, 700), false, "not JSON is 'off', as before");
    capabilities({ status: 503 });
    assert.equal(await t.recipeStepsCaps(OWNER), null, "refused");
    assert.equal(await t.recipeStepsAvailable(OWNER, 700), false, "a refusal is 'off', as before");
    capabilities({ verified: 0, available: false });
    assert.equal(await t.recipeStepsAvailable(OWNER, 700), false, "switched off");
    const calls = capabilities({ verified: 3600 });
    G.__ra.token = null;
    assert.equal(await t.recipeStepsCaps(OWNER), null, "no login");
    G.__ra.token = jwt;
    assert.equal(await t.recipeStepsCaps("22222222-2222-4222-8222-222222222222"), null, "another account's token");
    assert.deepEqual(calls, [], "neither of those two asked the server");
  } finally { G.fetch = orig; }
});

test("976: the status screen's lookup of the longest verified video swallows a thrown connection error, and the send flows pass it on to their failure views", () => {
  const read = (...p: string[]) => readFileSync(path.join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
  // only a nicety for a failed analysis ("too long" needs the number): no answer leaves the plain failed text, so it must never throw out of the effect
  assert.match(read("app", "analysis-status.tsx"), /const caps=owner\?await recipeStepsCaps\(owner\):null;\n\s*if\(live&&caps\)setMaxS\(caps\.maxS\);\n\s*\}\)\(\)\.catch\(\(\)=>\{\}\);/);
  // sendWholeOriginal asks it bare (no catch), so the error reaches the 분석 screen's catch (failView), the home card's resume (failView) and the web 보내기 screen (stopReason)
  assert.ok(read("lib", "sendOriginal.ts").includes("  if (!await recipeStepsAvailable(owner, o.duration)) return { kind: \"unread\", why: \"off\" };\n"));
  assert.match(read("lib", "resumeUnsent.ts"), /\} catch \(e\) \{[\s\S]{0,500}?const reason = failView\(e, \{ bytes: u\.bytes \}\);/);
});
