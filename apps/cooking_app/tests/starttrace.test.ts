// S15P31E109-968 (phone test: pressing 단계 나누기 seemed to do nothing for a long time): the clock of the start (lib/starttrace.ts, pure), the one line it sends to the
// error report when the start was slow, the version that report carries, and that the 분석 screen and sendOriginal.ts are wired to it in the order the steps happen.
import assert from "node:assert/strict";
import { build } from "esbuild";
import { readFileSync } from "node:fs";
import Module from "node:module";
import path from "node:path";
import { test } from "node:test";
import { isSlowStart, SLOW_START_MS, START_LINE_MAX, START_STEPS, startLine, startMs, startTrace, type StartMark, type StartStep } from "../src/lib/starttrace";

const marks = (...p: [StartStep, number][]): StartMark[] => p.map(([step, at]) => ({ step, at }));
/** a clock the test moves by hand */
function clock() {
  let t = 1_700_000_000_000;
  return { now: () => t, tick: (ms: number) => { t += ms; } };
}
const src = (...p: string[]) => readFileSync(path.join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");

test("the steps are the ones the start goes through, in the order it goes through them", () => {
  assert.deepEqual([...START_STEPS], ["tap", "name", "token", "stalled", "id", "job", "size", "caps", "kept", "put", "session"]);
  assert.equal(SLOW_START_MS, 10_000);
});

test("the line names the last step and the seconds since the press, then what each step took after the one before it", () => {
  const m = marks(["tap", 0], ["name", 2000], ["token", 3000], ["stalled", 334_000], ["id", 334_000]);
  assert.equal(startLine(m), "tap→id 334s: name 2s, token 1s, stalled 331s, id 0s");
  // seconds are rounded, a half goes up
  assert.equal(startLine(marks(["tap", 0], ["name", 1499], ["token", 2999])), "tap→token 3s: name 1s, token 2s");
  // a step that did not happen on this device (the web has no token or stopped-send step) is not in the line
  assert.equal(startLine(marks(["tap", 0], ["name", 0], ["id", 40], ["job", 41], ["session", 12_000])), "tap→session 12s: name 0s, id 0s, job 0s, session 12s");
  assert.equal(startLine(marks(["tap", 5])), "tap 0s", "only the press: nothing to say");
});

test("the person's own time on a question is said apart, and the line is never longer than the report keeps", () => {
  const m = marks(["tap", 0], ["name", 31_000], ["id", 33_000]);
  assert.equal(startLine(m, 30_000), "tap→id 33s: name 31s, id 2s (asked 30s)");
  assert.ok(!startLine(m, 400).includes("asked"), "under half a second is not said");
  const long = marks(["tap", 0], ...Array.from({ length: 60 }, (_, i): [StartStep, number] => [START_STEPS[1 + (i % 10)], (i + 1) * 100_000]));
  assert.equal(startLine(long).length, START_LINE_MAX);
  assert.equal(START_LINE_MAX, 300);
  // the whole line of a full start is far inside it
  const full = marks(["tap", 0], ["name", 2000], ["token", 3000], ["stalled", 334_000], ["id", 334_000], ["job", 334_100], ["size", 335_000], ["caps", 337_000], ["kept", 340_000], ["put", 341_000], ["session", 342_000]);
  assert.ok(startLine(full).length < 150, startLine(full));
});

test("slow means more than 10 seconds from the press to the session, not counting the time the person spent answering", () => {
  const at = (ms: number) => marks(["tap", 0], ["name", 1], ["session", ms]);
  assert.equal(startMs(at(10_000)), 10_000);
  assert.equal(isSlowStart(at(10_000)), false, "exactly 10 s is not slow");
  assert.equal(isSlowStart(at(10_001)), true);
  assert.equal(isSlowStart(at(9_999)), false);
  assert.equal(isSlowStart(at(40_000), 30_000), false, "40 s of which 30 s was an answer to a question is 10 s");
  assert.equal(isSlowStart(at(45_000), 30_000), true);
  assert.equal(isSlowStart(at(5_000), 30_000), false, "asked time larger than the whole is not a negative start");
  assert.equal(startMs(marks(["tap", 0])), 0);
  assert.equal(isSlowStart(at(20_000), 0, 30_000), false, "the limit can be given");
});

test("the clock reports once, at the upload's session, and only when the start was slow", () => {
  const c = clock(), t = startTrace(c.now);
  assert.equal(t.mark("name"), null);
  c.tick(1000); assert.equal(t.mark("token"), null);
  c.tick(331_000); assert.equal(t.mark("stalled"), null, "a slow step on the way reports nothing by itself: the start may still end well");
  assert.equal(t.mark("id"), null);
  c.tick(100); assert.equal(t.mark("job"), null);
  c.tick(900); assert.equal(t.mark("size"), null);
  c.tick(2000); assert.equal(t.mark("caps"), null);
  c.tick(3000); assert.equal(t.mark("kept"), null);
  c.tick(1000); assert.equal(t.mark("put"), null);
  c.tick(1000);
  assert.equal(t.mark("session"), "tap→session 340s: name 0s, token 1s, stalled 331s, id 0s, job 0s, size 1s, caps 2s, kept 3s, put 1s, session 1s");
  assert.equal(t.mark("session"), null, "one line for one start");
  c.tick(5000); assert.equal(t.mark("session"), null);
});

test("a fast start sends nothing, and a step marked twice counts once", () => {
  const c = clock(), t = startTrace(c.now);
  c.tick(500); t.mark("name");
  c.tick(500); t.mark("token");
  c.tick(60_000); t.mark("name");   // marked again much later: ignored, the step happened at the first mark
  assert.deepEqual(t.marks().map((m) => m.step), ["tap", "name", "token"]);
  assert.equal(t.marks()[1].at - t.marks()[0].at, 500);
  const quick = startTrace(c.now);
  c.tick(300); quick.mark("id");
  c.tick(2000);
  assert.equal(quick.mark("session"), null, "2.3 s is not slow");
  assert.equal(quick.mark("session"), null);
  // the marks it hands out are a copy
  quick.marks().push({ step: "put", at: 0 });
  assert.deepEqual(quick.marks().map((m) => m.step), ["tap", "id", "session"]);
});

test("a question the person answers is passed through and its time is counted apart, also when it ends in an error", async () => {
  const c = clock(), t = startTrace(c.now);
  let answer!: (v: string) => void;
  const pending = t.waiting(new Promise<string>((r) => { answer = r; }));
  c.tick(30_000); answer("extra");
  assert.equal(await pending, "extra", "the answer goes through unchanged");
  assert.equal(t.askedMs(), 30_000);
  c.tick(2000); t.mark("name");
  c.tick(8000);
  // 40 s since the press, 30 s of it an answer: 10 s is not slow
  assert.equal(t.mark("session"), null);
  const slow = startTrace(c.now);
  let again!: (v: boolean) => void;
  const q = slow.waiting(new Promise<boolean>((r) => { again = r; }));
  c.tick(30_000); again(true); await q;
  c.tick(15_000);
  assert.equal(slow.mark("session"), "tap→session 45s: session 45s (asked 30s)");
  // a question that fails still counts the time and still fails the caller
  const failing = startTrace(c.now);
  let no!: (e: Error) => void;
  const rejected = failing.waiting(new Promise<string>((_, rej) => { no = rej; }));
  c.tick(7000); no(new Error("closed"));
  await assert.rejects(rejected, /closed/);
  assert.equal(failing.askedMs(), 7000);
});

test("the module is pure: no imports, no clock but the one it is given, no network", () => {
  const code = src("lib", "starttrace.ts").replace(/\/\/.*$/gm, "");
  assert.ok(!/^\s*import\s/m.test(code), "nothing is imported");
  assert.ok(!/\bfetch\b|XMLHttpRequest|setTimeout|require\(/.test(code));
  assert.equal((code.match(/Date\.now/g) ?? []).length, 1, "Date.now is only the default of the clock that is passed in");
});

// ---------- the report carries the version of the build that sends it ----------
async function reporter() {
  const mocks: Record<string, string> = {
    "@react-native-async-storage/async-storage": "export default { getItem: async () => null, setItem: async () => {} }",
    "expo-constants": "export default { get expoConfig() { return globalThis.__constants.expoConfig; } }",
    "react-native": "export const Platform = { OS: 'web' }",
    "./auth": "export const accessToken = async () => null, renewAfter401 = async () => null",
    "./recruitmentMode": "export const RECRUITMENT_EVALUATION_MODE = false",
    "./delivery": "export const isEvaluationRecord = () => false",
    "./deleted": "export const isRecordDeleted = () => false",
    "./readtrail": "export const draftBody = () => {}, ratingBody = () => {}, stepSourceOf = () => {}",
  };
  const built = await build({ entryPoints: [path.resolve("src/lib/appsvc.ts")], bundle: true, platform: "node", format: "cjs", write: false, logLevel: "silent",
    plugins: [{ name: "fixture", setup(b) {
      b.onResolve({ filter: /.*/ }, (a) => mocks[a.path] ? { path: a.path, namespace: "fixture" } : null);
      b.onLoad({ filter: /.*/, namespace: "fixture" }, (a) => ({ contents: mocks[a.path], loader: "js" }));
    } }] });
  const mod = new Module(path.resolve("test-starttrace-appsvc.cjs"), module) as NodeModule & { _compile: (s: string, p: string) => void };
  mod.filename = path.resolve("test-starttrace-appsvc.cjs");
  mod._compile(built.outputFiles[0].text, mod.filename);
  return mod.exports as typeof import("../src/lib/appsvc");
}

test("968: an error report says which build sent it (it used to say 0.4.9 for every build), and the slow-start line goes out as start.slow with its record", async () => {
  const g = globalThis as any, original = g.fetch, sent: any[] = [];
  g.location = { origin: "http://fixture" };
  g.fetch = (async (input: any, init: any) => { sent.push({ url: String(input), body: JSON.parse(String(init.body)) }); return new Response(null, { status: 202 }); }) as typeof fetch;
  try {
    const { reportError } = await reporter();
    g.__constants = { expoConfig: { version: "0.4.12" } };
    await reportError("start.slow", "tap→session 14s: name 0s, session 14s", { recordId: "rabc12" });
    assert.equal(sent[0].url, "http://fixture/api/app/v1/client-errors");
    assert.equal(sent[0].body.app_version, "0.4.12");
    assert.notEqual(sent[0].body.app_version, "0.4.9");
    assert.deepEqual([sent[0].body.where, sent[0].body.message, sent[0].body.record_id, sent[0].body.platform], ["start.slow", "tap→session 14s: name 0s, session 14s", "rabc12", "web"]);
    // another build says its own; a build that does not know its version sends none instead of a made-up one
    g.__constants = { expoConfig: { version: "0.5.0" } };
    await reportError("analyze", "x");
    assert.equal(sent[1].body.app_version, "0.5.0");
    g.__constants = { expoConfig: undefined };
    await reportError("analyze", "x");
    assert.equal(sent[2].body.app_version, null);
  } finally { g.fetch = original; delete g.location; delete g.__constants; }
});

test("968: no build number is written into the report code any more", () => {
  const code = src("lib", "appsvc.ts");
  assert.ok(!/app_version:\s*"/.test(code), "app_version is never a string written in the code");
  assert.match(code, /app_version: Constants\.expoConfig\?\.version \?\? null, platform: Platform\.OS/);
});

// ---------- the screen and sendOriginal.ts are wired in the order the steps happen ----------
/** every needle is in the text, each after the one before it */
function inOrder(text: string, needles: string[], where: string) {
  let last = -1;
  for (const needle of needles) {
    const at = text.indexOf(needle, last + 1);
    assert.ok(at > last, `${where}: "${needle}" comes after the one before it`);
    last = at;
  }
}

test("968: pressing 단계 나누기 shows the progress view at once, turns a second press away, and clears the state on every end", () => {
  const a = src("app", "analyze.tsx");
  assert.match(a, /const \[starting, setStarting\] = useState\(false\);\n  const startingRef = useRef\(false\);/);
  assert.match(a, /const busy = live \|\| starting;/, "the progress view is shown for a start in preparation too");
  // run() sets the state before its first await and clears it in a finally, so success, cancel, error and a thrown error all end it
  const run = a.slice(a.indexOf("  async function run(manual = false) {"), a.indexOf("  async function runStart("));
  assert.match(run, /if \(startingRef\.current\) return;\n    startingRef\.current = true;\n    setStarting\(true\);\n    try \{ await runStart\(manual, clock\); \}\n    finally \{ startingRef\.current = false; setStarting\(false\); \}/);
  // a second press is met at both entries: the button (begin) and the retry buttons (run)
  assert.match(a, /async function begin\(manual = false\) \{\n    if \(askingName\.current \|\| startingRef\.current\) return;/);
  // the job being registered ends the preparation (from there `live` shows the progress), right after splitJobs.start
  assert.match(a, /const started = splitJobs\.start\(\{[^\n]*\}\);\n[^\n]*\n    startingRef\.current = false; setStarting\(false\);\n    clock\.mark\("job"\);\n    if \(!started\)/);
  // the retry of a failure screen and "잠시 뒤 다시 해 볼게요" give way to the progress view while the start is prepared, and come back when it stops before the job
  assert.match(a, /if \(unread && !starting\) \{/);
  assert.match(a, /if \(failed && !starting\) \{/);
  assert.match(a, /const working = \(live \|\| starting\) && !bad && \(starting \|\| \(!failed && !unread\)\);/, "back goes home while the start is prepared");
  // the words, and the name and length of the form before the job exists
  assert.match(a, /sentenceOf\(detail \? up\.phase : "prepare", detail\)/);
  assert.match(a, /const shownDish = \(live && job \? job\.dish : dish\.trim\(\)\) \|\| "오늘의 요리";/);
  assert.match(a, /\{eta \? <Text style=\{\[s\.small, \{ textAlign: "center" \}\]\}>AI 분석 완료까지 전체 예상 시간<\/Text> : null\}/);
  // nothing before the progress view still shows the form with a live button once starting is on: the form is the `busy ? … : …` else branch
  assert.match(a, /\{busy \? \(\n\s*<View style=\{\{ flex: 1, justifyContent: "center", gap: 14, paddingBottom: 24 \}\}>/);
  assert.match(a, /\{busy \? null : <BackBar title=/);
  assert.match(a, /\{busy \? null : \(\n\s*<>\n\s*<View style=\{\{ flex: 1 \}\} \/>/, "and its button");
});

test("968: the start clock begins at the press, counts the questions apart, and the steps mark in the order they happen", () => {
  const a = src("app", "analyze.tsx");
  assert.match(a, /import \{ startTrace, type StartStep, type StartTrace \} from "\.\.\/lib\/starttrace";/);
  const begin = a.slice(a.indexOf("  async function begin("), a.indexOf("  async function run("));
  assert.match(begin, /const clock = startTrace\(\);/);
  assert.match(begin, /await clock\.waiting\(askName\(/, "the name question");
  assert.match(begin, /\n    clock\.mark\("name"\);\n    startClock\.current = clock;\n    void run\(manual\);\n  \}/);
  assert.match(a, /await clock\.waiting\(chooseStop\(/, "the stopped-send question");
  // run() takes over the clock begin() made, or starts one for a retry that has no press before it, and does not keep it for the next run
  assert.match(a, /const clock = startClock\.current \?\? startTrace\(\);\n    startClock\.current = null;/);
  inOrder(a, ['clock.mark("name")', 'clock.mark("token")', 'clock.mark("stalled")', 'clock.mark("id")', 'clock.mark("job")', 'clock.mark("size")', "mark: startMark"], "analyze.tsx");
  // the line goes out from the session mark only, once, as start.slow with the record it is about
  assert.match(a, /const startMark = \(step: StartStep\) => \{ const slow = clock\.mark\(step\); if \(slow\) void reportError\("start\.slow", slow, \{ recordId: id \}\); \};/);
  assert.equal((a.match(/"start\.slow"/g) ?? []).length, 1);
  // the web has no token or stopped-send step: they are inside the phone-only block
  const phoneOnly = a.slice(a.indexOf('if (!id && !manual && !sampleCard && Platform.OS !== "web") {'), a.indexOf("    if (!id) id = `r${Date.now().toString(36)}`;"));
  assert.ok(phoneOnly.includes('clock.mark("token")') && phoneOnly.includes('clock.mark("stalled")'));
  // the steps of sendOriginal.ts (capabilities, kept, record saved, session) mark themselves in the order they run
  const send = src("lib", "sendOriginal.ts");
  inOrder(send, ["await recipeStepsAvailable(owner, o.duration)", 'o.mark?.("caps")', "await Store.putVideo(", 'o.mark?.("kept")', "await consentCall(", 'o.mark?.("put")', "await sendRecipeAnalysis(", 'o.mark?.("session")'], "sendOriginal.ts");
  assert.match(send, /mark\?: \(step: SendMark\) => void;/);
  assert.match(send, /if \(!session && \(up\.phase === "upload" \|\| up\.phase === "request"\)\) \{ session = true; o\.mark\?\.\("session"\); \}/);
  // the other two callers do not pass one and nothing changes for them
  assert.ok(!src("app", "send.tsx").includes("mark:") && !src("lib", "resumeUnsent.ts").includes("mark:"));
});
