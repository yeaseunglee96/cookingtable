// S15P31E109-938 (QA 4회차 d6): 검수를 끝낸(그대로 확인) 요리가 '내 요리'에 안 보인다.
// 검수 완료는 확인 내용을 서버에 접수할 뿐 기록을 만들지 않는다. 기록은 레시피 카드의 "내 요리에 저장하기"로 생긴다.
// 검수 직후 화면이 저장 전임을 말하고, "마치기"는 묻지 않고 바로 저장하는지 본다(13:35 이예승 QA 뒤).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { acceptedNote, afterAcceptButton, finishSavedNote, homeDraftCard, saveOnFinish, savedToMine } from "../src/lib/reviewsave";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");

test("같은 id의 기록이 기록장에 있어야 저장된 것", () => {
  assert.equal(savedToMine([{ id: "a" }, { id: "b" }], "b"), true);
  assert.equal(savedToMine([{ id: "a" }], "b"), false);
  assert.equal(savedToMine([], "b"), false);
});

test("검수 직후 글: 저장 전이면 '내 요리'에 아직 없다고 말한다", () => {
  assert.match(acceptedNote("sent", true, false), /^확인 내용이 서버에 접수됐어요\.\n아직 '내 요리'에는 저장되지 않았어요/);
  assert.equal(acceptedNote("sent", true, true), "확인 내용이 서버에 접수됐어요.");
  assert.match(acceptedNote("local", true, false), /서버 접수 여부를 확인하지 못했어요\.\n아직 '내 요리'/);
  assert.match(acceptedNote("local", false, true), /^확인 내용을 이 기기에만 보관했어요/);
});

test("검수 뒤 큰 버튼은 저장까지 한다는 이름, 마치기는 견본이 아니면 묻지 않고 저장한다", () => {
  assert.equal(afterAcceptButton(false), "레시피 카드 만들고 저장하기");
  assert.equal(afterAcceptButton(true), "레시피 카드 보기");
  assert.equal(saveOnFinish({}), true);
  assert.equal(saveOnFinish({ sample: false }), true);
  assert.equal(saveOnFinish({ sample: true }), false);
  assert.equal(finishSavedNote("saved"), "'내 요리'에 저장했어요");
  assert.equal(finishSavedNote("updated"), "'내 요리'의 기록을 고쳤어요");
  assert.match(acceptedNote("sent", true, false), /'마치기'를 누르면 바로 저장되고/);
});

test("결과 화면이 이 규칙을 쓴다: 마치기와 평가 뒤 마치기는 질문 없이 카드 화면과 같은 저장 함수로 저장한다", () => {
  const r = src("app", "result.tsx");
  assert.match(r, /title="마치기" kind="ghost" onPress=\{\(\) => \{ void withQuality\(\(\) => \{ void finishAndSave\(\); \}\); \}\}/);
  assert.match(r, /title="확인을 마치고 평가하기"[^\n]*afterRating\.current = \(\) => \{ void finishAndSave\(\); \};/);
  assert.match(r, /saveDraftToMine\(recordFromDraft\(cur, data\.markDefault\), draftUri, data\.records,/);
  assert.match(r, /clearDraft: \(\) => setDraft\(null, null\)/);
  assert.ok(!r.includes("chooseLeave"), "no question before leaving any more");
  assert.ok(!r.includes("finishOrSave"));
  // the card screen saves a draft with the same function
  assert.match(src("app", "card.tsx"), /await saveDraftToMine\(rec, draftUri, records\.current, \{/);
  assert.match(r, /acceptedNote\(accepted, !!draft\.readId, savedHere\)/);
  assert.match(r, /title=\{afterAcceptButton\(savedHere\)\}/);
  assert.match(src("app", "(tabs)", "index.tsx"), /homeDraftCard\(\{ dish: draft\.dish, confirmed: !!draft\.confirmMode, saved: savedToMine\(data\.records, draft\.id\),\n\s+alreadySavedCopy: alreadySaved\(draft, data\.records\) \}\)/);
});

// S15P31E109-938 (QA 0.4.4 이예승): 영상 평가(단계 확인·별점)를 마친 뒤에도 홈에 "단계 이어서 확인하기"가 남았다.
test("홈 카드: 저장까지 끝난 기록이면 없고, 저장만 남았으면 저장하라고, 확인 중이면 이어서 하라고 말한다", () => {
  // the record is in 내 요리 and the review is done (or the draft is just a copy of the saved record): nothing left, no card
  assert.equal(homeDraftCard({ dish: "볶음밥", confirmed: true, saved: true, alreadySavedCopy: false }), null);
  assert.equal(homeDraftCard({ dish: "볶음밥", confirmed: false, saved: true, alreadySavedCopy: true }), null);
  // review done, not saved: the one thing left is the save, and the button says so
  const toSave = homeDraftCard({ dish: "볶음밥", confirmed: true, saved: false, alreadySavedCopy: false });
  assert.ok(toSave);
  assert.equal(toSave.button, "레시피 카드 만들고 저장하기");
  assert.equal(toSave.button, afterAcceptButton(false), "the same words as the review screen's button");
  assert.match(toSave.line, /^볶음밥 단계 확인과 평가는 마쳤어요/);
  assert.match(toSave.note ?? "", /아직 '내 요리'에 저장하지 않았어요/);
  // still checking (a saved record opened again and changed counts here too): go on checking
  for (const saved of [false, true]) {
    const going = homeDraftCard({ dish: "", confirmed: false, saved, alreadySavedCopy: false });
    assert.ok(going);
    assert.equal(going.button, "단계 확인 이어서 하기");
    assert.match(going.line, /^오늘의 요리 단계를 확인하던 중이에요/);
  }
  // the old button name that did not say what it does is gone from home and from the leave question
  assert.ok(!src("app", "(tabs)", "index.tsx").includes('"단계 이어서 확인하기"'));
});
