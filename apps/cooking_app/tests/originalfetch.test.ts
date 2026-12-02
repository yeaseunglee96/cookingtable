// S15P31E109-938 시안 B안: 휴대폰에 영상이 없는 기록으로 숏폼을 만들 때 보관된 원본을 받는 화면(app/original.tsx)의 막대·받은 양·남은 시간 문구.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { amountLine, CALC_TEXT, etaSeconds, fraction, remainLine, totalOf, WARMUP_S, whyLine } from "../src/lib/originalfetch";

const MB = 1048576;

test("전체 크기: 받는 쪽이 알려 준 크기를 먼저, 없으면(-1) 서버 size_bytes", () => {
  assert.equal(totalOf(36 * MB, 37 * MB), 37 * MB);
  assert.equal(totalOf(36 * MB, -1), 36 * MB);
  assert.equal(totalOf(0, -1), 0);
});

test("막대 비율은 0~1, 전체를 모르면 0", () => {
  assert.equal(fraction(21 * MB, 36 * MB), 21 / 36);
  assert.equal(fraction(40 * MB, 36 * MB), 1);
  assert.equal(fraction(5 * MB, 0), 0);
  assert.equal(fraction(0, 36 * MB), 0);
});

test("받은 양: 시안처럼 '21 / 36MB', 10MB 아래는 소수 한 자리, 전체를 모르면 받은 양만", () => {
  assert.equal(amountLine(21 * MB, 36 * MB), "21 / 36MB");
  assert.equal(amountLine(0, 36 * MB), "0 / 36MB");
  assert.equal(amountLine(40 * MB, 36 * MB), "36 / 36MB");
  assert.equal(amountLine(1.5 * MB, 4.2 * MB), "1.5 / 4.2MB");
  assert.equal(amountLine(21 * MB, 0), "21MB");
});

test("남은 시간: 처음 몇 초·받은 것 없음·전체 모름이면 계산 중", () => {
  assert.equal(remainLine(5 * MB, 36 * MB, WARMUP_S - 0.5), CALC_TEXT);
  assert.equal(remainLine(0, 36 * MB, 10), CALC_TEXT);
  assert.equal(remainLine(5 * MB, 0, 10), CALC_TEXT);
  assert.equal(etaSeconds(5 * MB, 36 * MB, 1), null);
});

test("남은 시간은 지금까지 받은 속도로 잰다: 21MB를 28초에 받았으면 15MB는 20초", () => {
  assert.equal(Math.round(etaSeconds(21 * MB, 36 * MB, 28)!), 20);
  assert.equal(remainLine(21 * MB, 36 * MB, 28), "약 20초 남았어요");
  assert.equal(remainLine(21 * MB, 36 * MB, 27), "약 20초 남았어요");   // 19.3초 → 5초 단위로 올림
});

test("남은 시간 반올림: 10초 미만 곧, 1분 넘으면 분, 1시간 넘으면 시간", () => {
  assert.equal(remainLine(35 * MB, 36 * MB, 10), "곧 끝나요");
  assert.equal(remainLine(36 * MB, 36 * MB, 10), "거의 다 받았어요");
  assert.equal(remainLine(10 * MB, 20 * MB, 70), "약 1분 남았어요");
  assert.equal(remainLine(1 * MB, 10 * MB, 30), "약 5분 남았어요");   // 270초
  assert.equal(remainLine(1 * MB, 100 * MB, 60), "약 1시간 39분 남았어요");   // 5940초
});

test("설명 문구에 요리 이름, 비면 '이 요리'", () => {
  assert.equal(whyLine("불고기"), "이 휴대폰에는 불고기 영상이 없어서\n서버에 보관된 원본을 받아 와요.");
  assert.match(whyLine("  "), /이 요리 영상이 없어서/);
});

test("숏폼은 서버 원본에서 먼저 만들고(-950), 원본 받기 화면은 진행·그만 받기를 넘기며 임시 파일을 지운다", () => {
  const root = join(__dirname, "..");
  const share = readFileSync(join(root, "src/app/share/[kind].tsx"), "utf8");
  assert.doesNotMatch(share, /pathname: "\/original"/, "-950: the server cuts the short from its original; the video is not fetched to the phone first");
  const pub = readFileSync(join(root, "src/lib/publish.ts"), "utf8");
  assert.match(pub, /shortFromOriginal\(rec, tone, steps/);
  assert.match(pub, /form\.append\("record_id", rec\.id\)/);
  const screen = readFileSync(join(root, "src/app/original.tsx"), "utf8");
  assert.match(screen, /그만 받기/);
  assert.match(screen, /ctl\.abort\(\)/);
  assert.match(screen, /startShort\(/);
  const fetcher = readFileSync(join(root, "src/lib/serveroriginal.ts"), "utf8");
  assert.match(fetcher, /downloadFileAsync\([^)]*onProgress[^)]*signal/);
  assert.match(fetcher, /finally \{\s*for \(const f of \[got, tmp\]\)/);
});
