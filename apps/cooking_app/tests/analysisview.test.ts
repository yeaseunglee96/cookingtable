// S15P31E109-895 (11/16 phone test): an analysis that stopped was drawn like a finished or a running one.
//  - the home card of a video that was "not cooking" (or whose analysis failed) showed the green check that means done;
//  - the status screen showed "1/4 원본 영상 올리기" turning for it: a stopped phase has no stage row and the ring clamped that to the first row.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { phaseArt, stoppedLines } from "../src/lib/analysisview";
import { viewStatus, type AnalysisPhase, type RequestStatus } from "../src/lib/durableAnalysis";
import { phaseRow } from "../src/lib/splitJob";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
const failed = (code?: string, retryable = false): RequestStatus => ({ request_id: "q1", state: "failed", revision: 4, error: { code, retryable }, allowed_actions: retryable ? ["retry"] : [] });

test("a video that was not cooking is a warning on the home card, never the green check of done", () => {
  const notCooking = viewStatus(failed("recipe_not_cooking"), true);
  assert.equal(notCooking.notCooking, true);
  assert.equal(notCooking.phase, "failed");
  assert.equal(phaseArt(notCooking.phase), "warn");
  assert.notEqual(phaseArt(notCooking.phase), "done");
  assert.equal(phaseArt(viewStatus(failed("boom", true), true).phase), "warn");
});

test("the other phases keep their pictures: running ones move, a finished one is the green check", () => {
  const phases: AnalysisPhase[] = ["uploading", "queued", "analysing", "publishing", "ready", "awaiting_steps", "failed", "cancelled"];
  assert.deepEqual(phases.map(phaseArt), ["upload", "queue", "read", "save", "done", "done", "warn", "warn"]);
});

test("a stopped analysis has no stage row, so no ring and no n/4 line are drawn for it", () => {
  for (const p of ["failed", "cancelled"] as const) assert.ok(phaseRow(p) < 0, p);
  for (const p of ["uploading", "queued", "analysing", "publishing"] as const) assert.ok(phaseRow(p) >= 0 && phaseRow(p) <= 3, p);
  assert.equal(phaseRow("ready"), 4);
});

test("the line of a stopped analysis: the first sentence is the headline, the rest is said under it", () => {
  const notCooking = viewStatus(failed("recipe_not_cooking"), true).stage;
  assert.deepEqual(stoppedLines(notCooking), { title: "요리 영상이 아니에요", body: "요리하는 모습이 담긴 영상을 골라 주세요" });
  // S15P31E109-906: a failure with no known reason still has a headline and now also says what is known and what to do (see the tests below)
  const boom = stoppedLines(viewStatus(failed("boom"), true).stage);
  assert.equal(boom.title, "분석에 실패했어요");
  assert.match(boom.body, /^서버가 영상을 끝까지 분석하지 못했어요\. 자세한 이유는 서버가 알려 주지 않았어요\./);
  assert.deepEqual(stoppedLines(viewStatus({ request_id: "q2", state: "cancelled", revision: 2 }, true).stage), { title: "분석이 취소됐어요", body: "" });
  assert.deepEqual(stoppedLines(""), { title: "", body: "" });
});

test("StageArt has a still alert picture for it", () => {
  const art = src("components", "StageArt.tsx");
  assert.match(art, /"done" \| "warn";/);
  assert.match(art, /warn: "alert-circle"/);
  assert.match(art, /const moving = !reduce && kind !== "done" && kind !== "warn";/);
});

test("the status screen draws the alert and what happened, not the ring, when the analysis stopped; the home card uses phaseArt", () => {
  const status = src("app", "analysis-status.tsx");
  assert.match(status, /const stopped=rowNow<0;/);
  assert.match(status, /\{stopped\?<StageArt kind="warn" \/>:<StageRing row=\{rowNow\} percent=\{view\.percent\} done=\{view\.phase==="ready"\} \/>\}/);
  assert.match(status, /\{stopped\?stoppedText\.title:sentence\}/);
  assert.ok(!/<StageRing row=\{Math\.max\(0,rowNow\)\}/.test(status), "the ring no longer clamps a stopped phase to the first stage");
  const cards = src("components", "AnalysisCards.tsx");
  assert.match(cards, /import \{ phaseArt \} from "\.\.\/lib\/analysisview";/);
  // S15P31E109-938: a running card whose last question got no answer stands still ("warn"); otherwise phaseArt as before
  assert.match(cards, /art=\{cut \? "warn" : phaseArt\(server\.view\.phase\)\}/);
});

// ---------- S15P31E109-906 (team QA 11/17): an 8-minute video ended as "분석에 실패했어요" and nothing else ----------
test("906: a failed analysis of a video longer than the server verified says it is too long, with the limit and the video's own length", () => {
  const v = viewStatus(failed("recipe_process_uncertain"), true, { durationS: 700, maxS: 600 });
  assert.equal(v.phase, "failed");
  assert.deepEqual(stoppedLines(v.stage), { title: "영상이 너무 길어요", body: "자동 단계 나누기는 10분 이하만 받아요(이 영상 11.7분). 짧게 잘라서 다시 올려 주세요" });
  // any code gets it: the request service puts every reason of a recipe job under the same code, so the length is the one thing the phone can compare
  for (const code of ["processing_failed", "service_operation_failed", "resource_limit", undefined]) {
    assert.equal(stoppedLines(viewStatus(failed(code), true, { durationS: 3700, maxS: 3600 }).stage).title, "영상이 너무 길어요", String(code));
  }
  // exactly the limit, a shorter video, and a limit that is not known are not "too long"
  for (const ctx of [{ durationS: 600, maxS: 600 }, { durationS: 100, maxS: 600 }, { durationS: 900, maxS: null }, { durationS: 900, maxS: 0 }, { durationS: 900 }, {}]) {
    assert.notEqual(stoppedLines(viewStatus(failed("recipe_process_uncertain"), true, ctx).stage).title, "영상이 너무 길어요", JSON.stringify(ctx));
  }
});

test("906: when the server gave no reason it says so, and says what to do: retry when the server allows it, else send the video again", () => {
  const again = viewStatus(failed("recipe_process_uncertain", true), true, { durationS: 300, maxS: 3600 });
  assert.equal(again.retryable, true);
  assert.deepEqual(stoppedLines(again.stage), { title: "분석에 실패했어요", body: "서버가 영상을 끝까지 분석하지 못했어요. 자세한 이유는 서버가 알려 주지 않았어요. 아래 '분석 다시 시도' 버튼을 눌러 보세요" });
  const final = viewStatus(failed("recipe_process_uncertain", false), true, { durationS: 300, maxS: 3600 });
  assert.equal(final.retryable, false);
  assert.deepEqual(stoppedLines(final.stage), { title: "분석에 실패했어요", body: "서버가 영상을 끝까지 분석하지 못했어요. 자세한 이유는 서버가 알려 주지 않았어요. 같은 영상으로는 다시 시도할 수 없어요. 홈에서 영상을 다시 골라 올려 주세요" });
  // the retry button is only promised when the status screen shows it: the server's retryable flag alone is not enough, it has to allow the retry too
  const flagOnly: RequestStatus = { request_id: "q3", state: "failed", revision: 1, error: { code: "x", retryable: true }, allowed_actions: [] };
  assert.equal(viewStatus(flagOnly, true).retryable, false);
  assert.ok(!viewStatus(flagOnly, true).stage.includes("분석 다시 시도"));
  // no one wrote the cause for the person: "the server did not say" is the whole of what is known
  assert.ok(!/너무 길|메모리|시간 초과|GPU/.test(viewStatus(failed("x"), true).stage));
});

test("906: a video over the measured 8 minutes gets that as a possible cause, a hint and not a finding; a shorter one does not", () => {
  const over = stoppedLines(viewStatus(failed("recipe_process_uncertain"), true, { durationS: 500, maxS: 3600 }).stage);
  assert.equal(over.title, "분석에 실패했어요");
  assert.match(over.body, / 8분이 넘는 영상은 처리 시간이 길어 실패할 수 있어요\. 더 짧게 잘라 올려 보세요\. /);
  assert.ok(!stoppedLines(viewStatus(failed("recipe_process_uncertain"), true, { durationS: 480, maxS: 3600 }).stage).body.includes("8분이 넘는"));
  assert.ok(!stoppedLines(viewStatus(failed("recipe_process_uncertain"), true).stage).body.includes("8분이 넘는"), "without the length there is no hint");
});

test("906: the codes that say something are said: expired, damaged, unreadable and over the server's limit", () => {
  const line = (code: string, ctx = {}) => stoppedLines(viewStatus(failed(code), true, ctx).stage);
  assert.deepEqual(line("input_expired"), { title: "올린 영상의 보관 기간이 지났어요", body: "영상을 다시 올려 주세요" });
  assert.equal(line("input_integrity_error").title, "올린 영상이 서버에서 맞지 않았어요");
  for (const code of ["media_probe_failed", "media_decode_failed"]) assert.equal(line(code).title, "서버가 영상을 읽지 못했어요", code);
  assert.match(line("media_probe_failed").body, /다른 MP4 영상을 골라 주세요/);
  assert.equal(line("resource_limit").title, "영상이 서버가 처리할 수 있는 한도를 넘었어요");
  assert.equal(line("resource_limit", { durationS: 700, maxS: 600 }).title, "영상이 너무 길어요", "with the numbers it is said with them");
  // "not cooking" keeps its own words and is not turned into a failure of the server
  assert.deepEqual(stoppedLines(viewStatus(failed("recipe_not_cooking"), true, { durationS: 5000, maxS: 600 }).stage), { title: "요리 영상이 아니에요", body: "요리하는 모습이 담긴 영상을 골라 주세요" });
});

test("906: every reason is a headline without '. ' and a body, so the status screen's split (stoppedLines) never cuts one in the wrong place", () => {
  for (const code of [undefined, "x", "input_expired", "input_integrity_error", "media_probe_failed", "resource_limit", "recipe_process_uncertain"]) {
    for (const ctx of [{}, { durationS: 700, maxS: 600 }, { durationS: 500, maxS: 3600 }]) for (const retryable of [true, false]) {
      const stage = viewStatus(failed(code, retryable), true, ctx).stage;
      const { title, body } = stoppedLines(stage);
      assert.ok(title.length > 0 && !title.includes(". "), `${code} ${JSON.stringify(ctx)}: ${stage}`);
      assert.ok(body.length > 0, stage);
      assert.equal(`${title}. ${body}`, stage);
    }
  }
});

test("906: the status screen has no 상태 새로고침 button, asks again by itself, and says why a failed analysis failed", () => {
  const status = src("app", "analysis-status.tsx");
  assert.ok(!/title="[^"]*새로고침/.test(status), "no button of this screen is a refresh button");
  assert.ok(!status.includes("새로고침하면"), "the connection message no longer sends the person to a button that is gone");
  // the screen's own timer: every 5 s while the app is in front and the analysis is not over, and at once when the app comes back
  assert.match(status, /const POLL_MS = 5000;/);
  assert.match(status, /timer=setInterval\(\(\)=>\{ if\(!settled\.current\) void refresh\(\); \},POLL_MS\);/);
  assert.match(status, /settled\.current=view\.phase==="ready"\|\|view\.phase==="failed"\|\|view\.phase==="cancelled";/);
  assert.match(status, /AppState\.addEventListener\("change",state=>\{if\(state==="active"\)\{void refresh\(\);start\(\);\}else stop\(\);\}\)/);
  // the reason: the video's length and the server's limit go into viewStatus, the limit is asked for once for a failed request
  assert.match(status, /viewStatus\(status,!!pointer\?\.inputRef,\{durationS:pointer\?\.durationSeconds,maxS\}\)/);
  assert.match(status, /const failedId=status\?\.state==="failed"\?status\.request_id:null;/);
  assert.match(status, /recipeStepsCaps\(owner\)/);
  // the text under the ring is the reason, and a retry button is there only when the server allows a retry
  assert.match(status, /\{stopped&&stoppedText\.body\?<Text style=\{\[s\.body,\{textAlign:"center"\}\]\}>\{stoppedText\.body\}<\/Text>:null\}/);
  assert.match(status, /\{view\.retryable\?<Button title="분석 다시 시도"/);
  // the 8-minute note under a running analysis uses the same measured length as the failure hint
  assert.match(status, /pointer.durationSeconds>LONG_NOTICE_S/);
});
