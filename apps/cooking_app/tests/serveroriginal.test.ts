// S15P31E109-938 (QA 11/17 이예승): 로그아웃(-936)으로 휴대폰 영상이 지워진 예전 기록으로 숏폼을 만들면 "기기에 원본 영상이 없어요"가 떴다.
// 이제 서버에 남은 원본(GET /records/{clientId}/original)을 받아 기록 영상으로 다시 두고, 서버에도 없으면 누르기 전에 말한다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { fetchingText, NOWHERE_PHOTOS_TEXT, NOWHERE_TEXT, readOriginal, shortSourceNote } from "../src/lib/originalcore";
import { shortPhase } from "../src/lib/shortJob";

const O = "https://k15e109.p.ssafy.io";

test("서버 답: 상대 주소에는 서비스 origin을 붙이고, 모르는 모양은 none", () => {
  assert.deepEqual(readOriginal({ state: "ready", url: "/api/app/v1/records/original/a.mp4?exp=1&sig=x", size_bytes: 5 }, O),
    { state: "ready", url: `${O}/api/app/v1/records/original/a.mp4?exp=1&sig=x`, size: 5 });
  assert.deepEqual(readOriginal({ state: "ready", url: "https://x/y.mp4" }, O), { state: "ready", url: "https://x/y.mp4", size: 0 });
  assert.deepEqual(readOriginal({ state: "none" }, O), { state: "none" });
  assert.deepEqual(readOriginal({ state: "ready" }, O), { state: "none" });
  assert.deepEqual(readOriginal(null, O), { state: "none" });
});

test("받는 중 문구는 숏폼 진행 막대를 서버 그리기(92%)로 잘못 보내지 않는다", () => {
  assert.equal(shortPhase(fetchingText(30 * 1024 * 1024)), "prepare");
  assert.equal(shortPhase(fetchingText(0)), "prepare");
  assert.match(fetchingText(30 * 1024 * 1024), /30MB/);
});

test("누르기 전 안내: 휴대폰·서버 어디에도 없을 때만, 사진도 없으면 버튼을 막는다", () => {
  assert.equal(shortSourceNote({ onPhone: true, onServer: false, photos: false }), null);
  assert.equal(shortSourceNote({ onPhone: false, onServer: true, photos: false }), null);
  assert.equal(shortSourceNote({ onPhone: false, onServer: null, photos: false }), null);   // 모름(오프라인): 막지 않는다
  assert.deepEqual(shortSourceNote({ onPhone: false, onServer: false, photos: false }), { text: NOWHERE_TEXT, blocked: true });
  assert.deepEqual(shortSourceNote({ onPhone: false, onServer: false, photos: true }), { text: NOWHERE_PHOTOS_TEXT, blocked: false });
});

test("숏폼·영상 공유는 휴대폰에 없으면 서버 원본을 받아 쓴다", () => {
  const pub = readFileSync(join(__dirname, "../src/lib/publish.ts"), "utf8");
  assert.match(pub, /restoreVideo\(rec\.id, say\)/);
  const share = readFileSync(join(__dirname, "../src/app/share/[kind].tsx"), "utf8");
  assert.equal((share.match(/restoreVideo\(rec\.id/g) ?? []).length, 2);
  assert.doesNotMatch(share, /"기기에 원본 영상이 없어요"/);
  assert.match(share, /source\?\.blocked/);
});
