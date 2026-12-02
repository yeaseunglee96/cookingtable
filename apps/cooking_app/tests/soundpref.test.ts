// S15P31E109-897: videos in the app never played a sound (the player was muted on every screen but the short made on the server). Now a button over
// the video turns the sound on and off, each screen starts from its own state, and the last choice for a screen is kept on the phone.
// The rules and the store are pure (lib/soundpref.ts is given the phone's storage). How the player and the screens use them is checked from the source
// text, the way tests/reviewlayout.test.ts does, because the screens need a device to render.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import {
  cookLoopNote, createSoundStore, keptFor, parseSound, resolveSound, serializeSound, SOUND_CONTEXTS, SOUND_DEFAULT, soundDefault, soundKey, soundLabel,
  type KV, type SoundContext,
} from "../src/lib/soundpref";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
const line = (text: string, needle: string) => {
  const hit = text.split("\n").find((l) => l.includes(needle));
  assert.ok(hit, `not found: ${needle}`);
  return hit;
};

// the phone's storage: a Map that counts what is asked of it and can be made to fail or to answer late
function phone(opts: { failRead?: boolean; failWrite?: boolean; readWaits?: Promise<void> } = {}) {
  const m = new Map<string, string>();
  const calls = { get: 0, set: 0 };
  const kv: KV = {
    getItem: async (k) => { calls.get++; if (opts.readWaits) await opts.readWaits; if (opts.failRead) throw new Error("blocked"); return m.get(k) ?? null; },
    setItem: async (k, v) => { calls.set++; if (opts.failWrite) throw new Error("blocked"); m.set(k, v); },
  };
  return { m, calls, kv };
}

// ---- the rules ----
test("three screens, each with its own key and its own start: 영상 보기 and 단계 확인 with sound, 단계별 보기 without", () => {
  assert.deepEqual([...SOUND_CONTEXTS], ["watch", "review", "cook"]);
  assert.deepEqual(SOUND_DEFAULT, { watch: true, review: true, cook: true });
  assert.deepEqual(SOUND_CONTEXTS.map((c) => soundKey(c)), ["recipick-sound-watch", "recipick-sound-review", "recipick-sound-cook"]);
  for (const c of SOUND_CONTEXTS) assert.equal(soundDefault(c), SOUND_DEFAULT[c]);
  assert.equal(soundDefault(), false, "a player with no screen to ask (a preview in a feed or a list) is silent");
});

test("a stored value is read as on or off, anything else as nothing kept", () => {
  assert.equal(parseSound("1"), true);
  assert.equal(parseSound("0"), false);
  for (const bad of [null, undefined, "", "true", "false", "on", " 1", "1 ", 1, 0, true, {}, []]) assert.equal(parseSound(bad), undefined, JSON.stringify(bad));
  assert.equal(serializeSound(true), "1");
  assert.equal(serializeSound(false), "0");
  for (const on of [true, false]) assert.equal(parseSound(serializeSound(on)), on);
});

test("what decides the sound: the press, then the caller, then the kept choice, then the screen's start", () => {
  // a press during this view wins over everything
  assert.deepEqual(resolveSound({ context: "cook", remembered: false, pressed: { context: "cook", on: true } }), { on: true, ready: true });
  assert.deepEqual(resolveSound({ context: "watch", remembered: true, pressed: { context: "watch", on: false } }), { on: false, ready: true });
  assert.deepEqual(resolveSound({ forced: true, pressed: { forced: true, on: false } }), { on: false, ready: true }, "the button can change what a caller started with");
  // the caller decides (Player's `muted`): nothing is read, so the player is ready at once whatever was kept
  assert.deepEqual(resolveSound({ context: "watch", forced: false, remembered: true }), { on: false, ready: true });
  assert.deepEqual(resolveSound({ forced: true }), { on: true, ready: true });
  // the kept choice wins over the screen's start, in both directions
  assert.deepEqual(resolveSound({ context: "watch", remembered: false }), { on: false, ready: true });
  assert.deepEqual(resolveSound({ context: "cook", remembered: true }), { on: true, ready: true });
  // nothing kept (null): the screen's start
  for (const ctx of SOUND_CONTEXTS) assert.deepEqual(resolveSound({ context: ctx, remembered: null }), { on: SOUND_DEFAULT[ctx], ready: true }, ctx);
  // not read yet: the player waits, silent (ready is false), so someone who turned the sound off is not greeted by a moment of sound
  for (const ctx of SOUND_CONTEXTS) assert.deepEqual(resolveSound({ context: ctx }), { on: SOUND_DEFAULT[ctx], ready: false }, ctx);
  // nothing to ask: silent and ready, as every other video was before
  assert.deepEqual(resolveSound({}), { on: false, ready: true });
});

test("a press made under other settings does not count: another screen, or a caller that has decided differently since", () => {
  assert.deepEqual(resolveSound({ context: "cook", remembered: null, pressed: { context: "watch", on: true } }), { on: true, ready: true });
  assert.deepEqual(resolveSound({ forced: false, pressed: { forced: true, on: true } }), { on: false, ready: true });
  assert.deepEqual(resolveSound({ context: "watch", remembered: null, pressed: { context: "watch", forced: true, on: false } }), { on: true, ready: true });
});

test("only a player that leaves the decision to the person reads and keeps anything", () => {
  assert.equal(keptFor("watch"), "watch");
  assert.equal(keptFor("cook", undefined), "cook");
  assert.equal(keptFor("cook", false), undefined, "muted given: the caller decided");
  assert.equal(keptFor("review", true), undefined);
  assert.equal(keptFor(undefined), undefined);
  assert.equal(keptFor(undefined, true), undefined);
});

// ---- the store ----
test("nothing kept yet: the screen's own start applies, and the store knows that after one read", async () => {
  const p = phone();
  const store = createSoundStore(p.kv);
  assert.equal(store.peek("watch"), undefined, "not read yet");
  assert.equal(await store.load("watch"), undefined);
  assert.equal(store.peek("watch"), null, "read, nothing kept");
  assert.equal(await store.load("watch"), undefined);
  assert.equal(p.calls.get, 1, "the phone's storage is asked once per screen per run");
  assert.equal(store.peek("cook"), undefined, "another screen is still unread");
});

test("a choice is kept per screen, known at once, and read back by the next run", async () => {
  const p = phone();
  const store = createSoundStore(p.kv);
  const saving = store.save("cook", true);
  assert.equal(store.peek("cook"), true, "known before the write has finished");
  await saving;
  assert.equal(p.m.get("recipick-sound-cook"), "1");
  await store.save("watch", false);
  assert.equal(p.m.get("recipick-sound-watch"), "0");
  // the next run: a new store over the same storage
  const next = createSoundStore(p.kv);
  assert.equal(await next.load("cook"), true);
  assert.equal(await next.load("watch"), false);
  assert.equal(await next.load("review"), undefined, "a screen nobody has chosen on starts as it did");
  assert.equal(p.m.has("recipick-sound-review"), false);
  // the last choice wins
  await next.save("cook", false);
  assert.equal(await createSoundStore(p.kv).load("cook"), false);
});

test("a choice on one screen does not change another's start", async () => {
  const p = phone();
  const store = createSoundStore(p.kv);
  await store.save("cook", true);
  for (const ctx of ["watch", "review"] as SoundContext[]) assert.equal(await createSoundStore(p.kv).load(ctx), undefined, ctx);
  assert.equal([...p.m.keys()].join(), "recipick-sound-cook");
});

test("a value this build did not write is ignored", async () => {
  const p = phone();
  p.m.set("recipick-sound-watch", "loud");
  assert.equal(await createSoundStore(p.kv).load("watch"), undefined);
});

test("storage that cannot be read or written never throws: nothing is remembered, and a choice still holds for this run", async () => {
  const bad = phone({ failRead: true, failWrite: true });
  const store = createSoundStore(bad.kv);
  assert.equal(await store.load("watch"), undefined);
  assert.equal(store.peek("watch"), null, "the screen is not left waiting for a read that failed");
  await store.save("watch", false);   // does not throw
  assert.equal(store.peek("watch"), false);
  assert.equal(await store.load("watch"), false);
  assert.equal(bad.m.size, 0);
});

test("a choice pressed while the first read is still running is not overwritten by what the read finds", async () => {
  let release!: () => void;
  const gate = new Promise<void>((r) => { release = r; });
  const p = phone({ readWaits: gate });
  p.m.set("recipick-sound-cook", "0");
  const store = createSoundStore(p.kv);
  const reading = store.load("cook");
  await store.save("cook", true);   // pressed while the read waits
  release();
  assert.equal(await reading, true);
  assert.equal(store.peek("cook"), true);
  assert.equal(p.m.get("recipick-sound-cook"), "1");
});

// ---- the words ----
test("the button is named for what it does, and 단계별 보기's pill says 소리 없음 only while it runs with the sound off", () => {
  assert.equal(soundLabel(true), "소리 끄기");
  assert.equal(soundLabel(false), "소리 켜기");
  // S15P31E109-910: the steps go on by themselves now, so the pill says that and how to stop (it said "이 단계만 반복" before)
  assert.equal(cookLoopNote("running", true), "", "S15P31E109-938: nothing while it runs");
  assert.equal(cookLoopNote("running", false), "");
  // stopped (by a tap, or the last step ended): the video is stopped too, and the pill says how to go on (as before, whatever the sound)
  assert.equal(cookLoopNote("stopped", false), "멈췄어요 · 화면을 누르면 이어서 가요");
  assert.equal(cookLoopNote("stopped", true), "멈췄어요 · 화면을 누르면 이어서 가요");
  // not started yet: the screen still comes in, or the camera is getting ready
  assert.equal(cookLoopNote("starting", false), "곧 시작해요");
  assert.equal(cookLoopNote("starting", true), "곧 시작해요");
});

// ---- the player and the screens (source text) ----
test("Player: a button of at least 44 px in the top-right corner, named by the state, left out by soundButton={false}; `muted` still decides for a caller that passes it", () => {
  const player = src("components", "Player.tsx");
  assert.match(player, /soundButton = true/, "the button is there unless a caller says otherwise");
  assert.match(player, /soundButton && sound\.ready \?/);
  assert.match(player, /accessibilityRole="button" accessibilityLabel=\{soundLabel\(sound\.on\)\}/);
  const target = Number(/const SOUND_TARGET = (\d+);/.exec(player)![1]);
  assert.ok(target >= 44, `${target}`);
  assert.match(line(player, "  sound: {"), /position: "absolute", top: \d+, right: \d+, width: SOUND_TARGET, height: SOUND_TARGET/);
  // the caller's muted (the short made on the server passes false) goes in as "decided", the other way round: sound on
  assert.match(player, /useSound\(soundContext, forcedMuted === undefined \? undefined : !forcedMuted\)/);
  assert.doesNotMatch(player, /muted = true/, "no screen starts silent just because it said nothing");
  // the video follows the answer, silent until it is known
  assert.match(player, /const silent = !sound\.ready \|\| !sound\.on;/);
  assert.match(player, /p\.muted = silent;/);
  assert.match(player, /useEffect\(\(\) => \{ player\.muted = silent; wrote\.current = Date\.now\(\); \}, \[silent\]\);/);
  // the video's own controls (a browser's volume button) are followed, but the echo of our own write is not taken for the person's doing
  assert.match(player, /useEventListener\(player, "mutedChange", \(\{ muted \}\) => \{\n\s+if \(!sound\.ready \|\| Date\.now\(\) - wrote\.current < ECHO_MS\) return;\n\s+if \(muted === sound\.on\) sound\.set\(!muted\);/);
  assert.ok(Number(/const ECHO_MS = (\d+);/.exec(player)![1]) >= 200, "long enough for a late echo");
});

test("Player: the audio session is set on purpose, and what cannot be done about the silent switch is written down where the player is", () => {
  const player = src("components", "Player.tsx");
  assert.match(player, /p\.audioMixingMode = "auto";/);
  assert.match(player, /p\.staysActiveInBackground = false;/);
  assert.match(player, /The phone's silent switch: expo-video 58 has no option that follows it/);
  assert.match(player, /ios\/AudioSessionPolicy\.swift/);
});

test("the player keeps its fitted geometry and only a visible screen may request playback", () => {
  const player = src("components", "Player.tsx");
  assert.match(player, /<View style=\{\[st\.v, \{ maxHeight: Math\.round\(height \* 0\.45\) \}, style\]\}>/);
  const video = player.split("\n").find(l => l.includes("<VideoView "))!;
  assert.match(video, /nativeControls=\{controls\}/);
  assert.match(video, /contentFit="contain"/);
  assert.match(video, /onFirstFrameRender=\{\(\) => setDrawn\(true\)\}/);
  // a <video> on the web is a replaced element: four edges at 0 would not stretch it, so it is given its width and height
  assert.match(line(player, "  fill: {"), /position: "absolute", top: 0, left: 0, width: "100%", height: "100%"/);
  assert.match(player, /if \(visible && \(playing \?\? autoPlay\)\) p\.play\(\);/);
  assert.match(player, /if \(playing && visibleRef\.current\) player\.play\(\); else player\.pause\(\);/);
});

test("the three screens ask for their own sound: 영상 보기 watch, 단계 확인 review, 단계별 보기 cook; the short made on the server keeps its sound", () => {
  assert.match(line(src("app", "watch", "[key].tsx"), "<Player "), /soundContext="watch"/);
  assert.match(line(src("app", "result.tsx"), "<Player "), /soundContext="review"/);
  const cook = src("app", "cook", "[key].tsx");
  const cookPlayer = line(cook, "<Player ");
  assert.match(cookPlayer, /soundContext="cook"/);
  assert.match(cookPlayer, /onSoundChange=\{setSound\}/);
  assert.match(cookPlayer, /playing=\{running\}/, "-884: the step timer still decides play and pause");
  assert.match(cook, /useState\(soundDefault\("cook"\)\)/);
  assert.match(cook, /\{cookLoopNote\(run, sound\)\}/, "the pill follows the run state and the sound");
  assert.ok(!cook.includes("이 단계만 반복 · 소리 없음"), "the words live in soundpref.ts, not fixed in the screen");
  // S15P31E109-983: the phone's short plays in its style's card of the rotating row (StylePicker.tsx); the web short stays in the share screen
  const previews = [...src("app", "share", "[kind].tsx").split("\n"), ...src("components", "StylePicker.tsx").split("\n")].filter((l) => l.includes("<Player "));
  assert.equal(previews.length, 2, "the web short and the phone's short");
  for (const l of previews) assert.match(l, /muted=\{false\}/);
});
