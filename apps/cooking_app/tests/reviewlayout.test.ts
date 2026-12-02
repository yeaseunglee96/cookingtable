// S15P31E109-780 (제품 책임자 11-13): (1) the 구간·라벨링 품질 평가 sheet ("AI 결과는 어떠셨나요?") is not asked the moment the AI split comes back,
// before a single step was seen: it is asked when the person moves on to the recipe card after looking at the steps, or from its
// button, and it can always be skipped (S15P31E109-760 did this; the test keeps it so); (2) the fix view of a step ("N단계 고치기") has
// the timeline first, the start and end buttons (−1 / −0.5 / +0.5 / +1 s) right under it, then the name, then split / join / move /
// delete, with 완료 pinned. These look at the source text, the way tests/loginroute.test.ts does, because the screens need a device.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { ratingDue } from "../src/lib/ratingcore";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8");
const at = (text: string, needle: string) => {
  const i = text.indexOf(needle);
  assert.ok(i >= 0, `not found: ${needle}`);
  return i;
};

test("818 quality is requested by an explicit action, never on arrival", () => {
  const result = src("app", "result.tsx");
  assert.match(result, /needsQuality\(draft\).*completeQuality/s);
  assert.match(result, /afterRating.current = go; setRatingOpen\(true\)/);
  for (const effect of result.matchAll(/useEffect\(\(\) => \{[\s\S]*?\n  \}, \[[^\]]*\]\);/g)) assert.ok(!/setRatingOpen\(true\)/.test(effect[0]));
  assert.ok(!src("components", "RateSheet.tsx").includes("평가하지 않고 계속하기"));
  assert.match(result, /onCancel=\{\(\) => \{ afterRating.current = null; setRatingOpen\(false\); \}\}/);
});

test("780 the fix view: timeline, then the start and end buttons right under it, then the name, then the rare ones", () => {
  const editor = src("components", "StepEditor.tsx");
  const header = at(editor, "{i + 1}단계 고치기 ·");
  const timeline = at(editor, "{p.timeline}");
  const start = at(editor, 'edge="start"');
  const end = at(editor, 'edge="end"');
  const name = at(editor, "<TextInput");
  const more = at(editor, "<Text style={st.endHead}>더 보기</Text>");
  assert.ok(header < timeline, "the short step card comes first");
  assert.ok(timeline < start && start < end, "the timeline, then the start, then the end");
  assert.ok(end < name, "the name field comes after the start and end buttons");
  assert.ok(name < more, "split / join / move / delete are folded at the end");
  // nothing but the start and end block sits between the timeline and the name: the buttons are directly under the timeline
  const between = editor.slice(timeline, name);
  assert.ok(!/<TextInput|더 보기|onSplit|onMerge|onDelete|onShift/.test(between), "no name field or rare action between the timeline and the ends");
  // all six nudge steps are offered for each end (S15P31E109-799 added −5 and +5 to the four of S15P31E109-760)
  assert.match(src("lib", "stepreview.ts"), /NUDGES[^\n]*\[-5, -1, -0\.5, 0\.5, 1, 5\]/);
});

test("780 the fix view keeps 완료: pinned above the scrolling part, and again at the end", () => {
  const result = src("app", "result.tsx");
  const scroll = at(result, "<ScrollView");
  const pinned = [...result.matchAll(/title="완료"/g)].map((m) => m.index!);
  assert.equal(pinned.length, 2, "two 완료 buttons: the pinned one and the big one at the end of the fix view");
  assert.ok(pinned[0] < scroll, "the first 완료 is above the ScrollView, so it does not scroll away");
  assert.ok(pinned[1] > scroll, "the second one closes the fix view");
  assert.match(result.slice(at(result, "<View pointerEvents={busy ? \"none\" : \"auto\"} style={[s.page, { paddingTop: 12"), scroll), /목록으로/, "목록으로 is pinned with it");
  // while an edit is being saved the pinned bar waits, like the scrolling part (it used to be inside it)
  assert.match(result, /<View pointerEvents=\{busy \? "none" : "auto"\} style=\{\[s\.page, \{ paddingTop: 12/);
});

// ---- S15P31E109-799: the scene on screen (여기서 시작 · 여기서 나누기 · 여기서 끝), six buttons per end, names to tap ----
test("799 the scene strip sits right under the timeline, before the start and end rows, and has the three buttons in the order of the video's time", () => {
  const editor = src("components", "StepEditor.tsx");
  const timeline = at(editor, "{p.timeline}");
  const strip = at(editor, "<SceneBar steps={steps}");
  const start = at(editor, 'edge="start"');
  assert.ok(timeline < strip && strip < start, "timeline, then the scene strip, then the start and end rows");
  // inside the strip: start (left), cut (middle), end (right), each its own words and its own callback
  const bar = editor.slice(at(editor, "function SceneBar"), at(editor, "function NameChip"));
  const a = at(bar, 'title="여기서 시작"'), b = at(bar, 'title="여기서 나누기"'), c = at(bar, 'title="여기서 끝"');
  assert.ok(a < b && b < c, "여기서 시작, 여기서 나누기, 여기서 끝");
  assert.match(bar, /title="여기서 시작"[^\n]*canSetEdgeAt\(steps, i, "start", t, duration\)[^\n]*onHere\("start"\)/);
  assert.match(bar, /title="여기서 끝"[^\n]*canSetEdgeAt\(steps, i, "end", t, duration\)[^\n]*onHere\("end"\)/);
  assert.match(bar, /title="여기서 나누기"[^\n]*canSplitAt\(steps, i, t\)[^\n]*onCutHere/);
  // the video's time is shown next to them, to a tenth of a second
  assert.match(bar, /지금 장면/);
  assert.match(bar, /const at = clock\(t\);/);
  // all three wait while an edit is being saved
  assert.equal([...bar.matchAll(/disabled=\{busy \|\|/g)].length, 3);
  // no video, no scene: the strip is only drawn when the screen says where the video is
  assert.match(editor, /p\.playhead !== undefined \? <SceneBar/);
  assert.match(src("app", "result.tsx"), /playhead=\{draftUri \? now : undefined\}/);
  // the cut in the middle stays where it was, folded under 더 보기, as the way when the scene cannot be used
  assert.ok(at(editor, 'title="가운데서 나누기"') > at(editor, "<Text style={st.endHead}>더 보기</Text>"));
});

test("799 six nudge buttons per end fit one line at 360 px: the face has no unit, the name says it, the unit is written once, minus and plus are apart", () => {
  const editor = src("components", "StepEditor.tsx");
  const row = editor.slice(at(editor, "function EndRow"), at(editor, "function SceneBar"));
  assert.match(row, /NUDGES\.map\(\(d\) => \(/, "one button for every step in NUDGES");
  assert.match(row, /title=\{nudgeShort\(d\)\} label=\{nudgeText\(d\)\}/, "drawn as −0.5, heard as −0.5초");
  assert.match(row, /단위: 초/, "the unit is beside the time");
  assert.match(row, /paddingHorizontal: 2/, "a button of 44 px has no room for the usual 10 px padding");
  assert.match(row, /d === FIRST_PLUS && \{ marginLeft: 6 \}/, "a wider gap between −0.5 and +0.5");
  assert.match(row, /s\.row, \{ gap: 4 \}/, "the gap between buttons is small");
  // the button has no hidden wrapping: one line that shrinks (ui.tsx), and six of them at 360 px: (360 − 2×20 − 2×14 − 2 − 5×4 − 6) / 6 = 44 px each
  const ui = src("components", "ui.tsx");
  assert.match(ui, /numberOfLines=\{1\} adjustsFontSizeToFit minimumFontScale=\{0\.85\}/);
  assert.match(ui, /accessibilityLabel=\{iconOnly \? icon : label \?\? title\}/, "a screen reader hears the label, not the drawn face");
  assert.equal(Math.floor((360 - 2 * 20 - 2 * 14 - 2 - 5 * 4 - 6) / 6), 44);
});

test("799 the screen asks the player for the time and goes through commit() like every other edit; the video follows the edited time", () => {
  const result = src("app", "result.tsx");
  // the time: the player's own clock at the press, the last reported time only as a stand-in
  assert.match(result, /const sceneTime = \(\) => \{ const t = clockRef\.current\?\.\(\); return typeof t === "number" && Number\.isFinite\(t\) \? t : now; \};/);
  assert.match(result, /<Player [^\n]*timeRef=\{clockRef\}/);
  const player = src("components", "Player.tsx");
  assert.match(player, /timeRef\.current = \(\) => \{ try \{ return player\.currentTime; \} catch \{ return Number\.NaN; \} \};/);
  assert.match(player, /return \(\) => \{ timeRef\.current = null; \};/, "emptied when the player goes");
  // the three edits
  const here = result.slice(at(result, "const here = (i: number, edge: Edge)"), at(result, "const join = (i: number)"));
  assert.match(here, /setEdgeAt\(steps, i, edge, sceneTime\(\), draft\.duration\)/);
  assert.match(here, /commit\(next, "boundary_move", edge === "start" \? WHAT\.start : WHAT\.end, \{ key: `nudge:\$\{i\}:\$\{edge\}` \}\)/, "same journal kind, same words, joins the undo of the ± buttons");
  assert.match(here, /goTo\(edgeTime\(next, i, edge\), false\)/, "the video goes to the new edge and stays on that frame");
  assert.match(here, /splitAt\(steps, i, sceneTime\(\)\)/);
  assert.match(here, /commit\(next, "split", WHAT\.split\)/);
  assert.match(here, /goTo\(next\[i\]\.end, false\)/, "the video shows the frame where it was cut");
  assert.equal([...here.matchAll(/setPreviewing\(false\)/g)].length, 2, "the loop of the step stops at the first change, as with the buttons");
  assert.equal([...here.matchAll(/if \(savingRef\.current \|\| journalConflict \|\| !draftUri\) return;/g)].length, 2, "nothing while an edit is being saved, or without a video");
  // the strip is wired to them for the step whose view is open
  assert.match(result, /onHere=\{\(edge\) => here\(open, edge\)\} onCutHere=\{\(\) => cutHere\(open\)\}/);
  // the Android back key and 완료 are as before
  assert.match(result, /useBackHandler\(\(\) => \{/);
});

test("799 the names to tap are under the name box, from lib/labelsuggest, and a tap fills the box and keeps the name like a typed one", () => {
  const editor = src("components", "StepEditor.tsx");
  const input = at(editor, "<TextInput");
  const original = at(editor, "AI가 처음 붙인 이름");
  const names = at(editor, "이런 이름은 어때요?");
  const folded = at(editor, "<Text style={st.endHead}>더 보기</Text>");
  assert.ok(input < original && original < names && names < folded, "name box, the AI's name, the other names, then the folded ones");
  assert.match(editor, /suggestNames\(\{ label: x\.label, step: \{ start: x\.start, end: x\.end \}, first: p\.firstSteps \}\)/, "built from the saved name, not the letters being typed");
  assert.match(editor, /onPress=\{\(\) => p\.onPickName\(name\)\}/);
  assert.match(editor, /accessibilityRole="button" accessibilityLabel=\{name\}/, "a name to tap is a button, not a tab");
  const result = src("app", "result.tsx");
  const pick = result.slice(at(result, "const pickName = (i: number, name: string)"), at(result, "// −5 … +5 s on a step edge"));
  assert.match(pick, /setNameValue\(name\)/);
  assert.match(pick, /patch\(i, \{ label: name, edited: true, confirmed: false \}, WHAT\.rename\)/, "kept the way blurName keeps a typed name");
  assert.match(result, /firstSteps=\{draft\.firstSteps\} onPickName=\{\(name\) => pickName\(open, name\)\}/);
  // nothing in the module that suggests names can call out
  const code = src("lib", "labelsuggest.ts").replace(/\/\/.*$/gm, "");
  assert.ok(!/^\s*import\b/m.test(code), "no import at all");
  assert.ok(!/\bfetch\b|XMLHttpRequest|\bcall\(|appsvc|Gemini|OpenAI|Anthropic/i.test(code));
});

// ---- S15P31E109-886: a rated result says 평가 완료 ★ · 다시 평가하기 instead of asking again ----
test("886 the result screen reads the latest saved rating, drops the prompt the moment a rating is saved, and ends with 마치기 once rated", () => {
  const result = src("app", "result.tsx");
  // the latest saved rating: read when the result opens, set when a rating is saved
  assert.match(result, /const \[savedRating, setSavedRating\] = useState<RatingInput \| null \| undefined>\(undefined\);/);
  assert.match(result, /savedQuality\(draft\)\.then\(input => \{ if \(active\) setSavedRating\(completeQuality\(input\) \? input : null\); \}\)/);
  assert.match(result, /await answer\(draft\.id, input, draft\);\n\s*setRatingOpen\(false\);\n\s*setAskedKeys\([^\n]*\n\s*setSavedRating\(input \?\? null\);/);
  assert.ok(result.indexOf("setSavedRating(input ?? null)") < result.indexOf("await flushRatings"), "the prompt goes before the rating is sent");
  // rated = done: 확인을 마치고 평가하기 (it opened the sheet again) gives way to 마치기, which goes through withQuality like before
  assert.match(result, /const feedbackDone = completeQuality\(savedRating \?\? undefined\);/);
  assert.match(result, /\{!accepted && !feedbackDone \? <Button kind="ghost" title="확인을 마치고 평가하기"/);
  // S15P31E109-938: 마치기 saves the result to 내 요리 without asking (finishAndSave; tests/reviewsave.test.ts, tests/savedraft.test.ts)
  assert.match(result, /\{accepted \|\| feedbackDone \? <Button title="마치기" kind="ghost" onPress=\{\(\) => \{ void withQuality\(\(\) => \{ void finishAndSave\(\); \}\); \}\} \/> : null\}/);
  // the row under the steps is the component; the sheet opens from it by a press, never by an effect (818)
  assert.match(result, /<RatingRow saved=\{savedRating\} onOpen=\{\(\) => setRatingOpen\(true\)\} \/>/);
  assert.ok(!result.includes("구간·라벨링 품질 평가"), "its words live in lib/qualityRequired.ts now");
  // nothing of the old note is left: the scores come from the saved rating
  assert.ok(!/ratingNote|setRatingNote/.test(result));
});

test("886 the rating row draws nothing while the saved rating is read, the prompt when there is none, and 평가 완료 · 다시 평가하기 once rated", () => {
  const row = src("components", "RatingRow.tsx");
  assert.match(row, /const v = ratingRowView\(saved\);/);
  assert.match(row, /if \(v\.kind === "wait"\) return null;/);
  assert.match(row, /if \(v\.kind === "ask"\) return <View style=\{st\.box\}><Button title=\{v\.button\} kind="soft" onPress=\{onOpen\} \/><\/View>;/);
  // the rated line is spoken as a whole, and 다시 평가하기 is a button that opens the sheet again
  assert.match(row, /accessible accessibilityLabel=\{v\.line\.spoken\}/);
  assert.match(row, /<Pressable onPress=\{onOpen\} accessibilityRole="button" accessibilityLabel=\{v\.line\.again\}/);
  // no touch of its own is held back by a save in flight (the 883 rule: buttons follow `locked`, never `busy`)
  assert.ok(!/disabled=/.test(row));
});
