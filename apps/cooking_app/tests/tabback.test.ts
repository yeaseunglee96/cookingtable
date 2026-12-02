// What the back key does on the tabs, and that the app no longer opens 결과 확인 by itself at start (S15P31E109-891).
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { tabBack } from "../src/lib/tabback";

const read = (p: string) => fs.readFileSync(path.resolve(p), "utf8");

test("the back key on 홈 leaves the app; on 기록장 and 둘러보기 it goes to 홈", () => {
  assert.equal(tabBack("home"), "exit-app");
  assert.equal(tabBack("records"), "go-home");
  assert.equal(tabBack("explore"), "go-home");
});

test("each of the three tab screens asks for its own back; 설정 is not one of them, it keeps the tab history so its back is still 기록장", () => {
  assert.match(read("src/app/(tabs)/index.tsx"), /useTabBack\("home"\)/);
  assert.match(read("src/app/(tabs)/me.tsx"), /useTabBack\("records"\)/);
  assert.match(read("src/app/(tabs)/explore.tsx"), /useTabBack\("explore"\)/);
  assert.doesNotMatch(read("src/app/(tabs)/settings.tsx"), /useTabBack/);
  assert.match(read("src/app/(tabs)/_layout.tsx"), /backBehavior="history"/, "-760: 기록장 → 설정 → back = 기록장");
});

test("the hook handles the key itself: 홈 exits, and no tab lets it through to the tab history", () => {
  const hook = read("src/lib/useTabBack.ts");
  assert.match(hook, /tabBack\(tab\) === "exit-app"/);
  assert.match(hook, /BackHandler\.exitApp\(\)/);
  assert.match(hook, /router\.navigate\("\/"\)/);
  assert.match(hook, /return true;/, "answering true means the history is not walked");
  assert.doesNotMatch(hook, /return false/);
});

test("start: the app does not push 결과 확인 by itself any more; home's 단계 이어서 확인하기 card is the way back to the steps", () => {
  const layout = read("src/app/_layout.tsx");
  assert.doesNotMatch(layout, /ReopenDraft/);
  assert.doesNotMatch(layout, /["']\/result["']/, "nothing in the root layout opens the result screen");
  assert.doesNotMatch(layout, /고치던 단계를 이어서 열었어요/);
  const state = read("src/lib/state.tsx");
  assert.doesNotMatch(state, /clearReopened|setReopened|reopened: boolean/, "the flag that triggered it is gone");
  // the kept draft itself still comes back at start, and the card opens it only when it is pressed
  assert.match(state, /setDraftState\(\{ \.\.\.k\.rec/);
  const home = read("src/app/(tabs)/index.tsx");
  // S15P31E109-938: the card's words come from reviewsave.homeDraftCard ("단계 확인 이어서 하기", or the save when the review is done)
  assert.match(home, /homeDraftCard\(/);
  assert.match(home, /if \(await resumeDraft\(\)\) router\.push\("\/result"\)/);
});
