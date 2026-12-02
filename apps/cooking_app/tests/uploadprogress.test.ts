// S15P31E109-882: the words and numbers of the upload line: "38.0/102.8MB · 약 1분 남음", and that the screens which read the line (status-bar notice, web 보내기) still read it
import assert from "node:assert/strict";
import { test } from "node:test";
import { parseDetail, uploadNotice } from "../src/lib/bgnotice";
import { progressOf } from "../src/lib/sendflow";
import { amountText, checkLine, extraOf, leftText, sentenceOf, sizeText, uploadLine } from "../src/lib/uploadprogress";

const MB = 1048576, GB = 1073741824;

test("how much is up: one unit for both numbers, MB below 1 GiB and GB from there", () => {
  assert.equal(amountText(38 * MB, 102.8 * MB), "38.0/102.8MB");
  assert.equal(amountText(0, 102.8 * MB), "0.0/102.8MB");
  assert.equal(amountText(0.9 * GB, 4.2 * GB), "0.9/4.2GB");
  assert.equal(amountText(500 * MB, 100 * MB), "100.0/100.0MB", "never more than the total");
  assert.equal(sizeText(102.8 * MB), "102.8MB");
  assert.equal(sizeText(2 * GB), "2.0GB");
});

test("the time left is rounded the way a person says it", () => {
  assert.equal(leftText(null), "");
  assert.equal(leftText(undefined), "");
  assert.equal(leftText(Number.NaN), "");
  assert.equal(leftText(-1), "");
  assert.equal(leftText(0), "곧 끝나요");
  assert.equal(leftText(9.9), "곧 끝나요");
  assert.equal(leftText(10), "약 10초 남음");
  assert.equal(leftText(12), "약 20초 남음");
  assert.equal(leftText(49), "약 50초 남음");
  assert.equal(leftText(50), "약 1분 남음");
  assert.equal(leftText(89), "약 1분 남음");
  assert.equal(leftText(90), "약 2분 남음");
  assert.equal(leftText(600), "약 10분 남음");
  assert.equal(leftText(3600), "약 1시간 남음");
  assert.equal(leftText(3600 + 60 * 5), "약 1시간 5분 남음");
});

test("the line while the file is read for its fingerprint has no number until a number is known", () => {
  assert.equal(checkLine(0, 102.8 * MB), "원본 확인 중… (영상 102.8MB)");
  assert.equal(checkLine(51.4 * MB, 102.8 * MB), "원본 확인 중… 50%");
  assert.equal(checkLine(102.8 * MB, 102.8 * MB), "원본 확인 중… 100%");
  assert.equal(checkLine(0, 0), "원본 확인 중… (영상 0.0MB)");
});

test("the upload line: percent, how much, the time left once the pace is known, how often the connection was made again", () => {
  assert.equal(uploadLine({ sent: 0, size: 100 * MB }), "원본 영상 올리는 중… 0% · 0.0/100.0MB");
  assert.equal(uploadLine({ sent: 37 * MB, size: 100 * MB, etaS: 63 * 1.2 }), "원본 영상 올리는 중… 37% · 37.0/100.0MB · 약 1분 남음");
  assert.equal(uploadLine({ sent: 100 * MB, size: 100 * MB, etaS: 0, retries: 2 }), "원본 영상 올리는 중… 100% · 100.0/100.0MB · 곧 끝나요 · 다시 연결 2회");
  assert.equal(uploadLine({ sent: 5, size: 0 }), "원본 영상 올리는 중… 0% · 0.0/0.0MB");
});

test("the other screens still read the new lines: the first number is the percent and the keywords keep their meaning", () => {
  const up = uploadLine({ sent: 37 * MB, size: 100 * MB, etaS: 80, retries: 1 });
  assert.deepEqual(parseDetail(up), { phase: "upload", percent: 37 });
  assert.deepEqual(progressOf(up), { phase: "upload", pct: 10 + Math.floor(37 * 0.88) });
  const check = checkLine(0, 102.8 * MB);
  assert.deepEqual(parseDetail(check), { phase: "check", percent: null });
  assert.equal(progressOf(check).phase, "check");
  assert.deepEqual(parseDetail(checkLine(40 * MB, 100 * MB)), { phase: "check", percent: 40 });
  // lines that are neither: keeping the copy and getting ready to go on say nothing the notice or the web screen would read as a phase
  for (const other of ["영상을 앱에 보관하는 중…", "멈춘 곳에서 이어서 올릴 준비 중…"]) {
    assert.deepEqual(parseDetail(other), { phase: "other", percent: null }, other);
    assert.equal(progressOf(other).phase, "start", other);
  }
});

test("what the 분석 screen shows besides the percent is read from the same line", () => {
  assert.deepEqual(extraOf(uploadLine({ sent: 37 * MB, size: 100 * MB, etaS: 100, retries: 2 })), { amount: "37.0 / 100.0MB", left: "약 2분 남음", retries: 2, size: "" });
  assert.deepEqual(extraOf(uploadLine({ sent: 0, size: 4.2 * GB })), { amount: "0.0 / 4.2GB", left: "", retries: 0, size: "" });
  assert.deepEqual(extraOf(checkLine(0, 102.8 * MB)), { amount: "", left: "", retries: 0, size: "102.8MB" });
  assert.deepEqual(extraOf("분석 요청 중…"), { amount: "", left: "", retries: 0, size: "" });
  assert.deepEqual(extraOf(""), { amount: "", left: "", retries: 0, size: "" });
  assert.equal(sentenceOf("check", checkLine(0, MB)), "보낼 영상을 확인하고 있어요");
  assert.equal(sentenceOf("request", "분석 요청 중…"), "서버에 분석을 맡기고 있어요");
  assert.equal(sentenceOf("upload", uploadLine({ sent: 1, size: 2 })), "영상을 서버로 보내고 있어요");
  assert.equal(sentenceOf("other", "영상을 앱에 보관하는 중…"), "영상을 이 휴대폰에 보관하고 있어요");
  assert.equal(sentenceOf("other", "멈춘 곳에서 이어서 올릴 준비 중…"), "멈춘 곳에서 이어서 올릴 준비를 하고 있어요");
  assert.equal(sentenceOf("other", ""), "영상을 서버로 보내고 있어요");
});

// S15P31E109-968: after 단계 나누기 is pressed and before the first line of progress nothing is being sent, so the screen says it is getting ready
test("968: the sentence before the first line of progress says it is getting ready; every other sentence stays as it was", () => {
  assert.equal(sentenceOf("prepare", ""), "시작을 준비하고 있어요");
  assert.equal(sentenceOf("prepare", uploadLine({ sent: 1, size: 2 })), "시작을 준비하고 있어요", "the phase decides, the line is not read");
  // the phase the 분석 screen reads from an empty line is still "other", with the same answer as before
  assert.deepEqual(parseDetail(""), { phase: "other", percent: null });
  assert.equal(sentenceOf("other", ""), "영상을 서버로 보내고 있어요");
  assert.equal(sentenceOf("check", checkLine(0, MB)), "보낼 영상을 확인하고 있어요");
  assert.equal(sentenceOf("request", "분석 요청 중…"), "서버에 분석을 맡기고 있어요");
});

test("the status-bar notice says how much is up beside the percent, and nothing changes for a line without it", () => {
  const up = { dish: "김치찌개", lengthS: 120, params: {}, startedAt: 0, now: 60_000, reduceMotion: false, uploadT0: 10_000, uploadP0: 10 };
  const withAmount = uploadNotice({ ...up, detail: uploadLine({ sent: 37 * MB, size: 100 * MB, etaS: 80 }) });
  assert.equal(withAmount.body, "1/4 원본 영상 올리기 · 37% · 37.0 / 100.0MB");
  assert.equal(withAmount.progress, 37);
  assert.equal(uploadNotice({ ...up, detail: "원본 영상 올리는 중… 25%" }).body, "1/4 원본 영상 올리기 · 25%");
});
