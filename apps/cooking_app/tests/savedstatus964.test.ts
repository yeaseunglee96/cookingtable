// S15P31E109-964 (Galaxy S22, 0.4.11): 단계 확인을 마치고 '내 요리'에 저장한 분석을 "영상 분석 상태" 화면에서 다시 열면 "0/6 확인"으로 보였다.
// 재현 순서: 갤러리 영상 → 단계 나누기 → 모두 맞아요 → 별점 → 레시피 카드 만들고 저장하기 → 내 요리에 저장하기 → 뒤로 가기 키 → 영상 분석 상태 →
// 요리 단계 결과 확인 → 서버가 처음 나눈 단계로 새 초안이 만들어져 "0/6 확인" · "한 단계씩 확인하기". 그 상태로 또 저장하면 확인해 둔 단계를 덮어쓴다.
// 원인 둘: (1) 안드로이드 뒤로 키가 레시피 카드에 연결돼 있지 않아 카드→(비워진 결과 화면)→분석 상태로 한 화면씩 돌아갔고, (2) 분석 상태 화면은 저장 여부를 모르고
// 늘 "요리 단계 결과 확인"을 내밀었다. 휴대폰 없이, 결정 함수와 화면 연결(소스)로 확인한다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { shouldAutoOpenSteps } from "../src/lib/analysisNotificationRoute";
import { cardBack } from "../src/lib/backplan";
import { afterAcceptButton, savedToMine, statusReady } from "../src/lib/reviewsave";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
const noComments = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");

test("끝난 분석의 큰 버튼: 이미 저장한 기록이면 저장된 레시피 카드를 열고, 아니면 전처럼 단계 확인으로 간다", () => {
  assert.deepEqual(statusReady(false), { title: "단계 나누기가 끝났어요", button: "요리 단계 결과 확인", opens: "steps" });
  const saved = statusReady(true);
  assert.equal(saved.opens, "card");
  assert.equal(saved.title, "내 요리에 저장했어요");
  assert.equal(saved.button, afterAcceptButton(true), "검수 직후 화면의 '레시피 카드 보기'와 같은 말");
  assert.doesNotMatch(saved.button, /단계 결과 확인/, "저장한 뒤에는 단계 확인을 다시 내밀지 않는다");
});

test("저장 여부는 기록장에서 읽는다: 저장하기 전에는 단계 확인, 저장한 뒤 같은 분석 상태 화면은 카드, 다른 영상의 분석은 그대로", () => {
  const records: { id: string }[] = [{ id: "older" }];
  assert.equal(statusReady(savedToMine(records, "r1")).opens, "steps");
  records.push({ id: "r1" });   // 내 요리에 저장하기
  assert.equal(statusReady(savedToMine(records, "r1")).opens, "card");
  assert.equal(statusReady(savedToMine(records, "r2")).opens, "steps");
});

// 알림(open=steps)으로 열린 상태 화면이 저절로 여는 단계 확인
const ready = { open: "steps", phase: "ready", hasVideo: true, busy: false, already: false, saved: false };
test("알림으로 열어도 저장한 기록의 단계 확인을 새로 만들지 않고, 기록을 읽는 중이면 기다린다", () => {
  assert.equal(shouldAutoOpenSteps(ready), true, "저장 전: 전처럼 단계 확인으로");
  assert.equal(shouldAutoOpenSteps({ ...ready, saved: true }), false, "이미 저장했다");
  assert.equal(shouldAutoOpenSteps({ ...ready, saved: null }), false, "기록장을 아직 읽는 중이라 저장 여부를 모른다");
});

test("분석 상태 화면: 저장 여부를 기록장에서 읽고, 저장된 기록은 초안을 만들기 전에 카드로 보낸다", () => {
  const s = src("app", "analysis-status.tsx");
  assert.match(s, /const \{ setDraft, data, ready: recordsLoaded \}=useApp\(\);/);
  assert.match(s, /const saved:boolean\|null=recordsLoaded&&pointer\?savedToMine\(data\.records,pointer\.recordId\):null;/);
  assert.match(s, /const readyView=statusReady\(saved===true\);/);
  const open = s.slice(s.indexOf("async function openResult()"), s.indexOf("// S15P31E109-954: from a"));
  assert.ok(open.length > 200, "openResult is found");
  assert.match(open, /\|\|saved===null\)return;/, "not while the records are still being read");
  const toCard = open.indexOf('router.push({pathname:"/card",params:{id:pointer.recordId}});');
  assert.ok(toCard > 0, "a saved record opens its card");
  assert.ok(toCard < open.indexOf("stepDraft("), "the card branch comes before the AI's steps are even read");
  assert.ok(toCard < open.indexOf("setDraft("), "…and before any draft is made");
  assert.match(open, /if\(saved\)\{[\s\S]*?closeCard\(AsyncStorage,pointer\.owner,pointer\.recordId\)[\s\S]*?return;\s*\}/, "its card on home goes away like it does for the steps, and it stops there");
  assert.match(s, /shouldAutoOpenSteps\(\{open,phase:view\.phase,hasVideo,busy,already:autoOpened\.current,saved\}\)/);
  assert.match(s, /title=\{readyView\.button\}/);
  assert.match(s, /readyView\.opens==="steps"&&hasVideo===false/, "the 'video is not on this phone' note and its lock are for the step check only");
  assert.ok(!s.includes('title="요리 단계 결과 확인"'), "the step-check wording comes from reviewsave.statusReady");
});

test("레시피 카드: 안드로이드 뒤로 키도 화살표처럼, 방금 저장한 카드는 홈으로 한 번에 간다(훅은 early return 위)", () => {
  const card = src("app", "card.tsx");
  const body = card.slice(card.indexOf("function CardBody()"));
  const hook = body.indexOf("useBackHandler(() => {");
  assert.ok(hook > 0, "the card listens to the back key");
  assert.ok(body.indexOf("if (!base) return <Away />;") > hook, "a hook under an early return closes the app when the return starts to happen (S15P31E109-958)");
  const handler = body.slice(hook, body.indexOf("\n  });", hook));
  assert.match(handler, /if \(cardBack\(\{ justSaved: savedHere\.current, canGoBack: router\.canGoBack\(\) \}\) !== "home"\) return false;/, "any other card keeps the usual back");
  assert.match(handler, /backToTab\(router, "\/"\);\n\s+return true;/, "home in one step, and the key is answered");
  assert.match(card, /import \{ useBackHandler \} from "\.\.\/lib\/useBackHandler";/);
  // the arrow in the bar uses the same rule
  assert.match(body, /const to = cardBack\(\{ justSaved: savedHere\.current, canGoBack: router\.canGoBack\(\) \}\); if \(to === "home"\) backToTab\(router, "\/"\);/);
  assert.equal(cardBack({ justSaved: true, canGoBack: true }), "home");
  assert.equal(cardBack({ justSaved: false, canGoBack: true }), "back");
});

test("저장하고 비워진 결과 화면이 다시 보이면 한 화면 뒤(영상 분석 상태)가 아니라 홈으로 나간다(iOS 밀기·브라우저 뒤로)", () => {
  const r = src("app", "result.tsx");
  const gone = noComments(r.slice(r.indexOf("function Gone()"), r.indexOf("export default function Result")));
  assert.match(gone, /useFocusEffect\(useCallback\(\(\) => \{ backToTab\(router, "\/"\); \}, \[router\]\)\);/);
  assert.doesNotMatch(gone, /router\.back\(\)/, "one back lands on the status screen under the result");
  // the early return of the screen is still the one -958 pinned, and the screen has no new hook below it (tests/resulthooks.test.ts)
  assert.match(r, /if \(!draft\) return finished\.current \? null : <Gone \/>;/);
});
