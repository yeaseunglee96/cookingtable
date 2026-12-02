// S15P31E109-936: 로그아웃하면 이 휴대폰의 앱 데이터를 모두 지운다(기기 설정과 서버 정리 작업만 남김).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { DELETE_ACCOUNT_NOTE, deleteAccountBody, hasPaidRewards, keysToWipe, logoutBody } from "../src/lib/logoutwipe";

test("계정의 흔적(초안·대기열·캐시·알림 기록)은 지우고, 기기 설정과 서버 정리 목록은 남긴다", () => {
  const all = [
    "cooking-app-v1", "cooking-app-draft-v1", "cooking-app-service", "cooking-app-upload", "cooking-review-queue-v1", "cooking-rating-v1",
    "cooking-content-feedback-v1", "cooking-content-feedback-answered-v1", "cooking-analysis-pointers-v1", "cooking-reward-paid-noticed-v1:u1",
    "cooking-train-default", "recipick-feed-v1", "recipick-closed-analysis-cards-v1", "recipick-short-job-v1", "recipick-unsent-uploads-v1",
    "recipick-record-followed", "recipick-record-spots", "recipick-last-owner-v1", "recipick-login-offered",
    "recipick-guest-id", "recipick-onboarded", "recipick-capture-spot", "recipick-share-style", "recipick-blog-design", "recipick-short-voice",
    "recipick-upload-purge-queue-v1", "recipick-sound-watch", "expo.modules.something", "@react-navigation/state",
  ];
  const wiped = keysToWipe(all);
  for (const k of ["cooking-app-draft-v1", "cooking-review-queue-v1", "cooking-rating-v1", "cooking-analysis-pointers-v1", "cooking-reward-paid-noticed-v1:u1",
    "recipick-feed-v1", "recipick-unsent-uploads-v1", "recipick-record-followed", "recipick-record-spots", "recipick-last-owner-v1", "recipick-closed-analysis-cards-v1"])
    assert.ok(wiped.includes(k), k);
  // 고른 블로그 스타일(S15P31E109-978)은 숏폼 스타일처럼 이 휴대폰의 설정이라 로그아웃해도 남는다
  for (const k of ["cooking-app-v1", "cooking-app-service", "recipick-guest-id", "recipick-onboarded", "recipick-capture-spot", "recipick-upload-purge-queue-v1",
    "recipick-share-style", "recipick-blog-design", "recipick-sound-watch", "expo.modules.something", "@react-navigation/state"])
    assert.ok(!wiped.includes(k), k);
});

test("확인 창은 사실대로 말한다: 다 지워지고, 서버 기록은 다시 로그인하면 돌아오며, 못 올린 기록 수", () => {
  assert.equal(logoutBody(0), "이 휴대폰에 저장된 요리 영상·사진과 작성 중인 기록이 지워져요. 계정과 서버에 올린 기록·포인트는 다시 로그인하면 그대로 돌아와요.");
  assert.match(logoutBody(2), /아직 서버에 올리지 못한 기록 2개는 사라져요/);
});

test("설정의 로그아웃은 토큰을 지운 뒤 이 휴대폰을 비우고, 옛 문구('그대로 남아요')는 없다", () => {
  const settings = readFileSync(join(__dirname, "..", "src", "app", "(tabs)", "settings.tsx"), "utf8");
  assert.ok(!settings.includes('"이 휴대폰의 기록은 그대로 남아요."'));
  assert.match(settings, /body: logoutBody\(/);
  assert.match(settings, /await Auth\.logout\(\);[\s\S]{0,200}await wipeForLogout\(\);/);
  const state = readFileSync(join(__dirname, "..", "src", "lib", "state.tsx"), "utf8");
  // the records are emptied without marking them deleted, so the same account's next login brings the server's records back
  const body = state.slice(state.indexOf("wipeForLogout: async"), state.indexOf("wipeForLogout: async") + 1600);
  assert.ok(body.length > 100);
  assert.doesNotMatch(body, /markDeleted\(/);
  assert.match(body, /others: \{\}/);
  assert.match(body, /keysToWipe\(/);
});

// S15P31E109-938 (장효준 11/17): 계정 삭제 확인 창은 사실대로, 삭제가 끝나면 로그아웃처럼 이 휴대폰을 비운다
test("계정 삭제 확인 창: 서버와 휴대폰 모두 지워지고 되돌릴 수 없음, 지급받은 사람에게만 증거 안내", () => {
  assert.equal(deleteAccountBody(false), "서버와 이 휴대폰에 있는 기록·영상·사진이 모두 지워지고 되돌릴 수 없어요.");
  assert.equal(deleteAccountBody(true), "서버와 이 휴대폰에 있는 기록·영상·사진이 모두 지워지고 되돌릴 수 없어요.\n받은 리워드 기록은 지급 증거로 남아요(이름은 지워져요).");
  assert.doesNotMatch(deleteAccountBody(false), /남아요/, "옛 문구 '이 휴대폰의 기록은 남아요'가 돌아오지 않는다");
});

// S15P31E109-970: 설정 › 계정 삭제 아래 설명이 "휴대폰 속 기록은 남아요"로 남아 있어, 실제 동작(서버와 휴대폰 모두 삭제)·확인 창과 달랐다
test("설정의 계정 삭제 설명은 확인 창과 같은 사실을 말한다: 서버와 이 휴대폰 모두 지워지고 복구할 수 없다", () => {
  assert.equal(DELETE_ACCOUNT_NOTE, "서버와 이 휴대폰에 저장된 기록·영상·사진을 모두 삭제해요. 삭제한 데이터는 복구할 수 없어요.");
  assert.doesNotMatch(DELETE_ACCOUNT_NOTE, /남아요/, "옛 문구 '휴대폰 속 기록은 남아요'가 돌아오지 않는다");
  // 확인 창과 같은 범위: 어디(서버·이 휴대폰)의 무엇(기록·영상·사진)이 지워지는가
  for (const word of ["서버", "이 휴대폰", "기록", "영상", "사진"]) {
    assert.ok(DELETE_ACCOUNT_NOTE.includes(word), `설명에 '${word}'`);
    assert.ok(deleteAccountBody(false).includes(word), `확인 창에 '${word}'`);
  }
  const src = readFileSync(join(__dirname, "..", "src", "app", "(tabs)", "settings.tsx"), "utf8");
  assert.ok(src.includes("<Text style={s.small}>{DELETE_ACCOUNT_NOTE}</Text>"), "설정 화면이 이 문구를 그대로 보인다");
  assert.doesNotMatch(src, /휴대폰 속 기록은 남아요/, "설정 화면에 옛 문구가 남지 않는다");
});

test("지급 여부는 /participation/me/rewards 답으로 판단한다: paid·sent가 있을 때만", () => {
  const r = (paid: number, sent: number, states: string[]) => ({ totals: { paid, sent }, items: states.map((state) => ({ state })) });
  assert.equal(hasPaidRewards(null), false, "답을 못 받으면 안내하지 않는다");
  assert.equal(hasPaidRewards(r(0, 0, [])), false);
  assert.equal(hasPaidRewards(r(0, 0, ["queue", "held", "rejected", "reading"])), false, "확인 중·거절은 지급이 아니다");
  assert.equal(hasPaidRewards(r(1, 0, ["paid"])), true);
  assert.equal(hasPaidRewards(r(0, 1, ["sent"])), true);
  assert.equal(hasPaidRewards(r(0, 0, ["sent"])), true, "합계가 비어도 영상 상태로 안다");
});

test("설정의 계정 삭제는 성공한 뒤 로그아웃과 같은 비우기를 하고, 기록을 넘겨받게 두지 않는다", () => {
  const src = readFileSync(join(__dirname, "..", "src", "app", "(tabs)", "settings.tsx"), "utf8");
  const body = src.slice(src.indexOf("async function deleteAccount()"), src.indexOf("async function connectSvc("));
  assert.ok(body.includes("deleteAccountBody(paid)") && body.includes("hasPaidRewards(await Svc.fetchParticipationRewards())"), body);
  const del = body.indexOf("await Svc.deleteAccount()"), wipe = body.indexOf("await wipeForLogout()");
  assert.ok(del > 0 && wipe > del, "서버에서 지워진 뒤에만 휴대폰을 비운다(실패하면 아무것도 지우지 않는다)");
  assert.ok(!body.includes("detachRecords") && !body.includes("markDeleted("), "기록을 남기거나 삭제 표시를 쓰지 않는다");
  assert.doesNotMatch(body, /이 휴대폰의 기록은 남아요/);
});
