// S15P31E109-972 (S22, 0.4.11~0.4.12): bulgogi, step 2 renamed from the AI's "양파와 대파 볶기" to "양파·대파 넣기", 2인분 · 보통 chosen on the card, saved, 로그아웃 → 로그인:
// the step came back with the AI's name and 인분 · 난이도 were empty. This runs the REAL app calls (lib/appsvc.ts syncRecord · putInfo · serverRecords, lib/infosync.ts,
// lib/restorerec.ts) against a fake team server that keeps the rules of services/app-service that matter here:
//   - the AI's reading is step revision 1 (AnalysisOriginalProcessor.publish); a save is POST /records/{id}/steps with base_revision = the latest, a new revision (AppApi.postSteps)
//   - GET /records answers the LATEST revision's steps (AppApi.records: ORDER BY revision DESC LIMIT 1), not the AI's first
//   - the recipe info is the part the server did not keep: PUT /records/{id}/info and `info` in GET /records are the call this change adds (services/app-service RecordInfoApi, V57:
//     204, 404 {"error":"record_not_found"} for a record that is not the caller's, `info` null until one is sent)
// Then "the phone is emptied" (a new phone state) and the record is brought back the way state.restore() does (restoredRec).
import assert from "node:assert/strict";
import { test } from "node:test";
import { build } from "esbuild";
import Module from "node:module";
import path from "node:path";
import { afterInfoRun, afterRecordSent, infoNeeded, infoWire, runInfos } from "../src/lib/infosync";
import { restoredRec } from "../src/lib/restorerec";
import { missingSteps, queueMissing } from "../src/lib/stepcheck";
import { flush, type Pending } from "../src/lib/syncqueue";
import type { Info, Rec } from "../src/lib/types";

type Svc = typeof import("../src/lib/appsvc");
const G = globalThis as any;

async function appsvc(): Promise<Svc> {
  const mocks: Record<string, string> = {
    "@react-native-async-storage/async-storage": `const m = globalThis.__r972.store; export default { getItem: async (k) => m.get(k) ?? null, setItem: async (k, v) => { m.set(k, v); }, removeItem: async (k) => { m.delete(k); } }`,
    "expo-constants": `export default { expoConfig: { version: "0.4.12" } }`,
    "react-native": `export const Platform = { OS: "android", Version: 34, constants: { Model: "SM-S901N" } }`,
    "./auth": `export const accessToken = async () => null; export const renewAfter401 = async () => null`,
  };
  const built = await build({ entryPoints: [path.resolve("src/lib/appsvc.ts")], bundle: true, platform: "node", format: "cjs", write: false, logLevel: "silent",
    plugins: [{ name: "mock", setup(b) { b.onResolve({ filter: /.*/ }, (a) => (mocks[a.path] ? { path: a.path, namespace: "mock" } : null)); b.onLoad({ filter: /.*/, namespace: "mock" }, (a) => ({ contents: mocks[a.path], loader: "js" })); } }] });
  const mod = new Module(path.resolve("test-restoreedits972.cjs"), module) as NodeModule & { _compile: (s: string, p: string) => void };
  mod.filename = path.resolve("test-restoreedits972.cjs");
  mod._compile(built.outputFiles[0].text, mod.filename);
  return mod.exports as Svc;
}

type Rev = { revision: number; analyzer: string; steps: { label: string; start_s: number; end_s: number; wrong?: boolean; edited?: boolean; confirmed?: boolean }[]; read_id?: string };
type Row = { dish: string; recorded_on: string; duration_s: number; share_mark: boolean; revisions: Rev[]; info?: Record<string, unknown> };
type Call = { method: string; path: string; body: any };

// the AI's reading of the bulgogi video: 4 steps, what the server publishes as revision 1
const AI = [
  { label: "소고기 밑간하기", start_s: 0, end_s: 20 },
  { label: "양파와 대파 볶기", start_s: 20, end_s: 45 },
  { label: "고기 넣고 볶기", start_s: 45, end_s: 80 },
  { label: "접시에 담기", start_s: 80, end_s: 95 },
];
const READ = "7a1c1d2e-0000-4000-8000-000000000001";

const INFO_BOXES = { ingr: 300, serv: 20, level: 20, note: 60, tip: 120 };
/** RecordInfoApi.InfoIn (services/app-service): all seven boxes and nothing else, the five texts within their limits and without a NUL, the two flags true or false */
function infoBodyProblem(b: any): string | null {
  if (!b || typeof b !== "object" || Array.isArray(b)) return "not an object";
  const keys = Object.keys(b).sort().join();
  if (keys !== [...Object.keys(INFO_BOXES), "serv_confirmed", "level_confirmed"].sort().join()) return `boxes: ${keys}`;
  for (const [k, max] of Object.entries(INFO_BOXES)) if (typeof b[k] !== "string" || b[k].length > max || b[k].includes("\u0000")) return k;
  if (typeof b.serv_confirmed !== "boolean" || typeof b.level_confirmed !== "boolean") return "flags";
  return null;
}

/** a team server with the rules above; `infoCall: false` is the server that is not updated yet (no /info call, no `info` in the list) */
function fakeServer(o: { infoCall: boolean }) {
  const rows = new Map<string, Row>();
  const calls: Call[] = [];
  const reply = (data: unknown, status = 200) => ({ ok: status >= 200 && status < 300, status, json: async () => data });
  rows.set("bulgogi-1", { dish: "bulgogi", recorded_on: "2026-11-20", duration_s: 95, share_mark: false, revisions: [{ revision: 1, analyzer: "read:fixture", steps: AI, read_id: READ }] });
  const handle = async (input: string, init: any = {}) => {
    const url = new URL(input);
    const p = url.pathname.replace("/api/app/v1", "");
    const body = init.body ? JSON.parse(init.body) : null;
    const method = init.method || "GET";
    calls.push({ method, path: p, body });
    let m: RegExpMatchArray | null;
    if (method === "GET" && p === "/records") {
      return reply({ deleted: [], records: [...rows].map(([id, r]) => {
        const latest = r.revisions[r.revisions.length - 1];   // the LATEST revision, as AppApi.records does
        return { client_id: id, dish: r.dish, recorded_on: r.recorded_on, duration_s: r.duration_s, share_mark: r.share_mark, train: true, step_revision: latest.revision, steps: latest.steps,
          ...(o.infoCall ? { info: r.info ?? null } : {}) };
      }) });
    }
    if (method === "PUT" && (m = p.match(/^\/records\/([^/]+)$/))) {
      const row = rows.get(m[1]);
      rows.set(m[1], { dish: body.dish, recorded_on: body.recorded_on, duration_s: body.duration_s, share_mark: body.share_mark, revisions: row?.revisions ?? [], info: row?.info });
      return reply({ record_id: "uuid", awarded: [] });
    }
    if (method === "POST" && p === `/reads/${READ}/draft`) return reply({ duplicate: true });
    if (method === "POST" && (m = p.match(/^\/records\/([^/]+)\/steps$/))) {
      const row = rows.get(m[1]);
      if (!row) return reply({}, 404);
      const latest = row.revisions.length ? row.revisions[row.revisions.length - 1].revision : 0;
      if (body.base_revision !== latest) return reply({ error: "steps changed on another device" }, 409);
      row.revisions.push({ revision: latest + 1, analyzer: body.analyzer, steps: body.steps, read_id: body.read_id });
      return reply({ revision: latest + 1, fixed_count: body.steps.filter((s: any) => s.wrong || s.edited).length, awarded: [] }, 201);
    }
    if (method === "PUT" && (m = p.match(/^\/records\/([^/]+)\/consent$/))) return reply({ train: body.train, seq: 2 });
    if (method === "PUT" && (m = p.match(/^\/records\/([^/]+)\/info$/))) {
      if (!o.infoCall) return reply({ error: "Not Found" }, 404);   // Spring: no handler for this path (its default error body)
      const row = rows.get(m[1]);
      if (!row) return reply({ error: "record_not_found" }, 404);   // RecordInfoApi: not this person's record, or one the server never got
      row.info = body;
      return reply(null, 204);
    }
    throw new Error(`unexpected ${method} ${p}`);
  };
  return { rows, calls, handle };
}

async function setup(o: { infoCall: boolean }) {
  G.__r972 = { store: new Map<string, string>() };
  G.__r972.store.set("cooking-app-service", JSON.stringify({ enabled: true, base: "http://fixture/api/app/v1", ownerId: "owner-a" }));
  const server = fakeServer(o);
  const orig = globalThis.fetch;
  globalThis.fetch = (async (input: any, init: any) => server.handle(String(input), init)) as typeof fetch;
  return { svc: await appsvc(), server, restore: () => { globalThis.fetch = orig; } };
}

// what the phone holds after the person fixed step 2, confirmed the steps and filled the card (card.tsx: 인분 2 and 난이도 보통 were chosen on the chips)
const card: Info = { ingr: "소고기 300g, 양파 1/2개", serv: "2", servConfirmed: true, level: "보통", levelConfirmed: true, note: "", tip: "" };
const saved = (): Rec => ({
  id: "bulgogi-1", dish: "bulgogi", date: "2026-11-20", duration: 95, train: true, mark: false, mime: "video/mp4", origin: "read", readId: READ, postVer: "server-original-v1",
  firstSteps: AI.map((s) => ({ label: s.label, start: s.start_s, end: s.end_s })), stepRev: 1, confirmMode: "step", info: card,
  steps: AI.map((s, i) => ({ label: i === 1 ? "양파·대파 넣기" : s.label, start: s.start_s, end: s.end_s, wrong: false, edited: i === 1, confirmed: true })),
});

test("the fixed step name goes to the server as a new revision on top of the AI's, and the server's list answers the fixed one", async () => {
  const { svc, server, restore } = await setup({ infoCall: true });
  try {
    const out = await svc.syncRecord(saved());
    assert.equal(out.stepRev, 2);
    const post = server.calls.find((c) => c.method === "POST" && c.path === "/records/bulgogi-1/steps")!;
    assert.equal(post.body.base_revision, 1);                                    // on top of the AI's revision 1
    assert.equal(post.body.read_id, READ);
    assert.equal(post.body.steps[1].label, "양파·대파 넣기");
    assert.equal(post.body.steps[1].edited, true);

    const list = await svc.serverRecords();
    const back = restoredRec(list.records[0]);
    assert.equal(back.stepRev, 2);
    assert.deepEqual(back.steps.map((s) => s.label), ["소고기 밑간하기", "양파·대파 넣기", "고기 넣고 볶기", "접시에 담기"]);   // not "양파와 대파 볶기"
    assert.equal(back.steps[1].edited, true);
    assert.equal(back.steps[1].confirmed, true);
  } finally { restore(); }
});

test("S22 case: fixed step, 2인분 · 보통, saved, the phone emptied, logged in again: all of it comes back", async () => {
  const { svc, server, restore } = await setup({ infoCall: true });
  try {
    // the save: the queue's send, then the follow-ups the way state.tsx runs them (the info goes after the record's own send)
    let phone: Rec[] = [saved()];
    const sent = await svc.syncRecord(phone[0]);
    phone = phone.map((r) => ({ ...r, stepRev: sent.stepRev }));
    const run = await runInfos(phone.filter(infoNeeded), (r, wire) => svc.putInfo(r.id, wire));
    assert.deepEqual(Object.keys(run.sent), ["bulgogi-1"]);

    // 로그아웃: the phone is emptied (state.wipeForLogout). 로그인: the server's list is all there is (state.restore)
    phone = [];
    const list = await svc.serverRecords();
    phone = list.records.filter((r) => r.steps.length > 0).map((r) => restoredRec(r));

    assert.equal(phone.length, 1);
    const back = phone[0];
    assert.equal(back.steps[1].label, "양파·대파 넣기");
    assert.equal(back.info?.serv, "2");
    assert.equal(back.info?.servConfirmed, true);       // the chip shows 2 as chosen, not as the default
    assert.equal(back.info?.level, "보통");
    assert.equal(back.info?.ingr, "소고기 300g, 양파 1/2개");
    assert.equal(infoNeeded(back), false);              // it is what the server has: not sent back
    assert.equal(back.restored, true);
  } finally { restore(); }
});

test("a change of the info after it was sent goes again, and clearing it is told to the server too", async () => {
  const { svc, server, restore } = await setup({ infoCall: true });
  try {
    let r: Rec = { ...saved(), stepRev: 2 };
    server.rows.get("bulgogi-1")!.revisions.push({ revision: 2, analyzer: "read:fixture", steps: AI });
    let run = await runInfos([r], (x, wire) => svc.putInfo(x.id, wire));
    r = { ...r, infoSent: run.sent[r.id] };
    assert.equal(infoNeeded(r), false);
    r = { ...r, info: { ...card, serv: "4" } };
    assert.equal(infoNeeded(r), true);
    run = await runInfos([r], (x, wire) => svc.putInfo(x.id, wire));
    r = { ...r, infoSent: run.sent[r.id] };
    assert.equal(server.rows.get("bulgogi-1")!.info!.serv, "4");
    r = { ...r, info: { ingr: "", serv: "", level: "", note: "", tip: "" } };
    assert.equal(infoNeeded(r), true);                  // emptied: the server must not bring the old text back at the next login
    await runInfos([r], (x, wire) => svc.putInfo(x.id, wire));
    assert.deepEqual(restoredRec((await svc.serverRecords()).records[0]).info, undefined);
  } finally { restore(); }
});

test("the hole: the save never reached the server (the queue gave up or never had it) → logging out finds it, sends the fixed steps, and the next login brings them back", async () => {
  const { svc, server, restore } = await setup({ infoCall: true });
  try {
    // nothing was sent: the server holds the AI's reading only, which is what a login would bring back
    assert.equal(restoredRec((await svc.serverRecords()).records[0]).steps[1].label, "양파와 대파 볶기");
    // logout: the phone asks the server what it has for each record (state.sendMissingSteps)
    const phone: Rec[] = [saved()];
    const miss = missingSteps(phone, (await svc.serverRecords()).records);
    assert.deepEqual(miss, { send: [{ id: "bulgogi-1", base: 1 }], conflict: [] });
    // the send goes through the same queue call, on top of the revision the server has
    const out = await svc.syncRecord({ ...phone[0], stepRev: miss.send[0].base });
    assert.equal(out.stepRev, 2);
    // asked again: nothing is missing now, and what a login brings back is the fixed step
    const list = (await svc.serverRecords()).records;
    assert.deepEqual(missingSteps([{ ...phone[0], stepRev: 2 }], list), { send: [], conflict: [] });
    assert.equal(restoredRec(list[0]).steps[1].label, "양파·대파 넣기");
    assert.equal(server.rows.get("bulgogi-1")!.revisions.length, 2);   // one new revision, not one per ask
  } finally { restore(); }
});

test("the hole with steps fixed on another device meanwhile: the check does not send over them", async () => {
  const { svc, server, restore } = await setup({ infoCall: true });
  try {
    server.rows.get("bulgogi-1")!.revisions.push({ revision: 2, analyzer: "app-edit", steps: AI.map((s, i) => ({ ...s, label: i === 3 ? "그릇에 담기" : s.label })) });
    const miss = missingSteps([saved()], (await svc.serverRecords()).records);
    assert.deepEqual(miss, { send: [], conflict: ["bulgogi-1"] });
    assert.equal(server.calls.filter((c) => c.method === "POST").length, 0);   // nothing was sent
  } finally { restore(); }
});

test("a server that is not updated yet: the steps still come back fixed, the info call is told it is not supported and nothing is marked as sent", async () => {
  const { svc, restore } = await setup({ infoCall: false });
  try {
    const out = await svc.syncRecord(saved());
    const r: Rec = { ...saved(), stepRev: out.stepRev };
    const run = await runInfos([r], (x, wire) => svc.putInfo(x.id, wire));
    assert.equal(run.unsupported, true);                // 404 from the old server: the phone stops asking for this run
    assert.deepEqual(run.sent, {});
    assert.equal(infoNeeded(r), true);                  // still waiting on the phone: asked again at the next start, when the server may have the call
    const back = restoredRec((await svc.serverRecords()).records[0]);
    assert.equal(back.steps[1].label, "양파·대파 넣기");   // the step names do not depend on the info call
    assert.equal(back.info, undefined);                 // and an old server's list has no `info`, which is no info, not a failure
  } finally { restore(); }
});

test("the info call is a call of its own: the record's PUT body keeps exactly the fields the server checks (it refuses an unknown one)", async () => {
  const { svc, server, restore } = await setup({ infoCall: true });
  try {
    await svc.syncRecord(saved());
    const put = server.calls.find((c) => c.method === "PUT" && c.path === "/records/bulgogi-1")!;
    assert.deepEqual(Object.keys(put.body).sort(), ["dish", "duration_s", "recorded_on", "request_id", "share_mark"]);
    const stepsBody = server.calls.find((c) => c.method === "POST" && c.path.endsWith("/steps"))!.body;
    assert.ok(!("info" in stepsBody));
    await svc.putInfo("bulgogi-1", infoWire(card));
    const info = server.calls.find((c) => c.path === "/records/bulgogi-1/info")!;
    assert.equal(info.method, "PUT");
    assert.deepEqual(Object.keys(info.body).sort(), ["ingr", "level", "level_confirmed", "note", "serv", "serv_confirmed", "tip"]);
  } finally { restore(); }
});

// ---------- app start (S15P31E109-972): what the phone sends when it starts, on the same fake server ----------
// state.tsx runs this order through syncqueue.afterStart: the queue's run, then the server is asked what it misses and the missing steps go through the queue, then the recipe info.
// The same calls on a phone's data (records + queue) are made here with the real appsvc calls and the real queue (flush); the glue state.tsx adds (commit, refs, React) is not part of it.
type Phone = { records: Rec[]; pending: Pending[] };
async function runQueue(svc: Svc, phone: Phone): Promise<{ phone: Phone; sent: string[]; dropped: string[] }> {
  const byId = (id: string) => phone.records.find((r) => r.id === id);
  const revs: Record<string, number> = {};
  const r = await flush(phone.pending, async (id) => { const out = await svc.sendForQueue(byId(id)!); if (out.stepRev) revs[id] = out.stepRev; return out.outcome; }, (id) => !!byId(id));
  return { phone: { records: phone.records.map((x) => (revs[x.id] ? { ...afterRecordSent(x), stepRev: revs[x.id] } : x)), pending: r.queue }, sent: r.sent, dropped: r.dropped };
}
async function startUp(svc: Svc, start: Phone) {
  const first = await runQueue(svc, start);                                                       // 1. the queue's run (the restore is only the same list here)
  const list = (await svc.serverRecords()).records;                                                // 2. the server is asked what it has
  const miss = missingSteps(first.phone.records, list);
  const second = await runQueue(svc, queueMissing(first.phone, miss.send));                       //    and the missing steps go through the queue
  const run = await runInfos(second.phone.records.filter(infoNeeded), (r, wire) => svc.putInfo(r.id, wire));   // 3. then the recipe info
  return { phone: { ...second.phone, records: second.phone.records.map((r) => afterInfoRun(r, run)) }, miss, run, first, second };
}
const posts = (server: ReturnType<typeof fakeServer>) => server.calls.filter((c) => c.method === "POST" && c.path.endsWith("/steps")).length;

test("app start, the S22 hole: the app was closed right after saving, nothing is queued → the start sends the fixed steps and the info once, and the next login brings both back", async () => {
  const { svc, server, restore } = await setup({ infoCall: true });
  try {
    // the server holds the AI's reading only (revision 1, no info); the phone holds the fixed steps and the filled card, and nothing waits in the queue
    assert.equal(server.rows.get("bulgogi-1")!.revisions.length, 1);
    const start = await startUp(svc, { records: [saved()], pending: [] });
    assert.deepEqual(start.miss, { send: [{ id: "bulgogi-1", base: 1 }], conflict: [] });
    const row = server.rows.get("bulgogi-1")!;
    assert.equal(row.revisions.length, 2);                                                         // one new revision on top of the AI's
    assert.equal(row.revisions[1].steps[1].label, "양파·대파 넣기");
    assert.equal(row.info?.serv, "2");
    assert.deepEqual(start.phone.pending, []);
    assert.equal(start.phone.records[0].stepRev, 2);

    // the next start has nothing to send: no new revision, no second info call, only the question to the server
    const before = server.calls.length;
    const again = await startUp(svc, start.phone);
    assert.deepEqual(again.miss, { send: [], conflict: [] });
    assert.equal(row.revisions.length, 2);
    assert.deepEqual(server.calls.slice(before).map((c) => `${c.method} ${c.path}`), ["GET /records"]);

    // 로그아웃 empties the phone, 로그인 brings back the fixed step and the chosen 인분 · 난이도
    const back = (await svc.serverRecords()).records.filter((r) => r.steps.length > 0).map((r) => restoredRec(r));
    assert.equal(back[0].steps[1].label, "양파·대파 넣기");
    assert.equal(back[0].info?.serv, "2");
    assert.equal(back[0].info?.servConfirmed, true);
    assert.equal(back[0].info?.level, "보통");
    assert.equal(infoNeeded(back[0]), false);
  } finally { restore(); }
});

test("app start: a record the queue gave up on (its send was a 409 because the phone did not know the AI's revision) is found by the check and sent on top of the right revision", async () => {
  const { svc, server, restore } = await setup({ infoCall: true });
  try {
    // the phone never learned the revision (stepRev missing) and has the record waiting: the queue's send is on top of revision 0, the server's latest is 1 → 409 → dropped
    const lost = { ...saved(), stepRev: undefined };
    const start = await startUp(svc, { records: [lost], pending: [{ id: "bulgogi-1", tries: 0 }] });
    assert.deepEqual(start.first.dropped, ["bulgogi-1"]);                                           // the queue itself forgot it, as before
    assert.deepEqual(start.first.sent, []);
    assert.deepEqual(start.miss, { send: [{ id: "bulgogi-1", base: 1 }], conflict: [] });          // the start does not
    assert.deepEqual(start.second.sent, ["bulgogi-1"]);
    assert.equal(server.rows.get("bulgogi-1")!.revisions.length, 2);
    assert.equal(server.rows.get("bulgogi-1")!.revisions[1].steps[1].label, "양파·대파 넣기");
    assert.equal(server.rows.get("bulgogi-1")!.info?.serv, "2");                                    // and the info follows once the phone knows the record is on the server
    assert.deepEqual(start.phone.pending, []);
  } finally { restore(); }
});

test("app start with steps fixed on another device meanwhile: they are not put over, and the info goes all the same (it does not depend on the steps)", async () => {
  const { svc, server, restore } = await setup({ infoCall: true });
  try {
    server.rows.get("bulgogi-1")!.revisions.push({ revision: 2, analyzer: "app-edit", steps: AI.map((s, i) => ({ ...s, label: i === 3 ? "그릇에 담기" : s.label })) });
    const start = await startUp(svc, { records: [saved()], pending: [] });
    assert.deepEqual(start.miss, { send: [], conflict: ["bulgogi-1"] });
    assert.equal(posts(server), 0);                                                                 // nothing was sent over the other device's steps
    assert.equal(server.rows.get("bulgogi-1")!.revisions.length, 2);
    assert.equal(server.rows.get("bulgogi-1")!.info?.serv, "2");
  } finally { restore(); }
});

test("app start on a server that is not updated yet: the steps are caught up, the info call ends after one request and waits on the phone; the next start, with the server updated, sends it", async () => {
  const flag = { infoCall: false };
  const { svc, server, restore } = await setup(flag);
  try {
    const first = await startUp(svc, { records: [saved()], pending: [] });
    assert.equal(server.rows.get("bulgogi-1")!.revisions.length, 2);                                // the steps do not depend on the info call
    assert.equal(first.run.unsupported, true);
    assert.equal(server.calls.filter((c) => c.path === "/records/bulgogi-1/info").length, 1);       // one request, not one per record
    assert.equal(server.rows.get("bulgogi-1")!.info, undefined);
    assert.equal(infoNeeded(first.phone.records[0]), true);                                         // still waiting on the phone
    flag.infoCall = true;                                                                           // the server is updated
    const next = await startUp(svc, first.phone);
    assert.equal(server.rows.get("bulgogi-1")!.info?.serv, "2");
    assert.equal(infoNeeded(next.phone.records[0]), false);
    assert.equal(server.rows.get("bulgogi-1")!.revisions.length, 2);                                // no second revision of the same steps
  } finally { restore(); }
});

test("a record the server does not have (another account's still on the phone, or one the server lost) is refused by code and does not end the run for the info of the others", async () => {
  const { svc, server, restore } = await setup({ infoCall: true });
  try {
    const ghost: Rec = { ...saved(), id: "ghost" };
    const mine: Rec = { ...saved(), stepRev: 2 };
    server.rows.get("bulgogi-1")!.revisions.push({ revision: 2, analyzer: "read:fixture", steps: AI });
    const run = await runInfos([ghost, mine].filter(infoNeeded), (r, wire) => svc.putInfo(r.id, wire));
    assert.deepEqual(Object.keys(run.refused), ["ghost"]);
    assert.deepEqual(Object.keys(run.sent), ["bulgogi-1"]);
    assert.equal(run.unsupported, false);                                                           // a bare 404 would have ended the run at the first record
    assert.equal(server.rows.get("bulgogi-1")!.info?.serv, "2");
    assert.equal(infoNeeded(afterInfoRun(ghost, run)), false);                                      // not asked again for the same text
    assert.equal(infoNeeded(afterRecordSent(afterInfoRun(ghost, run))), true);                      // until the record is sent
  } finally { restore(); }
});
