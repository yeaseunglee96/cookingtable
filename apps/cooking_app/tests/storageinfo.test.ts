// 설정 > 이 휴대폰에 저장된 데이터 (S15P31E109-909, 팀원 QA 11/17): "영상 저장 공간" did not say whose space it was. Every line now names what it counts, and the phone's free
// space is its own line with its own name. lib/storageinfo.ts has no React and no device module.
import assert from "node:assert/strict";
import { test } from "node:test";
import { formatBytes, storageRows } from "../src/lib/storageinfo";

test("sizes are told as the phone's settings tell them: GB with one decimal, whole MB, and a clip under 1MB is not '0MB'", () => {
  assert.equal(formatBytes(0), "0MB");
  assert.equal(formatBytes(-5), "0MB");
  assert.equal(formatBytes(NaN), "0MB");
  assert.equal(formatBytes(Infinity), "0MB");
  assert.equal(formatBytes(300_000), "1MB 미만", "it used to read 0MB although a video is there");
  assert.equal(formatBytes(499_999), "1MB 미만");
  assert.equal(formatBytes(500_000), "1MB");
  assert.equal(formatBytes(123_456_789), "123MB");
  assert.equal(formatBytes(999_000_000), "999MB");
  assert.equal(formatBytes(999_600_000), "1.0GB", "no '1000MB'");
  assert.equal(formatBytes(1_234_000_000), "1.2GB");
  assert.equal(formatBytes(23_400_000_000), "23.4GB");
});

test("the video line says whose space it is, with the count under it", () => {
  const [videos] = storageRows({ space: { count: 3, bytes: 123_456_789 }, free: null, records: 5 });
  assert.equal(videos.key, "videos");
  assert.equal(videos.label, "이 앱이 휴대폰에 저장한 영상 용량");
  assert.equal(videos.value, "123MB");
  assert.equal(videos.hint, "영상 3개");
});

test("while the videos are still being measured the line says so; with none saved it says that", () => {
  assert.equal(storageRows({ space: null, free: null, records: 0 })[0].value, "확인 중…");
  assert.equal(storageRows({ space: null, free: null, records: 0 })[0].hint, "");
  const none = storageRows({ space: { count: 0, bytes: 0 }, free: null, records: 2 })[0];
  assert.equal(none.value, "0MB");
  assert.equal(none.hint, "아직 저장한 영상이 없어요");
});

test("the phone's free space is a separate line with its own name and says it is the whole phone's", () => {
  const rows = storageRows({ space: { count: 1, bytes: 5_000_000 }, free: 23_400_000_000, records: 1 });
  assert.deepEqual(rows.map((r) => r.key), ["videos", "free", "records"]);
  const free = rows[1];
  assert.equal(free.label, "휴대폰 남은 저장 공간");
  assert.equal(free.value, "23.4GB");
  assert.match(free.hint, /휴대폰 전체/);
  assert.notEqual(free.label, rows[0].label);
});

test("where the free space cannot be read (the web) the line is left out instead of showing a wrong number", () => {
  const rows = storageRows({ space: { count: 1, bytes: 5_000_000 }, free: null, records: 1 });
  assert.deepEqual(rows.map((r) => r.key), ["videos", "records"]);
});

test("the recorded dishes line is as it was", () => {
  const last = storageRows({ space: null, free: null, records: 7 }).at(-1)!;
  assert.deepEqual([last.key, last.label, last.value], ["records", "기록한 요리", "7개"]);
});

test("no line is called the ambiguous '영상 저장 공간' and every label is distinct", () => {
  const rows = storageRows({ space: { count: 2, bytes: 1 }, free: 1_000_000_000, records: 2 });
  for (const r of rows) assert.doesNotMatch(r.label, /^영상 저장 공간$/);
  assert.equal(new Set(rows.map((r) => r.label)).size, rows.length);
});
