// S15P31E109-795: the words and numbers of the ongoing notification while the original goes up and the server splits it
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import {
  aheadText, analyzeUrl, clockText, etaTitle, followEndedFinal, minutesText, parseDetail, parseWait, rangeTitle, READ_S, remainingByRate, serverFinal, serverNotice, stageSegments,
  statusUrl, stepsUrl, uploadFinal, uploadNotice,
} from "../src/lib/bgnotice";

const at = (h: number, m: number, s = 0) => new Date(2026, 10, 14, h, m, s).getTime();

test("the upload line from sendRecipeAnalysis is read into a phase and a percent", () => {
  assert.deepEqual(parseDetail("원본 확인 중… 42%"), { phase: "check", percent: 42 });
  assert.deepEqual(parseDetail("원본 영상 올리는 중… 7%"), { phase: "upload", percent: 7 });
  assert.deepEqual(parseDetail("분석 요청 중…"), { phase: "request", percent: null });
  assert.deepEqual(parseDetail(""), { phase: "other", percent: null });
});

test("times read as a Korean clock and rough minutes", () => {
  assert.equal(clockText(at(15, 42)), "오후 3:42");
  assert.equal(clockText(at(0, 5)), "오전 12:05");
  assert.equal(clockText(at(12, 0)), "오후 12:00");
  assert.equal(minutesText(30), "약 1분");
  assert.equal(minutesText(14 * 60), "약 14분");
  assert.equal(minutesText(75 * 60), "약 1시간 15분");
  assert.equal(etaTitle(null, 0), "끝나는 시각을 계산하고 있어요");
  assert.equal(etaTitle(at(15, 0, 30), at(15, 0)), "곧 끝나요");
  assert.equal(etaTitle(at(15, 12), at(15, 0)), "오후 3:12쯤 끝나요 · 약 12분");
  assert.equal(etaTitle(at(15, 12), at(15, 0), true), "빠르면 오후 3:12쯤 끝나요 · 약 12분");
});

test("the speed is measured only after enough has gone up", () => {
  assert.equal(remainingByRate(0, 0, 4000, 10), null);       // under 5 s
  assert.equal(remainingByRate(0, 10, 60_000, 11), null);    // under 2 points
  assert.equal(remainingByRate(0, 0, 60_000, 20), 240);      // 20% a minute → 4 more minutes
});

const up = { dish: "김치찌개", lengthS: 600, params: { dish: "김치찌개", ms: "600000" }, startedAt: at(15, 0), reduceMotion: false, uploadT0: null, uploadP0: 0 };

// S15P31E109-869: the check's percent is in the words only; the bar moves without a number, so it does not fill once for the check and again for the upload
test("while the file is checked there is no finish time yet, and the bar moves without a number", () => {
  const n = uploadNotice({ ...up, detail: "원본 확인 중… 30%", now: at(15, 0, 20) });
  assert.equal(n.title, "끝나는 시각을 계산하고 있어요");
  assert.equal(n.body, "1/4 원본 영상 올리기 · 영상 확인 30%");
  assert.equal(n.progress, -1);
  assert.equal(n.indeterminate, true);
  assert.deepEqual(n.segments, [-1, 0, 0, 0]);
  assert.match(n.closeBody, /이어 보내기를 눌러 주세요/);
  assert.equal(n.url, "cooking-record://analyze?dish=%EA%B9%80%EC%B9%98%EC%B0%8C%EA%B0%9C&ms=600000");
  assert.equal(n.since, at(15, 0));
  assert.match(n.closeBody, /앱을 닫으면 영상 보내기도 멈춰요/);
});

test("during the upload the finish time is the upload left plus the analysis estimate", () => {
  // 0% at 15:01, 25% at 15:02 → 3 more minutes of upload; one reading is about 263 s whatever the length (S15P31E109-938: READ_S)
  const n = uploadNotice({ ...up, detail: "원본 영상 올리는 중… 25%", now: at(15, 2), uploadT0: at(15, 1), uploadP0: 0 });
  assert.equal(n.title, `${clockText(at(15, 2) + (180 + READ_S) * 1000)}쯤 끝나요 · 약 7분`);
  assert.equal(n.body, "1/4 원본 영상 올리기 · 25%");
  assert.equal(n.progress, 25);
});

test("with 동작 줄이기 nothing moves: no sliding bar and no running clock", () => {
  const n = uploadNotice({ ...up, reduceMotion: true, detail: "", now: at(15, 0, 5) });
  assert.equal(n.indeterminate, false);
  assert.equal(n.progress, 0);
  assert.equal(n.since, 0);
  const m = uploadNotice({ ...up, detail: "", now: at(15, 0, 5) });
  assert.equal(m.indeterminate, true);
  assert.equal(m.progress, -1);
});

const sv = { dish: "김치찌개", lengthS: 600, recordId: "r1", percent: null, now: at(15, 10), startedAt: at(15, 0), reduceMotion: false, analysingT0: null, analysingP0: 0 };

test("waiting for the server without the server's count: no finish time and no 빠르면, only the reading time once it is its turn", () => {
  const n = serverNotice({ ...sv, phase: "queued" })!;
  assert.equal(n.title, "차례를 기다리고 있어요");
  assert.equal(n.body, "2/4 서버 대기 · 차례가 오면 약 4분쯤 걸려요");
  assert.ok(!n.title.includes("빠르면"));
  assert.equal(n.url, statusUrl("r1"));
  assert.equal(n.url, "cooking-record://analysis-status?recordId=r1");
  assert.match(n.closeBody, /분석은 계속돼요/);
});

// S15P31E109-938 (vc5 QA 11/17): upload done 12:13:39, another person's 249 s video was being read, the reading began 12:18:03 and took 4 min 20 s.
// The notice said "빠르면 오후 12:15쯤 · 약 1분". With the app server's count it says how many are ahead and a range from the recent readings
test("waiting with the server's count: the videos ahead and a range, from the fastest to the slowest recent reading", () => {
  const now = at(12, 13, 39);
  // one video being read (60 s in), none queued before; the last readings took 250 s to 265 s → AnalysisWaitIntegrationTest's numbers
  const wait = parseWait({ state: "waiting", ahead: 0, reading_now: 1, start_after_s: [190, 205], finish_after_s: [440, 470], read_s: { fastest: 250 } })!;
  assert.deepEqual(wait, { state: "waiting", ahead: 0, readingNow: 1, finishAfterS: [440, 470] });
  const n = serverNotice({ ...sv, phase: "queued", now, wait })!;
  assert.equal(n.body, "2/4 서버 대기 · 앞에 1편이 있어요");
  assert.equal(n.title, "오후 12:20~12:21쯤 끝나요 · 약 7~8분");
  assert.ok(!n.title.includes("빠르면"));
  // two before mine: one read, one queued
  assert.equal(aheadText({ ...wait, ahead: 1 }), "앞에 2편이 있어요");
  assert.equal(aheadText({ ...wait, readingNow: 0 }), "곧 차례가 와요");
  // mine is read now: the time left of mine, as a range
  const reading = serverNotice({ ...sv, phase: "analysing", now, wait: { state: "reading", ahead: 0, readingNow: 0, finishAfterS: [150, 165] } })!;
  assert.equal(reading.title, "오후 12:16쯤 끝나요 · 약 3분");
  // the server's own eta still wins
  assert.match(serverNotice({ ...sv, phase: "analysing", now, etaS: 600, wait: { state: "reading", ahead: 0, readingNow: 0, finishAfterS: [150, 165] } })!.title, /약 10분$/);
  // an answer that does not add up is not used
  for (const bad of [null, {}, { state: "waiting", ahead: 0, reading_now: 0, finish_after_s: [300, 200] }, { state: "x", ahead: 0, reading_now: 0, finish_after_s: [1, 2] },
    { state: "waiting", ahead: -1, reading_now: 0, finish_after_s: [1, 2] }]) assert.equal(parseWait(bad), null, JSON.stringify(bad));
});

test("rangeTitle: one clock when both ends are the same minute, both halves of the day when they differ, 곧 when under a minute", () => {
  const now = at(11, 50);
  assert.equal(rangeTitle(at(11, 55), at(12, 5), now), "오전 11:55~오후 12:05쯤 끝나요 · 약 5~15분");
  assert.equal(rangeTitle(at(11, 55), at(11, 55, 20), now), "오전 11:55쯤 끝나요 · 약 5분");
  assert.equal(rangeTitle(now + 10_000, now + 40_000, now), "곧 끝나요");
});

test("the server's own eta wins; past the estimate the title says it is taking longer", () => {
  const withEta = serverNotice({ ...sv, phase: "analysing", percent: 40, etaS: 600 })!;
  assert.equal(withEta.title, `${clockText(at(15, 20))}쯤 끝나요 · 약 10분`);
  assert.equal(withEta.body, "3/4 AI가 단계 나누기 · 40%");
  assert.equal(withEta.progress, 40);
  const late = serverNotice({ ...sv, phase: "analysing", analysingT0: at(15, 0), now: at(15, 30) })!;
  assert.equal(late.title, "예상보다 조금 더 걸리고 있어요");
  assert.equal(serverNotice({ ...sv, phase: "publishing" })!.title, "곧 끝나요");
  assert.equal(serverNotice({ ...sv, phase: "publishing", reduceMotion: true })!.progress, 75);
});

test("an end of the server's part is a final notice, never an ongoing one", () => {
  assert.equal(serverNotice({ ...sv, phase: "ready" }), null);
  assert.equal(serverNotice({ ...sv, phase: "failed" }), null);
  assert.equal(serverFinal("analysing", "김치찌개", "r1"), null);
  assert.deepEqual(serverFinal("ready", "김치찌개", "r1"), { title: "김치찌개 단계 나누기가 끝났어요", body: "눌러서 나뉜 단계를 확인해 주세요", url: stepsUrl("r1") });
  // S15P31E109-954: the "끝났어요" notice opens the step check; a stop opens the status screen with its reason and 다시 시도
  assert.equal(stepsUrl("r1"), "cooking-record://analysis-status?recordId=r1&open=steps");
  assert.equal(serverFinal("failed", "", "r1")!.url, statusUrl("r1"));
  assert.match(serverFinal("failed", "", "r1")!.title, /^오늘의 요리 단계를 나누지 못했어요$/);
  assert.match(followEndedFinal("김치찌개", "r1").body, /분석은 서버에서 계속돼요/);
});

test("the upload part's own ends reuse the home card's words; a sent video goes on to the server notices", () => {
  const base = { stage: 1 as const, dish: "김치찌개", mode: "auto" as const, detail: "", params: {} };
  assert.equal(uploadFinal({ ...base, end: null }), null);
  assert.equal(uploadFinal({ ...base, end: { kind: "sent", recordId: "r1" } }), null);
  assert.deepEqual(uploadFinal({ ...base, end: { kind: "failed", at: 1 } }), { title: "김치찌개 영상을 보내지 못했어요", body: "눌러서 다시 시도하거나 그만둘 수 있어요", url: analyzeUrl({}) });
});

// S15P31E109-796 (시안 A): the notification bar is four parts, one per stage
test("the bar has one part per stage: done parts full, later parts empty, this one its percent or moving", () => {
  assert.deepEqual(stageSegments(0, 37, false), [37, 0, 0, 0]);
  assert.deepEqual(stageSegments(1, null, false), [100, -1, 0, 0]);
  assert.deepEqual(stageSegments(1, null, true), [100, 0, 0, 0], "동작 줄이기: nothing moves");
  assert.deepEqual(stageSegments(2, 48.4, false), [100, 100, 48, 0]);
  assert.deepEqual(stageSegments(3, null, false), [100, 100, 100, -1]);
});

test("upload and server notices carry the four parts", () => {
  const now = 1_700_000_000_000;
  const up = uploadNotice({ dish: "청경채볶음", lengthS: 216, detail: "원본 영상 올리는 중… 37%", params: {}, startedAt: now - 60_000, now, reduceMotion: false, uploadT0: null, uploadP0: 0 });
  assert.deepEqual(up.segments, [37, 0, 0, 0]);
  const waiting = serverNotice({ dish: "청경채볶음", lengthS: 216, recordId: "r1", phase: "queued", percent: null, now, startedAt: now - 60_000, reduceMotion: false, analysingT0: null, analysingP0: 0 });
  assert.deepEqual(waiting?.segments, [100, -1, 0, 0]);
  const reading = serverNotice({ dish: "청경채볶음", lengthS: 216, recordId: "r1", phase: "analysing", percent: 48, now, startedAt: now - 60_000, reduceMotion: false, analysingT0: now - 30_000, analysingP0: 10 });
  assert.deepEqual(reading?.segments, [100, 100, 48, 0]);
});

// S15P31E109-938 (vc5 QA): "모두 지우기" took the progress notice away while the video was still going up. Android 14+ lets a person dismiss even an
// ongoing foreground service notice; the service keeps running, so the notice is put back from its delete intent until the run ends
test("Android: the ongoing notice comes back when it is cleared, only while the run goes on; the final notice can be cleared", () => {
  const dir = join(__dirname, "..", "modules", "split-keepalive", "android", "src", "main");
  const kt = (f: string) => readFileSync(join(dir, "java", "expo", "modules", "splitkeepalive", f), "utf8").replace(/\r\n/g, "\n");
  const service = kt("SplitKeepAliveService.kt");
  assert.match(service, /\.setOngoing\(ongoing\)/);
  assert.match(service, /\.setAutoCancel\(!ongoing\)/, "the end notice is an ordinary one");
  assert.match(service, /if \(ongoing\) b\.setDeleteIntent\(dismissed\(context\)\)/, "only the ongoing notice says when it is cleared");
  const redraw = service.slice(service.indexOf("fun redraw("), service.indexOf("fun finish("));
  assert.match(redraw, /if \(!running \|\| closed \|\| n == null\) return/, "nothing comes back after the end, a swipe of the app or the time limit");
  assert.match(redraw, /manager\(context\)\.notify\(ONGOING_ID, build\(context, n, true\)\)/);
  const receiver = kt("SplitNoticeDismissed.kt");
  assert.match(receiver, /if \(intent\.action == ACTION\) SplitKeepAliveService\.redraw\(context\)/);
  const manifest = readFileSync(join(dir, "AndroidManifest.xml"), "utf8");
  assert.match(manifest, /<receiver\s+android:name="expo\.modules\.splitkeepalive\.SplitNoticeDismissed"\s+android:exported="false" \/>/);
});
