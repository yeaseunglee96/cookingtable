// S15P31E109-885: making the phone short lives outside the share screen, so the person can go back (or elsewhere) and still see the
// progress, and learn that it ended or failed
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import {
  cardShown, createShortJobs, endNotice, failureText, INTERRUPTED_TEXT, jobFor, KEEP_MADE_MS, keepShortJobs, keptText, runShort, SHORT_JOB_KEY,
  SHOW_END_MS, shortElapsed, shortLine, shortPhase, shortProgress, takeKept, type KV, type ShortJob,
} from "../src/lib/shortJob";
import { pickingText, uploadText } from "../src/lib/shortframes";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");

type Made = { media_id: string; url: string };
const made: Made = { media_id: "m1", url: "https://example.test/m1.mp4" };
const base = { recId: "r1", dish: "김치찌개", tone: "retro", voice: "Zephyr", startedAt: 1_000 };
const gate = () => { let open!: () => void; const wait = new Promise<void>((r) => { open = r; }); return { wait, open }; };

test("one short at a time; a second start waits until the first ends", () => {
  const jobs = createShortJobs<Made>();
  assert.equal(jobs.start({ ...base, id: "a" }), true);
  assert.equal(jobs.start({ ...base, id: "b", recId: "r2" }), false);
  assert.equal(jobs.get()?.id, "a");
  assert.equal(jobs.running(), true);
  jobs.finish("a", { kind: "done", made, note: "" }, 5_000);
  assert.equal(jobs.running(), false);
  assert.equal(jobs.start({ ...base, id: "b", recId: "r2" }), true);   // an ended short gives way to the next one
  assert.equal(jobs.get()?.recId, "r2");
  assert.equal(jobs.get()?.end, null);
  assert.equal(jobs.get()?.seen, false);
});

test("the end waits in the store after the screen is gone, until it is cleared", () => {
  const jobs = createShortJobs<Made>();
  let heard = 0;
  const off = jobs.subscribe(() => heard++);
  jobs.start({ ...base, id: "a" });   // the share screen hears it start...
  off();                              // ...and is left while the short is made
  jobs.detail("a", "올리는 중… 37%");
  assert.equal(jobs.get()?.detail, "올리는 중… 37%");
  const ended = jobs.finish("a", { kind: "done", made, note: "" }, 9_000);
  assert.equal(ended?.endedAt, 9_000);
  assert.deepEqual(jobs.get()?.end, { kind: "done", made, note: "" });
  assert.equal(jobs.get()?.detail, "");   // the progress line goes with the end
  assert.equal(heard, 1);                 // nobody was listening any more, and the result is still there
  jobs.clear("a");
  assert.equal(jobs.get(), null);
});

test("the run goes on without any screen: progress and the finished short land in the store", async () => {
  const jobs = createShortJobs<Made>();
  jobs.start({ ...base, id: "a" });
  const g = gate();
  const run = runShort(jobs, "a", async (progress) => {
    progress(pickingText(1, 3));
    await g.wait;
    progress(uploadText(100, 100));
    return made;
  }, { note: () => "목소리가 일부 단계에서만 들어갔어요", now: () => 7_000 });
  assert.equal(jobs.get()?.detail, pickingText(1, 3));   // seen by nobody, kept anyway
  assert.equal(jobs.running(), true);
  g.open();
  const ended = await run;
  assert.equal(ended?.id, "a");
  assert.deepEqual(ended?.end, { kind: "done", made, note: "목소리가 일부 단계에서만 들어갔어요" });
  assert.equal(ended?.endedAt, 7_000);
  assert.equal(jobs.get(), ended);
});

test("the failure words are the ones the share screen always had", () => {
  assert.equal(failureText(503), "지금 숏폼을 만드는 사람이 많아요. 잠시 뒤 다시 해 주세요");
  assert.equal(failureText(422), "영상이나 단계 사진이 없어서 숏폼을 만들 수 없어요");
  assert.equal(failureText(413), "영상 장면이 너무 커서 보내지 못했어요. 다시 해 주세요");
  assert.equal(failureText(0), "숏폼을 만들지 못했어요. 잠시 뒤 다시 해 주세요");
  assert.equal(failureText(), "숏폼을 만들지 못했어요. 잠시 뒤 다시 해 주세요");
});

test("a short that could not be made ends as failed, and its end is told once", async () => {
  const jobs = createShortJobs<Made>();
  jobs.start({ ...base, id: "a" });
  const ended = await runShort(jobs, "a", async () => { throw Object.assign(new Error("busy"), { status: 503 }); }, { now: () => 4_000 });
  assert.deepEqual(ended?.end, { kind: "failed", message: failureText(503) });
  assert.equal(ended?.endedAt, 4_000);
  // whoever ends it first tells the person; a second end changes nothing and has nothing to tell
  assert.equal(jobs.finish("a", { kind: "done", made, note: "" }), null);
  assert.equal(jobs.get()?.end?.kind, "failed");
  // an answer that carries no status (no network, a timeout) and things thrown that are not errors get the plain words
  jobs.start({ ...base, id: "b" });
  const plain = await runShort(jobs, "b", async () => { throw "network"; });
  assert.deepEqual(plain?.end, { kind: "failed", message: failureText() });
});

test("a run that was cleared or replaced is dropped: nothing ends, nothing to tell", async () => {
  const jobs = createShortJobs<Made>();
  jobs.start({ ...base, id: "a" });
  const g = gate();
  const run = runShort(jobs, "a", async (progress) => { await g.wait; progress("late"); return made; });
  jobs.clear("a");                                    // dropped while it runs
  assert.equal(jobs.wanted("a"), false);
  jobs.start({ ...base, id: "b", recId: "r2" });      // another short is made meanwhile
  g.open();
  assert.equal(await run, null);
  assert.equal(jobs.get()?.id, "b");
  assert.equal(jobs.get()?.end, null);
  assert.equal(jobs.get()?.detail, "");               // the late line of "a" did not leak into "b"
});

test("a broken helper neither undoes a finished short nor escapes", async () => {
  const jobs = createShortJobs<Made>();
  jobs.start({ ...base, id: "a" });
  const done = await runShort(jobs, "a", async () => made, { note: () => { throw new Error("note broke"); } });
  assert.deepEqual(done?.end, { kind: "done", made, note: "" });
  jobs.start({ ...base, id: "b" });
  const failed = await runShort(jobs, "b", async () => { throw new Error("x"); }, { failed: () => { throw new Error("report broke"); } });
  assert.deepEqual(failed?.end, { kind: "failed", message: failureText() });
});

test("listeners hear every change, and a progress line only when it changed", () => {
  const jobs = createShortJobs<Made>();
  let heard = 0;
  const off = jobs.subscribe(() => heard++);
  jobs.start({ ...base, id: "a" });                                   // 1
  jobs.detail("a", "올리는 중… 1%");                                   // 2
  jobs.detail("a", "올리는 중… 1%");                                   // the same line: not news
  jobs.finish("a", { kind: "done", made, note: "" });                 // 3
  jobs.seen("a");                                                     // 4
  jobs.seen("a");                                                     // already seen: not news
  off();
  jobs.clear("a");
  assert.equal(heard, 4);
});

test("only an ended short can be marked as seen, and only by its own id", () => {
  const jobs = createShortJobs<Made>();
  jobs.start({ ...base, id: "a" });
  jobs.seen("a");
  assert.equal(jobs.get()?.seen, false);   // still running: nothing to have seen
  jobs.finish("a", { kind: "failed", message: "x" });
  jobs.seen("other");
  assert.equal(jobs.get()?.seen, false);
  jobs.seen("a");
  assert.equal(jobs.get()?.seen, true);
  assert.equal(jobs.detail("a", "late"), false);   // an ended short takes no more progress
});

test("a screen showing the short is counted per record and style", () => {
  const jobs = createShortJobs<Made>();
  assert.equal(jobs.watched("r1", "retro"), false);
  const a = jobs.watch("r1", "retro");
  const b = jobs.watch("r1", "retro");   // the same panel drawn again (a remount)
  assert.equal(jobs.watched("r1", "retro"), true);
  assert.equal(jobs.watched("r1", "neon"), false);
  assert.equal(jobs.watched("r2", "retro"), false);
  a(); a();                              // leaving twice counts once
  assert.equal(jobs.watched("r1", "retro"), true);
  b();
  assert.equal(jobs.watched("r1", "retro"), false);
});

test("a screen takes only the short of its own record and style", () => {
  const jobs = createShortJobs<Made>();
  jobs.start({ ...base, id: "a" });
  const j = jobs.get();
  assert.equal(jobFor(j, "r1", "retro"), j);
  assert.equal(jobFor(j, "r1", "neon"), null);
  assert.equal(jobFor(j, "r2", "retro"), null);
  assert.equal(jobFor(null, "r1", "retro"), null);
});

test("the progress lines of publish.renderShort tell which part of the work is going on", () => {
  assert.equal(shortPhase(""), "prepare");
  assert.equal(shortPhase("준비하는 중…"), "prepare");
  assert.equal(shortPhase("움직이는 장면을 찾는 중…"), "pick");
  assert.equal(shortPhase(pickingText(3, 8)), "pick");
  assert.equal(shortPhase(uploadText(0, 100)), "upload");
  assert.equal(shortPhase(uploadText(37, 100)), "upload");
  assert.equal(shortPhase(uploadText(100, 100)), "render");   // all sent: the server draws the short
});

test("the home card: a short being made always, an ended one until it is looked at or old", () => {
  const running = { end: null, seen: false, endedAt: null };
  assert.equal(cardShown(running, 10 * SHOW_END_MS), true);
  const done = { end: { kind: "done" as const, made, note: "" }, seen: false, endedAt: 1_000 };
  assert.equal(cardShown(done, 1_000 + 60_000), true);
  assert.equal(cardShown({ ...done, seen: true }, 1_000 + 60_000), false);
  assert.equal(cardShown(done, 1_000 + SHOW_END_MS), true);
  assert.equal(cardShown(done, 1_000 + SHOW_END_MS + 1), false);
  assert.equal(cardShown({ ...done, end: { kind: "failed" as const, message: "x" } }, 2_000), true);
});

test("the home card line, the end notice and the clock", () => {
  const running = { dish: "", end: null, detail: "" };
  assert.deepEqual(shortLine(running), { title: "오늘의 요리 숏폼을 만들고 있어요", sub: "준비하는 중…" });
  assert.equal(shortLine({ ...running, dish: "라면", detail: uploadText(37, 100) }).sub, "올리는 중… 37%");
  assert.deepEqual(shortLine({ dish: "라면", detail: "", end: { kind: "done", made, note: "" } }), { title: "라면 숏폼이 완성됐어요", sub: "눌러서 확인하고 저장해 주세요" });
  assert.equal(shortLine({ dish: "라면", detail: "", end: { kind: "failed", message: "x" } }).title, "라면 숏폼을 만들지 못했어요");
  assert.equal(endNotice(running), null);   // nothing to tell while it runs
  assert.equal(endNotice({ dish: "라면", end: { kind: "done", made, note: "" } })?.title, "라면 숏폼이 완성됐어요");
  assert.equal(endNotice({ dish: "", end: { kind: "failed", message: "x" } })?.title, "오늘의 요리 숏폼을 만들지 못했어요");
  assert.equal(shortElapsed(42_000), "42초 지났어요");
  assert.equal(shortElapsed(125_000), "2분 05초 지났어요");
});

// ---------- S15P31E109-906 (team QA 11/17): the job survives the app being closed; the card has a plain bar ----------
const isMade = (m: unknown): m is Made => !!m && typeof m === "object" && typeof (m as Made).media_id === "string" && typeof (m as Made).url === "string";
const gone = (over: Partial<ShortJob<Made>> = {}): ShortJob<Made> => ({ id: "a", ...base, endedAt: null, detail: "", end: null, seen: false, ...over });
const done = (over: Partial<ShortJob<Made>> = {}): ShortJob<Made> => gone({ endedAt: 9_000, end: { kind: "done", made, note: "" }, ...over });
/** the phone's storage: a map that remembers what was written */
function memory(seed?: string) {
  const data = new Map<string, string>(seed === undefined ? [] : [[SHORT_JOB_KEY, seed]]);
  const log: string[] = [];
  const kv: KV & { data: Map<string, string>; log: string[]; broken: boolean } = {
    data, log, broken: false,
    getItem: async (k) => { if (kv.broken) throw new Error("storage off"); return data.get(k) ?? null; },
    setItem: async (k, v) => { if (kv.broken) throw new Error("storage off"); log.push("set"); data.set(k, v); },
    removeItem: async (k) => { if (kv.broken) throw new Error("storage off"); log.push("remove"); data.delete(k); },
  };
  return kv;
}

test("906: the bar only goes forward, from the first line of the work to the server drawing the short", () => {
  const lines = ["", "준비하는 중…", "움직이는 장면을 찾는 중…", ...Array.from({ length: 8 }, (_, i) => pickingText(i + 1, 8)),
    ...[0, 1, 37, 99].map((p) => uploadText(p, 100)), uploadText(100, 100)];
  const values = lines.map(shortProgress);
  for (let i = 1; i < values.length; i++) assert.ok(values[i] >= values[i - 1], `${lines[i]} (${values[i]}) is not behind ${lines[i - 1]} (${values[i - 1]})`);
  assert.ok(values[0] > 0, "never an empty bar for a short that has started");
  assert.ok(values.at(-1)! < 1, "not full while the server still draws");
  assert.ok(Math.abs(shortProgress(uploadText(37, 100)) - (0.5 + 0.38 * 0.37)) < 1e-9);
  assert.ok(Math.abs(shortProgress(pickingText(4, 8)) - 0.3) < 1e-9);
  assert.equal(shortProgress("뭔가 모르는 줄"), 0.03);
  for (const l of lines) assert.ok(shortProgress(l) >= 0 && shortProgress(l) <= 1, l);
});

test("906: the home card draws a plain bar (a track and a fill whose width is the percent), and has nothing to refresh by hand", () => {
  const card = src("components", "ShortJobCard.tsx");
  assert.match(card, /const pct = job\.end \? 0 : Math\.round\(100 \* shortProgress\(job\.detail\)\);/);
  assert.ok(card.includes("{!job.end ? <View style={st.track}"), "drawn for a short that is being made, and only then");
  assert.match(card, /<View style=\{st\.track\}[^>]*><View style=\{\[st\.fill, \{ width: `\$\{pct\}%` \}\]\} \/><\/View>/);
  assert.match(card, /track: \{ height: 8, borderRadius: 4, backgroundColor: C\.sunk, overflow: "hidden"/);
  assert.match(card, /fill: \{ height: 8, borderRadius: 4, backgroundColor: C\.brand \}/);
  assert.ok(!card.includes("상태 새로고침"));
  assert.ok(!/rotate|translateX|translateY|interpolate/.test(card.replace(/^\s*\/\/.*$/gm, "")), "the bar is a width, not a moving picture");
  // the percent is also said to a screen reader (the card is one button; the bar itself is hidden from it)
  assert.ok(card.includes("`${line.title}, ${sub}${job.end ? \"\" : `, ${pct}퍼센트`}`"));
});

test("906: what is kept on the phone leaves out the progress line, and comes back as the same job", () => {
  const running = gone({ detail: uploadText(37, 100) });
  assert.equal(keptText(running), keptText({ ...running, detail: uploadText(38, 100) }), "a new line of progress is not a new write");
  assert.notEqual(keptText(running), keptText(done()));
  assert.equal(keptText(null), null);
  const text = keptText(done({ seen: true }))!;
  assert.deepEqual(takeKept(text, { now: 10_000, isMade }), done({ seen: true }));
});

test("906: a finished short comes back as it was for a few days; a failed one while its card would still show", () => {
  const text = keptText(done())!;
  assert.deepEqual(takeKept(text, { now: 9_000 + KEEP_MADE_MS, isMade }), done());
  assert.equal(takeKept(text, { now: 9_000 + KEEP_MADE_MS + 1, isMade }), null);
  const failed = gone({ endedAt: 9_000, end: { kind: "failed", message: "x" } });
  assert.deepEqual(takeKept(keptText(failed)!, { now: 9_000 + SHOW_END_MS, isMade }), failed);
  assert.equal(takeKept(keptText(failed)!, { now: 9_000 + SHOW_END_MS + 1, isMade }), null);
  // a short the person has looked at is kept too: opening it on the share screen shows the finished short, only the home card is gone
  const seen = takeKept(keptText(done({ seen: true }))!, { now: 20_000, isMade })!;
  assert.equal(seen.seen, true);
  assert.equal(cardShown(seen, 20_000), false);
});

test("906: a short that was still being made has no run any more: it comes back as a stopped one that can be made again", () => {
  const back = takeKept(keptText(gone({ detail: uploadText(37, 100) }))!, { now: 50_000, isMade })!;
  assert.equal(back.id, "a");
  assert.equal(back.recId, "r1");
  assert.deepEqual(back.end, { kind: "failed", message: INTERRUPTED_TEXT, interrupted: true });
  assert.equal(back.endedAt, 50_000);
  assert.equal(back.detail, "");
  assert.equal(back.seen, false);
  assert.equal(cardShown(back, 50_000), true, "the home card shows it");
  assert.deepEqual(shortLine(back), { title: "김치찌개 숏폼 만들기가 멈췄어요", sub: "앱이 닫혀서 멈췄어요. 눌러서 다시 만들어 주세요" });
  // an ordinary failure keeps its own words; only the one the closing caused says so
  assert.equal(shortLine({ dish: "김치찌개", detail: "", end: { kind: "failed", message: "x" } }).title, "김치찌개 숏폼을 만들지 못했어요");
  // a run that is days old is not news any more
  assert.equal(takeKept(keptText(gone())!, { now: 1_000 + SHOW_END_MS + 1, isMade }), null);
  // and it can be made again: the stopped one gives way
  const jobs = createShortJobs<Made>();
  assert.equal(jobs.restore(back), true);
  assert.equal(jobs.running(), false);
  assert.equal(jobs.start({ ...base, id: "b" }), true);
});

test("906: text that does not look like a kept job is no job", () => {
  const ok = JSON.parse(keptText(done())!);
  const bad = (mutate: (j: any) => void) => { const j = JSON.parse(JSON.stringify(ok)); mutate(j); return JSON.stringify(j); };
  for (const raw of [null, "", "not json", "[]", "null", "{}", JSON.stringify({ v: 2, job: ok.job }), bad((j) => { j.job.id = ""; }), bad((j) => { j.job.recId = 3; }),
    bad((j) => { j.job.startedAt = "x"; }), bad((j) => { j.job.seen = "no"; }), bad((j) => { j.job.end = { kind: "other" }; }),
    bad((j) => { j.job.end.made = { media_id: 1 }; }), bad((j) => { j.job.end.note = null; }), bad((j) => { j.job.endedAt = null; }), bad((j) => { delete j.job.end; })]) {
    assert.equal(takeKept(raw, { now: 10_000, isMade }), null, String(raw));
  }
  assert.ok(takeKept(JSON.stringify(ok), { now: 10_000, isMade }));
});

test("906: the job is written when it starts, ends and is looked at, not at every line of progress, and erased when it is cleared", async () => {
  const kv = memory(), jobs = createShortJobs<Made>();
  const kept = keepShortJobs(jobs, kv, isMade);
  assert.equal(await kept.restored, null);
  assert.deepEqual(kv.log, [], "nothing kept, nothing written");
  jobs.start({ ...base, id: "a" });
  jobs.detail("a", uploadText(1, 100));
  jobs.detail("a", uploadText(2, 100));
  await kept.settled();
  assert.deepEqual(kv.log, ["set"], "the start is written once, the progress lines are not");
  assert.equal(takeKept(kv.data.get(SHORT_JOB_KEY)!, { now: 2_000, isMade })?.end?.kind, "failed", "a run still going when the app dies comes back stopped");
  jobs.finish("a", { kind: "done", made, note: "" }, 5_000);
  jobs.seen("a");
  await kept.settled();
  assert.deepEqual(kv.log, ["set", "set", "set"]);
  assert.deepEqual(takeKept(kv.data.get(SHORT_JOB_KEY)!, { now: 6_000, isMade }), done({ endedAt: 5_000, seen: true }));
  jobs.clear("a");
  await kept.settled();
  assert.equal(kv.data.has(SHORT_JOB_KEY), false);
});

test("906: the job kept from before the app was closed is put back into the empty store, and the card sees it", async () => {
  const kv = memory(keptText(done({ endedAt: 9_000 }))!), jobs = createShortJobs<Made>();
  let heard = 0;
  jobs.subscribe(() => heard++);
  const kept = keepShortJobs(jobs, kv, isMade, () => 10_000);
  assert.equal(jobs.get(), null, "the storage answers a moment later");
  const back = await kept.restored;
  assert.deepEqual(back, done({ endedAt: 9_000 }));
  assert.equal(jobs.get(), back);
  assert.equal(heard, 1);
  assert.equal(cardShown(back!, 10_000), true);
  // a running one comes back stopped, and that is what is kept from now on
  const kv2 = memory(keptText(gone({ detail: uploadText(40, 100) }))!), jobs2 = createShortJobs<Made>();
  const again = keepShortJobs(jobs2, kv2, isMade, () => 20_000);
  await again.settled();
  assert.deepEqual(jobs2.get()?.end, { kind: "failed", message: INTERRUPTED_TEXT, interrupted: true });
  assert.equal(JSON.parse(kv2.data.get(SHORT_JOB_KEY)!).job.end.interrupted, true);
  // a second start of the app brings back the same stopped short, not another one
  const jobs3 = createShortJobs<Made>();
  await keepShortJobs(jobs3, kv2, isMade, () => 30_000).restored;
  assert.deepEqual(jobs3.get()?.end, { kind: "failed", message: INTERRUPTED_TEXT, interrupted: true });
  assert.equal(jobs3.get()?.endedAt, 20_000, "its end time is the first start's, so the card still goes away after SHOW_END_MS");
});

test("906: a short started before the storage answered wins, and nothing is erased before the kept job has been read", async () => {
  const kv = memory(keptText(done({ id: "old", endedAt: 9_000 }))!), jobs = createShortJobs<Made>();
  let open!: () => void; const wait = new Promise<void>((r) => { open = r; });
  const slow: KV = { getItem: async (k) => { await wait; return kv.getItem(k); }, setItem: kv.setItem, removeItem: kv.removeItem };
  const kept = keepShortJobs(jobs, slow, isMade, () => 10_000);
  jobs.start({ ...base, id: "new" });
  jobs.clear("new");
  jobs.start({ ...base, id: "newer" });
  await new Promise((r) => setTimeout(r, 5));   // long enough for a write that was wrongly queued to have been made
  assert.deepEqual(kv.log, [], "nothing was written or erased while the kept job was still unread");
  open();
  assert.equal(await kept.restored, null, "the empty-store rule: a short that is running is not replaced");
  await kept.settled();
  assert.equal(jobs.get()?.id, "newer");
  assert.equal(JSON.parse(kv.data.get(SHORT_JOB_KEY)!).job.id, "newer", "what is kept now is the new short");
});

test("906: a storage that fails, or holds junk, changes nothing for the person", async () => {
  const kv = memory("junk{"), jobs = createShortJobs<Made>();
  const kept = keepShortJobs(jobs, kv, isMade);
  assert.equal(await kept.restored, null);
  await kept.settled();
  assert.equal(kv.data.has(SHORT_JOB_KEY), false, "junk is erased");
  const broken = memory(); broken.broken = true;
  const jobs2 = createShortJobs<Made>();
  const k2 = keepShortJobs(jobs2, broken, isMade);
  assert.equal(await k2.restored, null);
  assert.equal(jobs2.start({ ...base, id: "a" }), true);
  jobs2.finish("a", { kind: "done", made, note: "" });
  await k2.settled();   // resolves: the failed writes are not errors
  assert.equal(jobs2.get()?.end?.kind, "done");
});

test("906: the store that the screens use is the one that is kept on the phone", () => {
  const store = src("lib", "shortJobStore.ts");
  assert.ok(store.includes('import AsyncStorage from "@react-native-async-storage/async-storage";'));
  assert.ok(store.includes("export const shortJobs = createShortJobs<Pub.ServerShort>();"));
  assert.ok(store.includes("keepShortJobs(shortJobs, AsyncStorage, isServerShort)"));
  assert.ok(store.includes('typeof (m as { media_id?: unknown }).media_id === "string" && typeof (m as { url?: unknown }).url === "string"'));
});
