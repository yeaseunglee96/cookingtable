// S15P31E109-938 (QA 11/17): 영상이 없는 내 기록에 "다른 휴대폰에서 가져온 기록이에요. 영상은 찍은 휴대폰에 있어요."가 떴다. 그런데 이 휴대폰에서 찍은 기록도
// 로그아웃(S15P31E109-936 wipeForLogout)으로 영상이 지워진 뒤 서버에서 되살리면 똑같이 restored가 된다. 앱은 둘을 구별할 수 없으므로 이유를 말하지 않고
// "이 휴대폰에는 영상이 없어요"라는 사실만 말한다. 문구는 lib/novideo.ts 한 곳에 두고, 화면들은 소스 글을 읽어 그 상수를 쓰는지 본다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { deliverBlock } from "../src/lib/delivery";
import { NO_VIDEO_NOTE, NO_VIDEO_TITLE, NO_VIDEO_WHY } from "../src/lib/novideo";
import { phoneSaveNote } from "../src/lib/phonesave";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8");
const GUESS = /다른 휴대폰|찍은 휴대폰|가져온 기록|불러온 기록/;

test("문구는 사실만 말한다: 영상이 이 휴대폰에 없다는 것과, 단계·레시피는 남아 있다는 것", () => {
  assert.equal(NO_VIDEO_TITLE, "이 휴대폰에는 영상이 없어요");
  assert.equal(NO_VIDEO_NOTE, "이 휴대폰에는 영상이 없어요. 단계와 레시피는 그대로예요.");
  for (const t of [NO_VIDEO_TITLE, NO_VIDEO_WHY, NO_VIDEO_NOTE]) assert.doesNotMatch(t, GUESS);
});

test("레시피 카드·영상 보기·단계별 보기는 다른 휴대폰이라고 단정하지 않는다", () => {
  const card = src("app", "card.tsx"), watch = src("app", "watch", "[key].tsx"), cook = src("app", "cook", "[key].tsx");
  assert.match(card, /\{rec\.restored \? <View style=\{st\.restored\}><Text [^\n]*>\{NO_VIDEO_NOTE\}<\/Text><\/View> : null\}/);
  assert.match(watch, /<Text style=\{st\.noVideoTitle\}>\{NO_VIDEO_TITLE\}<\/Text>/);
  assert.match(watch, /<Text style=\{st\.noVideoWhy\}>\{NO_VIDEO_WHY\}<\/Text>/);
  assert.match(cook, /c\.recId \? NO_VIDEO_TITLE : "예시 카드라 영상이 없어요"/);
  // the old sentences are gone (the files still say "다른 휴대폰" elsewhere, e.g. the delete question: 같은 계정의 다른 휴대폰에서도 지워져요)
  const OLD = ["다른 휴대폰에서 가져온 기록이에요", "영상은 찍은 휴대폰에", "영상 파일을 찾지 못했어요. 지워졌을 수 있어요"];
  for (const [name, text] of [["card", card], ["watch", watch], ["cook", cook]] as const) for (const o of OLD) assert.ok(!text.includes(o), `${name}: ${o}`);
});

test("휴대폰에 저장·학습 영상 보내기 안내도 같은 사실만 말한다", () => {
  const note = phoneSaveNote({ kind: "no-video" });
  assert.equal(note.text, NO_VIDEO_TITLE);
  assert.doesNotMatch(note.sub ?? "", GUESS);
  const block = deliverBlock({ train: true, restored: true } as Parameters<typeof deliverBlock>[0], { loggedIn: true, registered: true } as Parameters<typeof deliverBlock>[1]);
  assert.equal(block, NO_VIDEO_TITLE);
});
