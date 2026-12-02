// S15P31E109-792: the step split lives outside the analyze screen so the person can go home while it runs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createSplitJobs, elapsedText, homeLine, phaseRow, PIPE_STAGES } from "../src/lib/splitJob";

const base = { uri: "file:///a.mp4", dish: "김치찌개", lengthS: 120, mode: "auto" as const, startedAt: 0, params: {} };

test("one split at a time; a second start waits until the first ends", () => {
  const jobs = createSplitJobs<{ n: number }>();
  assert.equal(jobs.start({ ...base, id: "a" }), true);
  assert.equal(jobs.start({ ...base, id: "b" }), false);
  assert.equal(jobs.get()?.id, "a");
  jobs.finish("a", { kind: "done", draft: { n: 1 } });
  assert.equal(jobs.running(), false);
  assert.equal(jobs.start({ ...base, id: "b" }), true);
});

test("the end waits in the store after the screen is gone, until it is taken", () => {
  const jobs = createSplitJobs<{ n: number }>();
  jobs.start({ ...base, id: "a" });
  jobs.step("a", 2);
  jobs.finish("a", { kind: "done", draft: { n: 3 } });
  const j = jobs.get();
  assert.deepEqual(j?.end, { kind: "done", draft: { n: 3 } });
  jobs.clear("a");
  assert.equal(jobs.get(), null);
});

test("a stopped split drops whatever comes back afterwards", () => {
  const jobs = createSplitJobs<{ n: number }>();
  jobs.start({ ...base, id: "a" });
  jobs.cancel("a");
  assert.equal(jobs.wanted("a"), false);
  assert.equal(jobs.finish("a", { kind: "done", draft: { n: 1 } }), false);
  assert.equal(jobs.step("a", 3), false);
  assert.equal(jobs.get(), null);
});

test("listeners hear every change", () => {
  const jobs = createSplitJobs();
  let heard = 0;
  const off = jobs.subscribe(() => heard++);
  jobs.start({ ...base, id: "a" });
  jobs.detail("a", "영상 장면 10개를 고르는 중…");
  off();
  jobs.step("a", 1);
  assert.equal(heard, 2);
});

test("the stage names follow the real path: the phone sends the original, the server reads it; nothing claims to find scene changes", () => {
  assert.deepEqual([...PIPE_STAGES], ["원본 영상 올리기", "서버 대기", "AI가 단계 나누기", "결과 저장"]);
  assert.ok(!PIPE_STAGES.some((x) => x.includes("장면이 바뀌는")));
  assert.deepEqual(["uploading", "queued", "analysing", "publishing", "ready", "failed"].map((p) => phaseRow(p as never)), [0, 1, 2, 3, 4, -1]);
});

test("the home card line", () => {
  const run = { dish: "", stage: 1 as const, end: null, mode: "auto" as const, detail: "" };
  assert.deepEqual(homeLine(run), { title: "오늘의 요리 영상을 올리고 있어요", sub: "1/4 원본 영상 올리기" });
  assert.equal(homeLine({ ...run, detail: "원본 영상 올리는 중… 37%" }).sub, "원본 영상 올리는 중… 37%");
  assert.equal(homeLine({ ...run, dish: "라면", end: { kind: "sent", recordId: "r1" } }).title, "라면 영상을 다 보냈어요");
  assert.equal(homeLine({ ...run, dish: "라면", mode: "manual", end: { kind: "done", draft: {} } }).title, "라면 단계 나누기가 끝났어요");
  assert.equal(homeLine({ ...run, dish: "라면", end: { kind: "failed", at: 1 } }).title, "라면 영상을 보내지 못했어요");
  assert.equal(elapsedText(42_000), "42초 지났어요");
  assert.equal(elapsedText(125_000), "2분 05초 지났어요");
});

// ---- S15P31E109-882: why it stopped is on the end, and a failed upload is sent again under the same record id ----
test("the home card says why a send stopped", () => {
  const run = { dish: "라면", stage: 1 as const, mode: "auto" as const, detail: "" };
  const why = { kind: "network" as const, title: "인터넷 연결이 끊겼어요", why: "…", retry: true };
  assert.deepEqual(homeLine({ ...run, end: { kind: "failed", at: 1, reason: why } }), { title: "라면 영상을 보내지 못했어요", sub: "인터넷 연결이 끊겼어요 · 눌러서 다시 시도해 주세요" });
  assert.deepEqual(homeLine({ ...run, end: { kind: "failed", at: 1 } }), { title: "라면 영상을 보내지 못했어요", sub: "눌러서 다시 시도하거나 그만둘 수 있어요" });
});

test("the failed automatic run of a video is remembered by the video, so it can be sent again under the same record id", () => {
  const jobs = createSplitJobs();
  jobs.start({ ...base, id: "a" });
  assert.equal(jobs.retryId(base.uri), null, "nothing failed yet");
  jobs.finish("a", { kind: "failed", at: 1 });
  assert.equal(jobs.retryId(base.uri), "a");
  assert.equal(jobs.retryId("file:///other.mp4"), null, "another video starts a new record");
  jobs.clear("a");
  assert.equal(jobs.retryId(base.uri), "a", "taking the end off the screen does not forget it");
  // run again under that id: it succeeds, so it is no longer something to send again
  jobs.start({ ...base, id: "a" });
  jobs.finish("a", { kind: "sent", recordId: "a" });
  assert.equal(jobs.retryId(base.uri), null);
});

test("only an automatic run that sends the video is remembered for a resend", () => {
  const jobs = createSplitJobs();
  jobs.start({ ...base, id: "m", mode: "manual" });
  jobs.finish("m", { kind: "failed", at: 3 });
  assert.equal(jobs.retryId(base.uri), null);
  jobs.clear("m");
  jobs.start({ ...base, id: "u" });
  jobs.finish("u", { kind: "unread", why: "login" });
  assert.equal(jobs.retryId(base.uri), null, "an end that is not a failure leaves nothing to send again");
  jobs.clear("u");
  // a stopped run (멈추기) drops what comes back, so nothing is remembered from it
  jobs.start({ ...base, id: "s" });
  jobs.cancel("s");
  jobs.finish("s", { kind: "failed", at: 1 });
  assert.equal(jobs.retryId(base.uri), null);
});
