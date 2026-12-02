// S15P31E109-910, 따라 찍기·단계별 보기 auto-advance (team QA 11/17: with the phone standing on the counter and the hands busy, pressing a button for every
// step is not workable). The rules are in lib/cookflow.ts and tests/cookflow.test.ts; the screens need a device, so the wiring is read from the source text,
// the way tests/soundpref.test.ts does.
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

test("cook: whether it runs comes from the rules, not from a button's state; the timer still decides whether the video plays (-884)", () => {
  const cook = src("app", "cook", "[key].tsx");
  assert.doesNotMatch(cook, /setRunning|useState\(false\);\s*\n\s*\/\/ S15P31E109-910: the person's own say/, "no `running` state of its own");
  assert.match(cook, /const \[wish, setWish\] = useState<Wish>\(null\);/);
  assert.match(cook, /const flow = \{ settled, following, recording, cameraDenied: following && camPerm\?\.status === "denied", wish \};/);
  assert.match(cook, /const running = shouldRun\(flow\);/);
  assert.match(cook, /const run = runState\(flow\);/);
  assert.match(cook, /const toggle = \(\) => setWish\(tapped\(running\)\);/);
  const player = line(cook, "<Player ");
  assert.match(player, /playing=\{running\}/, "the video plays exactly while the timer runs");
  assert.match(player, /soundContext="cook" onSoundChange=\{setSound\}/, "-897: the sound is as it was");
  assert.match(cook, /useState\(soundDefault\("cook"\)\)/, "-897: 단계별 보기 still starts without sound");
});

test("cook: a step's time running out moves on to the next step and the run goes on; the last step stops; a step change by the buttons does not stop it", () => {
  const cook = src("app", "cook", "[key].tsx");
  const ended = cook.slice(cook.indexOf("const stepEnded = useCallback("), cook.indexOf("if (!c || !step)"));
  assert.doesNotMatch(ended, /Haptics/, "S15P31E109-938 (QA 4회차 w7): no buzz when a step ends");
  assert.match(ended, /const next = afterStepEnds\(i, count\);/);
  assert.match(ended, /setI\(next\.step\);/);
  assert.match(ended, /if \(next\.stop\) setWish\("stop"\);/);
  assert.match(ended, /\}, \[i, count\]\);/);
  assert.doesNotMatch(cook, /useEffect\(\(\) => \{ set(Running|Wish)\(/, "a new step no longer resets the run");
  // 이전 / 다음 단계 / 완성 are as they were
  assert.match(cook, /<Button title="이전" kind="dark" icon="chevron-back" disabled=\{i === 0\} onPress=\{\(\) => setI\(i - 1\)\}/);
  assert.ok(cook.includes('onPress={() => (last ? (following ? done() : goBack(router, "/explore")) : setI(i + 1))}'), "다음 단계 / 완성");
  assert.match(cook, /title=\{last \? \(following \? "완성 · 내 영상 정리" : "완성"\) : "다음 단계"\}/);
  assert.match(cook, /onPress=\{exit\} style=\{\(\{ pressed \}\) => \[st\.round/, "the close button");
});

test("cook: a tap anywhere on the video or the step text stops and goes on; the buttons keep their own presses and stay outside it", () => {
  const cook = src("app", "cook", "[key].tsx");
  const open = cook.indexOf("<Pressable style={st.tap} onPress={toggle} accessible={false}>");
  assert.ok(open > 0, "the tap zone");
  const close = cook.indexOf("</Pressable>\n      <View style={st.nav}>", open);
  assert.ok(close > open, "it ends right before the 이전/다음 단계 row");
  const zone = cook.slice(open, close);
  for (const inside of ["<Player ", "style={st.media}", "style={st.stepNo}", "style={st.step}", "<StepTimer key={i}"]) assert.ok(zone.includes(inside), `inside the zone: ${inside}`);
  assert.ok(!zone.includes("<Button "), "the nav buttons are not inside it");
  assert.ok(!cook.slice(0, open).includes("<Player "), "nor is the close button row before it (it has no Player)");
  assert.match(zone, /<StepTimer key=\{i\} total=\{total\} running=\{running\} onToggle=\{toggle\} onEnd=\{stepEnded\} \/>/, "the timer button does the same as a tap");
  // the zone is no accessibility group: the sound button on the video and the timer button stay reachable for a screen reader
  assert.match(cook, /<Pressable style=\{st\.tap\} onPress=\{toggle\} accessible=\{false\}>/);
  assert.match(line(cook, "  tap: {"), /flex: 1, gap: 14/, "it takes the room between the dots and the buttons, with the gap the screen had");
});

test("cook: the pill tells what the run is doing, a stopped video shows a play mark in its middle, and the wording replaced the old timer line", () => {
  const cook = src("app", "cook", "[key].tsx");
  assert.match(cook, /\{cookLoopNote\(run, sound\)\}/);
  assert.match(cook, /\{source && run === "stopped" \? <View pointerEvents="none" style=\{st\.pauseMark\}><View style=\{st\.pauseDot\}><Icon name="play" size=\{34\} color="#fff" \/><\/View><\/View> : null\}/);
  assert.ok(!cook.includes("타이머를 누르면 영상도 움직여요") && !cook.includes("이 단계만 반복"), "the old words are gone from the screen");
  // both overlays let touches through: the pause mark covers the whole video, and the sound button in its corner must still be pressable while it is stopped
  assert.match(cook, /<View pointerEvents="none" style=\{st\.loopRow\}>/);
  assert.match(cook, /<View pointerEvents="none" style=\{st\.pauseMark\}>/);
  // the pill's row stops short of the sound button in the corner (8 + 44 + 10) and wraps to a second line instead of running under it
  assert.match(line(cook, "  loopRow: {"), /position: "absolute", left: 10, right: 62, top: 10/);
  assert.match(line(cook, "  loop: {"), /flexShrink: 1/);
  assert.match(line(cook, "  loopText: {"), /flexShrink: 1/);
  const player = src("components", "Player.tsx");
  const target = Number(/const SOUND_TARGET = (\d+);/.exec(player)![1]);
  assert.ok(8 + target + 10 <= 62, "right: 62 leaves room for the sound button");
});

test("cook: 따라 찍기 starts the steps with the recording; the camera that is refused or fails to start does not stop a tap from starting them", () => {
  const cook = src("app", "cook", "[key].tsx");
  // `recording` is what the camera's own ready callback set; nothing else starts the run in 따라 찍기 but a tap or a refused camera
  assert.match(cook, /onCameraReady=\{startFollow\}/);
  assert.match(cook, /setRecording\(true\);/);
  assert.match(cook, /cameraDenied: following && camPerm\?\.status === "denied"/);
  assert.match(cook, /following && camPerm\?\.granted && settled \?/);
  // leaving, saving and discarding are untouched by this
  assert.match(cook, /choose\(FOLLOW_EXIT_ASK\)/);
  assert.match(cook, /if \(pick === "save"\) return done\(\);/);
});

test("the stopped timer button says 이어서 and keeps its names for a screen reader", () => {
  const timer = src("components", "StepTimer.tsx");
  assert.match(timer, /\{running \? "멈춤" : "이어서"\}/);
  assert.match(timer, /accessibilityLabel=\{running \? "타이머 멈춤" : "타이머 시작"\}/);
  assert.match(timer, /accessibilityRole="button"/);
});
