// S15P31E109-910 (a Galaxy S22 measured 8.9% slow frames, 99th percentile 57 ms, while opening the video screens; the other screens 1-4%). The screens
// need a device, so the wiring is read from the source text, the way tests/soundpref.test.ts and tests/largefont.test.ts do. What can be run is in
// tests/settle.test.ts and tests/cookflow.test.ts; the frame rates themselves are measured on the phone (gfxinfo), not here.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { lookAfterReport, stepAt } from "../src/lib/playjump";
import { createSoundStore, preloadSounds, soundKey, SOUND_CONTEXTS } from "../src/lib/soundpref";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
const line = (text: string, needle: string) => {
  const hit = text.split("\n").find((l) => l.includes(needle));
  assert.ok(hit, `not found: ${needle}`);
  return hit;
};

test("Player: held, only its box is drawn (the size it has with the video in it); it is memo; the player below is the one that was always here", () => {
  const player = src("components", "Player.tsx");
  assert.match(player, /export const Player = memo\(function Player\(props: Props\) \{/);
  assert.match(player, /\n  hold\?: boolean;/);
  // -938: a held box shows the poster (when given) and nothing else
  assert.match(player, /if \(props\.hold\) return <View style=\{\[st\.v, \{ maxHeight: Math\.round\(height \* 0\.45\) \}, props\.style\]\}>\{props\.poster \? <Image source=\{props\.poster\} style=\{st\.fill\} resizeMode="contain" accessibilityIgnoresInvertColors \/> : null\}<\/View>;/);
  assert.match(player, /return <PlayerBody \{\.\.\.props\} \/>;/);
  // the real player's box is written the same way, so nothing moves when the video appears
  assert.match(player, /<View style=\{\[st\.v, \{ maxHeight: Math\.round\(height \* 0\.45\) \}, style\]\}>/);
  // the other screens do not hold it: nothing but the cook and watch screens passes `hold`
  for (const f of [["app", "result.tsx"], ["app", "share", "[kind].tsx"]]) assert.doesNotMatch(src(...f), /\bhold=/, f.join("/"));
});

test("cook: the seconds are counted in StepTimer and the camera's clock in RecClock, so the screen (and its video) is not drawn again for them", () => {
  const cook = src("app", "cook", "[key].tsx");
  assert.doesNotMatch(cook, /setLeft|setSec|\[left,|\[sec,/, "no count in the screen's own state");
  assert.doesNotMatch(cook, /setInterval/, "no clock in the screen itself");
  assert.match(cook, /<StepTimer key=\{i\} total=\{total\} running=\{running\} onToggle=\{toggle\} onEnd=\{stepEnded\} \/>/);
  assert.match(cook, /<RecClock since=\{rec\.current\.started\} \/>/);
  assert.match(cook, /const total = step \? stepSeconds\(step\.start, step\.end\) : STEP_MIN_S;/);
  // S15P31E109-938: the end of a step's time no longer buzzes the phone
  const ended = cook.slice(cook.indexOf("const stepEnded = useCallback("), cook.indexOf("if (!c || !step)"));
  assert.doesNotMatch(ended, /Haptics/, "S15P31E109-938 (QA 4회차 w7): no buzz when a step ends");
  // -884: the timer still decides whether the video plays
  assert.match(line(cook, "<Player "), /playing=\{running\}/);
});

test("cook: the player and the camera wait until the screen has come in; the card is looked up and the range made once, not at every drawing", () => {
  const cook = src("app", "cook", "[key].tsx");
  assert.match(cook, /const settled = useSettled\(\);/);
  const player = line(cook, "<Player ");
  assert.match(player, /hold=\{!settled\}/);
  assert.match(player, /range=\{range\} style=\{FILL\}/);
  assert.match(cook, /const FILL = \{ aspectRatio: undefined, height: "100%" \} as const;/);
  assert.match(cook, /const range = useMemo\(\(\) => \(step \? \{ start: step\.start, end: step\.end \} : undefined\), \[step\?\.start, step\?\.end\]\);/);
  assert.match(cook, /const c = useMemo\(\(\) => cardByKey\(key\), \[cardByKey, key\]\);/);
  assert.match(cook, /following && camPerm\?\.granted && settled \?/, "the camera is made after the transition too");
  // a plain 단계별 보기 does not ask the phone about the camera at all
  assert.match(cook, /useCameraPermissions\(\{ get: following \}\)/);
  // the words for a video that is not on this phone are not drawn for a frame while the file is still being looked for
  assert.match(cook, /: videoReady \? <View style=\{st\.noclip\}>/);
});

test("StepTimer: one elapsed-time interval while visible, one end callback, paused on exit, independent of a new onEnd", () => {
  const timer = src("components", "StepTimer.tsx");
  assert.match(timer, /const t = setInterval\(\(\) => \{[\s\S]*?\}, 250\);/);
  assert.match(timer, /clearInterval\(t\); clock\.current = setStepClockRunning/);
  assert.match(timer, /if \(clock\.current\.ended && !was\.ended\) end\.current\(\);/);
  assert.match(timer, /\n  end\.current = onEnd;/);
  assert.match(timer, /\}, \[ticking, total\]\);/);
  assert.match(timer, /const ticking = running && focused && appActive;/);
  // the words and the look are the ones the cook screen had
  assert.match(timer, /accessibilityLabel=\{running \? "타이머 멈춤" : "타이머 시작"\}/);
  assert.match(timer, /\{running \? "멈춤" : "이어서"\}/, "the steps run by themselves, so a stopped timer says 이어서, not 타이머 시작");
  assert.match(timer, /원래 영상 기준/);
});

test("RecClock: the clock of the recording draws only itself, from the moment the recording began", () => {
  const clock = src("components", "RecClock.tsx");
  assert.match(clock, /setInterval\(look, 500\)/);
  assert.match(clock, /return \(\) => clearInterval\(t\);/);
  assert.match(clock, /accessibilityLabel=\{`녹화 중 \$\{mmss\(sec\)\}`\}/);
});

test("watch: the time the player reports (twice a second) is not kept; the screen is drawn again only when the step changes", () => {
  const watch = src("app", "watch", "[key].tsx");
  assert.doesNotMatch(watch, /setT\b|const \[t, /);
  assert.match(watch, /const \[at, setAt\] = useState<number \| null>\(null\);/);
  assert.match(watch, /const onTime = useCallback\(\(t: number\) => setAt\(\(prev\) => lookAfterReport\(prev, steps, t\)\), \[steps\]\);/);
  assert.match(watch, /const now = at \?\? stepAt\(c\.steps, 0\);/);
  const player = line(watch, "<Player ");
  assert.match(player, /onTime=\{onTime\} hold=\{!settled\}/);
  assert.match(player, /style=\{c\.portrait \? PORTRAIT : undefined\}/);
  assert.match(player, /soundContext="watch"/, "-897 is as it was");
  // which step is looked at is the one the time is in: the first step before anything is reported, none in a gap
  const steps = [{ start: 0, end: 12 }, { start: 12, end: 23 }, { start: 30, end: 40 }];
  assert.equal(stepAt(steps, 0), 0);
  assert.equal(stepAt(steps, 12), 1);
  assert.equal(stepAt(steps, 25), -1, "a gap between two steps highlights none");
  assert.equal(stepAt(steps, Number.NaN), -1);
});

test("lookAfterReport: a time report inside the step already looked at changes nothing, not even the first report; a report in another step (or a gap) does", () => {
  const steps = [{ start: 0, end: 12 }, { start: 12, end: 23 }, { start: 30, end: 40 }];
  // nothing reported yet (null) is the first step: a report in it leaves the state as null, so nothing is drawn
  assert.equal(lookAfterReport(null, steps, 0.5), null);
  assert.equal(lookAfterReport(null, steps, 11.9), null);
  assert.equal(lookAfterReport(null, steps, 12), 1, "the second step begins at 12");
  assert.equal(lookAfterReport(null, steps, 25), -1, "a gap: none");
  // a kept step: the same step answers the same value (React then draws nothing), another step answers the new one
  assert.equal(lookAfterReport(1, steps, 13), 1);
  assert.equal(lookAfterReport(1, steps, 22.9), 1);
  assert.equal(lookAfterReport(1, steps, 30), 2);
  assert.equal(lookAfterReport(1, steps, 3), 0, "the person moved the video back");
  assert.equal(lookAfterReport(0, steps, 5), 0);
  assert.equal(lookAfterReport(-1, steps, 26), -1, "still in the gap");
  assert.equal(lookAfterReport(-1, steps, 31), 2);
  assert.equal(lookAfterReport(0, steps, Number.NaN), -1, "a time that cannot be read highlights none, as before");
  // as many reports as a long video makes: the screen would be drawn only when the answer differs from what is kept
  let kept: number | null = null, draws = 0;
  for (let t = 0; t < 40; t += 0.5) { const next = lookAfterReport(kept, steps, t); if (next !== kept) { kept = next; draws++; } }
  assert.equal(draws, 3, "80 reports, 3 draws: into the second step at 12, into the gap at 23, into the third step at 30");
});

test("useSettled listens for the screen's own transition end, only for the one coming in; the web has no such event", () => {
  const hook = src("lib", "usesettled.ts");
  assert.match(hook, /onTransitionEnd: Platform\.OS === "web" \? undefined : /);
  assert.match(hook, /addListener\("transitionEnd", \(e\) => \{ if \(!e\?\.data\?\.closing\) cb\(\); \}\)/);
  assert.match(hook, /return whenSettled\(io, \(\) => setSettled\(true\)\);/);
  assert.match(hook, /\}, \[settled\]\);/, "a new navigation object does not start the waiting over");
});

test("the app reads the kept sound choices of every screen once, a moment after its start, so a video screen finds the answer known", async () => {
  const kv = new Map<string, string>([[soundKey("watch"), "0"]]);
  const reads: string[] = [];
  const store = createSoundStore({ getItem: async (k) => { reads.push(k); return kv.get(k) ?? null; }, setItem: async (k, v) => { kv.set(k, v); } });
  assert.equal(store.peek("watch"), undefined, "before: not known");
  await preloadSounds(store);
  assert.deepEqual(reads.sort(), SOUND_CONTEXTS.map((c) => soundKey(c)).sort(), "each screen's key, once");
  assert.equal(store.peek("watch"), false, "the kept choice");
  assert.equal(store.peek("review"), null, "nothing kept is also an answer");
  assert.equal(store.peek("cook"), null);
  await preloadSounds(store);
  assert.equal(reads.length, SOUND_CONTEXTS.length, "known now: the phone is not asked again");
  // a store that cannot be read is no error
  const broken = createSoundStore({ getItem: async () => { throw new Error("storage blocked"); }, setItem: async () => {} });
  await assert.doesNotReject(preloadSounds(broken));
  // the root layout starts it after the first screen is up, not inside the first drawing
  const layout = src("app", "_layout.tsx");
  assert.match(layout, /import \{ preloadSound \} from "\.\.\/lib\/usesound";/);
  assert.match(layout, /const t = setTimeout\(\(\) => \{ void preloadSound\(\); \}, 2000\);/);
  assert.match(layout, /<PreloadSound \/>/);
});
