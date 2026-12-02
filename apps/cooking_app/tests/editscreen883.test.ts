// S15P31E109-883 (QA 11/16, 구간 수정·편집 화면): the pieces of the fix that are drawn rather than computed. They look at the source text, the way
// tests/reviewlayout.test.ts does, because the screens need a device to render. The step logic (no gaps) is in tests/stepgap.test.ts and the draft
// question in tests/draftkeep.test.ts; the boxes' limits are in tests/inputlimits.test.ts.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
const line = (text: string, needle: string) => {
  const hit = text.split("\n").find((l) => l.includes(needle));
  assert.ok(hit, `not found: ${needle}`);
  return hit;
};

// ---- the blink on every press ----
test("a save in flight holds the touches but does not grey out the buttons: only the journal being recovered or in conflict does", () => {
  const result = src("app", "result.tsx");
  assert.match(result, /const busy = savingEdit \|\| recovering \|\| journalConflict;\n\s*const locked = recovering \|\| journalConflict;/);
  // what the buttons look like follows `locked`, what the touches do follows `busy` (pointerEvents and the handlers' own guards)
  assert.equal([...result.matchAll(/disabled=\{busy\b/g)].length, 0, "no button is greyed out by a save in flight");
  assert.ok([...result.matchAll(/disabled=\{locked\b/g)].length >= 10, "the buttons follow `locked`");
  assert.match(result, /<StepEditor [^\n]*busy=\{locked\}/);
  assert.equal([...result.matchAll(/pointerEvents=\{(busy|frozen) \? "none" : "auto"\}/g)].length, 2, "the pinned bar and the scrolling part still wait for the save (-882: the scroll part follows frozen)");
  assert.match(result, /if \(from === null \|\| busy \|\| bulk \|\| savingRef\.current/, "moving to another step still waits for it");
  assert.match(result, /if \(next === from \|\| savingRef\.current \|\| journalConflict\) return Promise\.resolve\(false\);/, "and so does every commit: a press during a save is dropped");
});

test("opening or closing the fix view does not draw the timeline at width 0 for a frame: the new one starts from the width of the last", () => {
  const timeline = src("components", "Timeline.tsx");
  assert.match(timeline, /let lastTrackWidth = 0;/);
  assert.match(timeline, /const \[w, setW\] = useState\(lastTrackWidth\);/);
  assert.match(timeline, /onLayout=\{\(e\) => \{ lastTrackWidth = e\.nativeEvent\.layout\.width; setW\(lastTrackWidth\); \}\}/, "and the layout still says the real width");
});

// ---- the video's box ----
test("the video's band is a box of one fixed size with a black ground, and the player fills it", () => {
  const result = src("app", "result.tsx");
  assert.match(result, /const bandHeight = Math\.min\(Math\.round\(width \* 9 \/ 16\), Math\.round\(height \* 0\.4\)\);/, "16:9, at most 40 % of the window");
  assert.match(result, /<View style=\{\[st\.band, \{ height: bandHeight \}\]\}>\{video\(\{ width: "100%", height: "100%", aspectRatio: undefined \}\)\}<\/View>/);
  assert.match(line(result, "  band: {"), /width: "100%", backgroundColor: "#000", alignItems: "center", justifyContent: "center", overflow: "hidden"/);
  assert.ok(!/video\(\{ width: "100%", aspectRatio: undefined, height: Math\.min/.test(result), "the player is no longer sized on its own");
  // the wide layout (a window of 900 or more) keeps its own fixed box
  assert.match(result, /video\(\{ maxHeight: height - 48, aspectRatio: undefined, height: height - 48 \}\)/);
  // the player and its time reporting are as they were
  assert.match(result, /const video = \(style: ViewStyle\) => draftUri \? <Player [^\n]*timeRef=\{clockRef\}/);
});

// ---- the back button ----
test("the back button is at least 44 × 44 and the arrow is 24 px", () => {
  const ui = src("components", "ui.tsx");
  const target = Number(/export const BACK_TARGET = (\d+);/.exec(ui)![1]);
  assert.ok(target >= 44, `${target}`);
  const bar = ui.slice(ui.indexOf("export function BackBar"), ui.indexOf("export function Chip"));
  assert.match(bar, /minWidth: BACK_TARGET, minHeight: BACK_TARGET/);
  assert.match(bar, /<Icon name="arrow-back" size=\{24\}/);
  assert.match(bar, /hitSlop=\{8\}/, "the extra reach on the phone stays");
  assert.match(bar, /minHeight: 48/, "the bar itself is a little taller than the button");
});

test("the bar of 영상 분석 상태 and 내 목소리 sits in the same 20 px page as the rest of the screen, not against the edge of the phone", () => {
  const status = src("app", "analysis-status.tsx");
  assert.match(status, /<View style=\{\[s\.page,\{paddingBottom:0,gap:0\}\]\}><BackBar title="영상 분석 상태" onBack=\{toHome\} \/><\/View><ScrollView/);
  const voice = src("app", "myvoice.tsx");
  assert.match(voice, /<View style=\{\[s\.page, \{ paddingBottom: 0, gap: 0 \}\]\}><BackBar title="내 목소리"/);
  // the page style the bar is put in has the 20 px sides (theme.ts)
  assert.match(line(src("lib", "theme.ts"), "  page: {"), /paddingHorizontal: 20/);
  // every other screen puts its bar inside s.page already (the analysis screen included), so it has the margin
  const analyze = src("app", "analyze.tsx");
  assert.match(analyze, /<ScrollView contentContainerStyle=\{\[s\.page, \{ paddingTop: 12, flexGrow: 1 \}\]\}>[\s\S]*<BackBar title=/);
});

// ---- the recording's close button ----
test("while recording, 닫기 asks 촬영을 끝낼까요? like the back key, instead of ending the recording and opening 단계 나누기", () => {
  const capture = src("app", "capture.tsx");
  assert.match(capture, /const confirmEnd = \(\) => void askEnd\(\{ title: "촬영을 끝낼까요\?"/);
  assert.match(capture, /useBackHandler\(\(\) => \{\n\s*if \(backOnCapture\(\{ recording: rec \}\) === "leave"\) return false;\n\s*confirmEnd\(\);/, "the back key asks the same question");
  assert.match(line(capture, 'accessibilityLabel="닫기"'), /onPress=\{\(\) => \(rec \? confirmEnd\(\) : goBack\(router\)\)\}/);
  assert.ok(!/rec \? stop\(\) : goBack/.test(capture), "the close button no longer stops the recording by itself");
  // the shutter still stops it at once: that is the person ending the shot on purpose
  assert.match(capture, /<Pressable onPress=\{rec \? stop : start\}/);
});

// ---- the first and last steps are not offered as movable ----
test("the fix view says why the video's own start and end have buttons that do nothing", () => {
  const editor = src("components", "StepEditor.tsx");
  const row = editor.slice(editor.indexOf("function EndRow"), editor.indexOf("function SceneBar"));
  assert.match(row, /const pinned = pinnedEdge\(steps, i, edge, duration\);/);
  assert.match(row, /pinned \? \(start \? "영상의 처음이라 고정이에요" : "영상의 끝이라 고정이에요"\) : "단위: 초"/);
  const timeline = src("components", "Timeline.tsx");
  assert.match(timeline, /function wholeHint\(steps: Step\[\], i: number, duration: number\): string/);
  assert.match(timeline, /typeof focus === "number" \? wholeHint\(steps, focus, duration\)/);
});
