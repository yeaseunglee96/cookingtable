// Upload limits follow what the server advertises: numbered pieces (4 GiB, 60 min) or the old single file (32 MiB, 60 s).
import assert from "node:assert/strict";
import { test } from "node:test";
import { applyCaps, LIMITS, problems } from "../src/lib/limits";

const mp4 = (mb: number, s: number) => ({ mime: "video/mp4", bytes: mb * 1048576, duration: s });

test("offline defaults match the resumable server until capabilities arrive", () => {
  assert.equal(LIMITS.bytes, 4 * 1024 * 1024 * 1024);
  assert.equal(LIMITS.seconds, 3600);
  assert.deepEqual(problems(mp4(4000, 3600)), []);
  assert.deepEqual(problems(mp4(4000, 3601)), ["60분 이하만 받아요(이 영상 60.1분)"]);
});

test("Android MP4-family MIME types reach the server's codec probe", () => {
  for (const mime of ["video/mp4", "video/quicktime", "video/3gpp", "video/x-m4v"])
    assert.deepEqual(problems({ mime, bytes: 1048576, duration: 30 }), [], mime);
  assert.match(problems({ mime: "video/webm", bytes: 1048576, duration: 30 })[0], /MP4·MOV·3GP·M4V/);
});

test("resumable_upload sets 400 MiB and 1290 s", () => {
  assert.equal(applyCaps({ media_limits: { max_bytes: 33554432, max_duration_s: 60 },
    resumable_upload: { chunk_bytes: 16777216, max_total_bytes: 419430400, max_duration_s: 1290 } }), true);
  assert.equal(LIMITS.bytes, 419430400);
  assert.equal(LIMITS.seconds, 1290);
  assert.deepEqual(problems(mp4(300, 1200)), []);
  assert.deepEqual(problems(mp4(300, 1300)), ["21.5분 이하만 받아요(이 영상 21.7분)"]);
});

test("without resumable_upload the old single-file limits apply", () => {
  assert.equal(applyCaps({ media_limits: { max_input_bytes: 33554432, max_duration_s: 60 } }), false);
  assert.equal(LIMITS.bytes, 33554432);
  assert.equal(LIMITS.seconds, 60);
  assert.deepEqual(problems(mp4(10, 90)), ["60초 이하만 받아요(이 영상 90초)"]);
});

// ---- S15P31E109-882: the size limit is told in words a person reads, with the video's own size ----
import { fmtBytes, issueText, limitIssues, limitLine, span } from "../src/lib/limits";

test("sizes read as GB from 1 GiB and as MB below", () => {
  assert.equal(fmtBytes(4 * 1024 * 1024 * 1024), "4GB");
  assert.equal(fmtBytes(5.5 * 1024 * 1024 * 1024), "5.5GB");
  assert.equal(fmtBytes(1073741824 - 1), "1024MB", "just under 1 GiB stays in MB");
  assert.equal(fmtBytes(400 * 1048576), "400MB");
  assert.equal(fmtBytes(1048576), "1MB");
  assert.equal(fmtBytes(300 * 1024), "300KB");
  assert.equal(fmtBytes(1), "1KB");
  assert.equal(fmtBytes(0), "0MB");
  assert.equal(fmtBytes(-5), "0MB");
  assert.equal(span(1290), "21.5분");
});

test("a recording over the size limit says the limit and its own size (it said 4096MB 이하만 받아요 before)", () => {
  applyCaps({ resumable_upload: { max_total_bytes: 4 * 1024 * 1024 * 1024, max_duration_s: 3600 } });
  assert.deepEqual(problems(mp4(5000, 100)), ["4GB 이하만 받아요(이 영상 4.9GB)"]);
  assert.deepEqual(problems(mp4(4096, 100)), []);
  applyCaps({ resumable_upload: { max_total_bytes: 400 * 1048576, max_duration_s: 3600 } });
  assert.deepEqual(problems(mp4(500, 100)), ["400MB 이하만 받아요(이 영상 500MB)"]);
  assert.equal(limitLine(), "영상은 400MB 이하, 60분 이하만 올릴 수 있어요");
  applyCaps({ resumable_upload: { max_total_bytes: 4 * 1024 * 1024 * 1024, max_duration_s: 3600 } });
  assert.equal(limitLine(), "영상은 4GB 이하, 60분 이하만 올릴 수 있어요");
});

test("the same issues carry the numbers for a screen that says the limit in its own words", () => {
  applyCaps({ resumable_upload: { max_total_bytes: 4 * 1024 * 1024 * 1024, max_duration_s: 3600 } });
  const issues = limitIssues({ mime: "video/webm", bytes: 5 * 1024 * 1024 * 1024, duration: 4000 });
  assert.deepEqual(issues, [{ kind: "type", type: "video/webm" }, { kind: "size", limit: 4 * 1024 ** 3, actual: 5 * 1024 ** 3 }, { kind: "length", limit: 3600, actual: 4000 }]);
  assert.deepEqual(issues.map(issueText), problems({ mime: "video/webm", bytes: 5 * 1024 ** 3, duration: 4000 }));
  assert.equal(issueText({ kind: "length", limit: 1290, actual: 1500, analysis: true }), "자동 단계 나누기는 21.5분 이하만 받아요(이 영상 25분)");
  assert.deepEqual(limitIssues(mp4(10, 30)), []);
});
