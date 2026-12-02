import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { checkAudio, MAX_BYTES, statusError, uploadError, type PickedAudio } from "../src/lib/myvoice";
import { MINE, parsePref, voiceField, withMine } from "../src/lib/shortvoice";
import {
  CALIBRATION_MS, GOOD_READ_S, LOUD_TITLE, MAX_READ_S, MAX_TOTAL_MS, MIN_READ_S, NOISY_TITLE, QUIET_TITLE, REF_MAX_S, SERVER_MAX_S, SERVER_MIN_S,
  ambientLevel, ambientNoiseDb, assessRecording, canStop, clock, lengthHint, levelFraction, levelTone, mustStop, percentile, phaseAt, readSeconds, readingHint, recordedAudio,
  type LevelSample, type Meter,
} from "../src/lib/voicerec";
import { BACKGROUNDED, VoiceSession, type Permission, type Ports, type RecorderStatus, type SessionState } from "../src/lib/voicesession";

test("only an audio file up to 20 MB can be picked", () => {
  assert.equal(checkAudio({ name: "음성 001.m4a", mimeType: "audio/mp4", size: 300_000 }), null);
  assert.equal(checkAudio({ name: "rec.wav", mimeType: null, size: null }), null, "the extension is enough");
  assert.match(checkAudio({ name: "photo.jpg", mimeType: "image/jpeg", size: 1000 })!, /녹음 파일/);
  assert.match(checkAudio({ name: "long.m4a", mimeType: "audio/mp4", size: MAX_BYTES + 1 })!, /너무 커요/);
  assert.match(checkAudio({ name: "long.m4a", mimeType: "audio/mp4", size: MAX_BYTES + 1 })!, /10초 안쪽/);
});

test("the server's refusals in plain words", () => {
  assert.match(uploadError(422), /3초~10초/, "the voice worker takes a reference voice of 3-10 s (GPT-SoVITS), so that is what people are told");
  assert.match(uploadError(413), /10초 안쪽/);
  assert.doesNotMatch(uploadError(422) + uploadError(413), /15초/);
  assert.match(uploadError(400), /동의/);
  assert.match(uploadError(500), /다시/);
});

test("voice status distinguishes authentication refusal from service failure", () => {
  assert.match(statusError({ status: 401 }), /로그인/);
  assert.doesNotMatch(statusError({ status: 503 }), /로그인/);
  assert.match(statusError({ status: 503 }), /다시 시도/);
  assert.match(statusError(new Error("network")), /연결/);
});

test("my voice switch: the short asks for voice=mine, saved and read back", () => {
  const p = withMine({ on: false, pick: { speed: "Aoede" } }, true);
  assert.equal(p.on, true, "turning my voice on also turns the voice on");
  assert.equal(voiceField(p, "retro"), MINE);
  assert.equal(voiceField(withMine(p, false), "retro"), "Aoede", "off again: the voice picked before");
  assert.equal(parsePref(JSON.stringify(p)).mine, true);
  assert.equal(parsePref(JSON.stringify({ on: true, pick: {} })).mine, undefined);
});

// ---------- S15P31E109-890: 앱 안에서 녹음 ----------
// 0.1초마다 한 값씩 [from, to) 구간을 채운다. db 가 함수면 그 시각의 값을 쓴다.
const run = (from: number, to: number, db: number | ((t: number) => number), step = 100): LevelSample[] => {
  const out: LevelSample[] = [];
  for (let t = from; t < to; t += step) out.push({ t, db: typeof db === "number" ? db : db(t) });
  return out;
};
// 말하는 구간: 소리가 큰 값(loud)과 작은 값(soft)이 번갈아 나온다 (낱말 사이는 조용하다)
const speech = (from: number, to: number, loud: number, soft: number) => run(from, to, (t) => (Math.floor(t / 100) % 3 === 0 ? soft : loud));

test("the recording rules fit inside the server's 3-15 s window and the voice worker's 3-10 s window", () => {
  assert.ok(MIN_READ_S >= SERVER_MIN_S, "the server needs 3 s after it trims the silence at both ends");
  assert.ok(MAX_TOTAL_MS / 1000 < SERVER_MAX_S);
  assert.ok(MAX_TOTAL_MS / 1000 <= REF_MAX_S, "GPT-SoVITS refuses a reference voice over 10 s (TTS.py _set_prompt_semantic), so the recorder stops by 10 s");
  assert.equal(MAX_TOTAL_MS, CALIBRATION_MS + MAX_READ_S * 1000);
  assert.equal(MAX_TOTAL_MS, 10_000);
  assert.ok(GOOD_READ_S > MIN_READ_S && GOOD_READ_S < MAX_READ_S);
  assert.match(lengthHint(), /9초가 되면 저절로 멈춰요/, "the big clock shows the reading time, so the stop is announced in its terms");
  assert.equal(readSeconds(MAX_TOTAL_MS), MAX_READ_S, "the clock reads 0:09 when the recording stops");
});

test("the first second is quiet time, the reading time starts after it, and the stop rules follow", () => {
  assert.equal(phaseAt(0), "calibrating");
  assert.equal(phaseAt(CALIBRATION_MS - 1), "calibrating");
  assert.equal(phaseAt(CALIBRATION_MS), "reading");
  assert.equal(readSeconds(500), 0);
  assert.equal(readSeconds(4500), 3.5);
  assert.equal(canStop(4499), false, "3.5 s of reading is the least");
  assert.equal(canStop(4500), true);
  assert.equal(mustStop(9_999), false);
  assert.equal(mustStop(10_000), true, "it stops by itself at 10 s");
  assert.equal(clock(0), "0:00");
  assert.equal(clock(5400), "0:05");
  assert.equal(clock(65_000), "1:05");
  assert.equal(clock(-5), "0:00");
  assert.match(readingHint(300), /조용히/);
  assert.match(readingHint(2500), /읽어 주세요/);
  assert.match(readingHint(6000), /읽기 끝/);
  assert.match(readingHint(8_900), /읽기 끝/, "7.9 s of reading");
  assert.match(readingHint(9_000), /저절로/, "8 s of reading: it is about to stop");
  assert.match(readingHint(9_900), /저절로/);
});

test("the level bar and its colours", () => {
  assert.equal(levelFraction(-60), 0);
  assert.equal(levelFraction(-30), 0.5);
  assert.equal(levelFraction(0), 1);
  assert.equal(levelFraction(-160), 0, "silence reads as -160 on Android");
  assert.equal(levelFraction(undefined), 0);
  assert.equal(levelFraction(Number.NaN), 0);
  assert.equal(levelFraction(12), 1);
  assert.equal(levelTone(-20, "peak"), "ok");
  assert.equal(levelTone(-6, "peak"), "loud");
  assert.equal(levelTone(-0.5, "peak"), "clip");
  assert.equal(levelTone(-10, "average"), "loud", "an iOS average reading is lower, so the same colours start lower");
  assert.equal(levelTone(-5, "average"), "clip");
  assert.equal(levelTone(null, "peak"), "ok");
});

test("percentile picks the nearest rank and handles an empty list", () => {
  const v = [10, 1, 5, 2, 9, 3, 8, 4, 7, 6];
  assert.equal(percentile(v, 10), 1);
  assert.equal(percentile(v, 50), 5);
  assert.equal(percentile(v, 90), 9);
  assert.equal(percentile(v, 100), 10);
  assert.equal(percentile([], 50), null);
});

test("the quiet second tells how noisy the room is; silence readings and the start-up blip do not count", () => {
  const room = (db: number) => [{ t: 0, db: -10 }, { t: 100, db: -10 }, ...run(200, CALIBRATION_MS, db)];   // the first 0.2 s is a start-up blip
  assert.equal(ambientLevel(room(-55), "peak"), "quiet");
  assert.equal(ambientLevel(room(-40), "peak"), "noisy");
  assert.equal(ambientLevel(room(-28), "peak"), "very_noisy");
  assert.equal(ambientLevel(room(-60), "average"), "quiet");
  assert.equal(ambientLevel(room(-45), "average"), "noisy");
  assert.equal(ambientLevel(room(-35), "average"), "very_noisy");
  assert.equal(ambientNoiseDb(room(-52)), -52);
  assert.equal(ambientNoiseDb(run(0, CALIBRATION_MS, -160)), null, "-160 is no reading at all");
  assert.equal(ambientNoiseDb([{ t: 300, db: -50 }, { t: 400, db: -50 }]), null, "fewer than 3 readings: not enough");
  assert.equal(ambientLevel([], "peak"), "unknown");
});

test("a clean recording is accepted without a warning", () => {
  const a = assessRecording([...run(0, CALIBRATION_MS, -56), ...speech(CALIBRATION_MS, 8000, -14, -30)], "peak");
  assert.equal(a.verdict, "ok");
  assert.equal(a.blocked, false);
  assert.equal(a.warn, false);
  assert.ok(a.snrDb! >= 38 && a.snrDb! <= 42, `snr ${a.snrDb}`);
  assert.equal(a.clipped, 0);
  assert.ok(a.samples > 60);
});

test("a noisy room only warns (the person may go on) and says it in the agreed words", () => {
  const a = assessRecording([...run(0, CALIBRATION_MS, -37), ...speech(CALIBRATION_MS, 8000, -12, -30)], "peak");
  assert.equal(a.verdict, "noisy");
  assert.equal(a.warn, true);
  assert.equal(a.blocked, false, "noise never blocks the registration");
  assert.equal(a.title, "주변이 시끄러워요. 조용한 곳에서 다시 녹음해 주세요");
  assert.equal(a.title, NOISY_TITLE);
  assert.match(a.advice!, /쓸 수 있어요/);
});

test("a weak voice over a moderate room also warns, by the gap between voice and noise", () => {
  const a = assessRecording([...run(0, CALIBRATION_MS, -46), ...speech(CALIBRATION_MS, 8000, -28, -40)], "peak");
  assert.equal(a.noiseDb, -46, "not louder than the absolute noise limit");
  assert.ok(a.snrDb! < 20);
  assert.equal(a.verdict, "noisy");
  const ok = assessRecording([...run(0, CALIBRATION_MS, -50), ...speech(CALIBRATION_MS, 8000, -27, -40)], "peak");
  assert.equal(ok.verdict, "ok", "23 dB of gap is enough");
});

test("a voice that is too quiet is refused with advice", () => {
  const a = assessRecording([...run(0, CALIBRATION_MS, -62), ...speech(CALIBRATION_MS, 8000, -40, -50)], "peak");
  assert.equal(a.verdict, "quiet");
  assert.equal(a.blocked, true);
  assert.equal(a.title, QUIET_TITLE);
  assert.match(a.advice!, /한 뼘/);
  const ios = assessRecording([...run(0, CALIBRATION_MS, -70), ...speech(CALIBRATION_MS, 8000, -48, -58)], "average");
  assert.equal(ios.verdict, "quiet");
  const fine = assessRecording([...run(0, CALIBRATION_MS, -70), ...speech(CALIBRATION_MS, 8000, -26, -38)], "average");
  assert.equal(fine.verdict, "ok");
});

test("a clipped recording is refused, even in a noisy room, but a few loud pops are not clipping", () => {
  const loud = [...run(0, CALIBRATION_MS, -35), ...speech(CALIBRATION_MS, 7000, -10, -25), ...run(7000, 8000, -0.2)];   // the last second is flat at the top
  const a = assessRecording(loud, "peak");
  assert.equal(a.verdict, "loud");
  assert.equal(a.blocked, true);
  assert.equal(a.title, LOUD_TITLE);
  assert.ok(a.clipped >= 10);
  const pops = [...run(0, CALIBRATION_MS, -56), ...speech(CALIBRATION_MS, 8000, -14, -30), { t: 3000, db: -0.5 }, { t: 5000, db: -0.5 }];
  assert.equal(assessRecording(pops, "peak").verdict, "ok", "two pops in 7 s: no");
});

test("a start of talking inside the quiet second does not make a quiet room look noisy", () => {
  const early = [...run(0, 500, -56), ...run(500, CALIBRATION_MS, -18), ...speech(CALIBRATION_MS, 8000, -14, -56)];   // pauses between the words are quiet
  const a = assessRecording(early, "peak");
  assert.ok(a.noiseDb! <= -50, `noise ${a.noiseDb}`);
  assert.equal(a.verdict, "ok");
});

test("without readings (web, a failed meter) nothing is blocked: the server cleans up", () => {
  for (const s of [[], run(0, 3000, -160), speech(CALIBRATION_MS, 1500, -14, -30)]) {
    const a = assessRecording(s, "peak");
    assert.equal(a.verdict, "unknown");
    assert.equal(a.blocked, false);
    assert.equal(a.warn, false);
    assert.equal(a.title, null);
  }
});

test("a recording from the app goes up like a picked file", () => {
  const a = recordedAudio("file:///cache/Audio/recording-1.m4a", 210_000);
  assert.equal(a.name, "my-voice.m4a");
  assert.equal(a.mimeType, "audio/mp4");
  assert.equal(a.recorded, true);
  assert.equal(checkAudio(a), null);
});

// 마이크는 이 화면에서 녹음을 시작할 때만 쓴다. 기기 없이 소스 글자로 지킨다(tests/largefont.test.ts 와 같은 방식).
const root = join(__dirname, "..");
const read = (...p: string[]) => readFileSync(join(root, ...p), "utf8");
const walk = (dir: string): string[] => readdirSync(dir).flatMap((n) => { const f = join(dir, n); return statSync(f).isDirectory() ? walk(f) : /\.(ts|tsx)$/.test(f) ? [f] : []; });
const rel = (f: string) => f.slice(root.length + 1).replace(/\\/g, "/");

test("the microphone permission is declared for the voice recorder and the recording camera (S15P31E109-950: recordings carry sound)", () => {
  const app = JSON.parse(read("app.json")).expo;
  const blocked: string[] = app.android.blockedPermissions;
  assert.ok(!blocked.includes("android.permission.RECORD_AUDIO"), "RECORD_AUDIO must not be blocked any more, or the recorder cannot ask");
  assert.ok(blocked.includes("android.permission.READ_MEDIA_AUDIO"), "reading the phone's audio library stays blocked");
  const audio = app.plugins.find((p: unknown) => Array.isArray(p) && p[0] === "expo-audio");
  assert.ok(audio, "the expo-audio plugin adds RECORD_AUDIO and the iOS microphone text");
  assert.match(audio[1].microphonePermission, /마이크/);
  assert.equal(audio[1].recordAudioAndroid, true);
  assert.equal(audio[1].enableBackgroundRecording, false, "no recording in the background");
  assert.equal(audio[1].enableBackgroundPlayback, false, "no media service or iOS background audio mode");
  const camera = app.plugins.find((p: unknown) => Array.isArray(p) && p[0] === "expo-camera");
  assert.equal(camera[1].recordAudioAndroid, true, "-950: the recording camera asks for the microphone");
  assert.match(camera[1].microphonePermission, /마이크/);
  assert.notEqual(camera[1].microphonePermission, false, "false would delete the iOS microphone text, depending on the plugin order");
  for (const f of ["cook/[key].tsx"]) {   // -950: capture.tsx records sound when the microphone is allowed (mute={!micPerm?.granted})
    const views = [...read("src", "app", f).matchAll(/<CameraView\s[\s\S]*?\/>/g)].map((m) => m[0]);   // the JSX elements, not the type in useRef<CameraView>
    assert.ok(views.length > 0, `${f}: no CameraView found`);
    for (const v of views) assert.match(v, /\bmute\b/, `${f}: a CameraView without mute would record sound`);
  }
});

test("only the voice recorder uses the audio module, and only the voice screen shows it (not on the web)", () => {
  const files = walk(join(root, "src"));
  assert.deepEqual(files.filter((f) => /from\s+["']expo-audio["']/.test(readFileSync(f, "utf8"))).map(rel), ["src/components/VoiceRecorder.tsx"]);
  assert.deepEqual(files.filter((f) => /<VoiceRecorder\b/.test(readFileSync(f, "utf8"))).map(rel), ["src/app/myvoice.tsx"]);
  assert.match(read("src", "app", "myvoice.tsx"), /Platform\.OS !== "web" \? <VoiceRecorder/);
});

// ---------- S15P31E109-890: 녹음 상태 기계(lib/voicesession.ts)를 가짜 기기로 ----------
const audios = (f: { ready: (PickedAudio | null)[] }): PickedAudio[] => f.ready.filter((a): a is PickedAudio => a !== null);
type Fake = {
  s: VoiceSession; ports: Ports; log: string[]; ready: (PickedAudio | null)[]; busy: boolean[]; states: SessionState[]; files: Set<string>;
  st: RecorderStatus; clock: { now: number }; perm: { get: Permission; request: Permission }; fail: { prepare: boolean };
  /** 녹음기가 ms 만큼 더 녹음했다고 하고 소리 크기 값을 하나 준 뒤 한 번 읽는다 */
  step(ms: number, db?: number): Promise<void>;
  /** 읽는 시간 구간별로 값을 채운다: 처음 1초는 calm, 그 뒤는 말(loud/soft 번갈아) */
  play(untilMs: number, calm: number, loud: number, soft: number): Promise<void>;
};
function fake(opts: { perm?: Partial<Fake["perm"]>; meter?: Meter } = {}): Fake {
  const f = { log: [] as string[], ready: [] as (PickedAudio | null)[], busy: [] as boolean[], states: [] as SessionState[], files: new Set<string>(), uri: null as string | null, n: 0 } as {
    log: string[]; ready: (PickedAudio | null)[]; busy: boolean[]; states: SessionState[]; files: Set<string>; uri: string | null; n: number;
  };
  const st: RecorderStatus = { isRecording: false, durationMillis: 0 };
  const clock = { now: 1_000 };
  const perm = { get: { granted: true, canAskAgain: true }, request: { granted: true, canAskAgain: true }, ...opts.perm };
  const fail = { prepare: false };
  const ports: Ports = {
    permission: { get: async () => perm.get, request: async () => { f.log.push("request"); return perm.request; } },
    audioMode: async (recording) => { f.log.push(`mode:${recording}`); },
    recorder: {
      prepare: async () => { if (fail.prepare) throw new Error("busy"); f.uri = `file:///cache/Audio/recording-${++f.n}.m4a`; f.files.add(f.uri); f.log.push("prepare"); },
      record: (seconds) => { f.log.push(`record:${seconds}`); st.isRecording = true; st.durationMillis = 0; st.metering = undefined; },
      stop: async () => { f.log.push("stop"); st.isRecording = false; },
      status: () => ({ ...st }),
      uri: () => f.uri,
    },
    deleteFile: (u) => { f.files.delete(u); f.log.push("delete"); },
    fileSize: () => 160_000,
    now: () => clock.now,
    every: (ms) => { f.log.push(`every:${ms}`); return () => { f.log.push("every-stop"); }; },
    meter: opts.meter ?? "peak",
  };
  const s = new VoiceSession(ports, { onState: (x) => f.states.push(x), onReady: (a) => f.ready.push(a), onBusy: (b) => f.busy.push(b) });
  const step = async (ms: number, db?: number) => { clock.now += ms; st.durationMillis += ms; st.metering = db; await s.tick(); };
  const play = async (untilMs: number, calm: number, loud: number, soft: number) => {
    while (st.durationMillis < untilMs) { const t = st.durationMillis + 100; await step(100, t <= CALIBRATION_MS ? calm : Math.floor(t / 100) % 3 === 0 ? soft : loud); }
  };
  return Object.assign(f, { s, ports, st, clock, perm, fail, step, play });
}

test("a good recording: permission, the 10 s limit handed to the phone, the quiet second, a clean verdict, and it is offered for registering", async () => {
  const f = fake();
  await f.s.start();
  assert.deepEqual(f.log.slice(0, 5), ["mode:true", "prepare", "record:10", "every:100", ],  "ask nothing when allowed already; prepare; record with the limit; poll every 0.1 s");
  assert.equal(f.s.state.step, "recording");
  assert.deepEqual(f.busy, [true], "the parent locks its other buttons while the microphone is on");
  await f.play(5_600, -56, -14, -30);
  assert.equal(f.s.state.ambient, "quiet");
  assert.ok(f.s.state.ms >= 5_600);
  await f.s.finish();
  const v = f.s.state;
  assert.equal(v.step, "review");
  assert.equal(v.result!.assessment.verdict, "ok");
  assert.equal(v.result!.readS, 4.6);
  assert.equal(f.ready.length, 2, "null at the start, then the recording");
  assert.equal(f.ready[0], null);
  assert.equal(f.ready[1]!.name, "my-voice.m4a");
  assert.equal(f.ready[1]!.size, 160_000);
  assert.equal(f.ready[1]!.recorded, true);
  assert.deepEqual(f.busy, [true, false]);
  assert.deepEqual(f.log.filter((x) => x.startsWith("mode")), ["mode:true", "mode:false"], "the sound goes back to the loudspeaker after recording");
  assert.equal(f.files.size, 1, "the recording stays for the playback and the upload");
  // record again: the old file goes, a new one is made
  await f.s.again();
  assert.equal(f.ready.at(-1), null);
  assert.equal(f.files.size, 1);
  assert.ok(f.log.includes("delete"));
  assert.equal(f.s.state.step, "recording");
  assert.equal(f.s.state.result, null);
});

test("the phone asks only when it may, and a refusal leaves no recorder running", async () => {
  const asked = fake({ perm: { get: { granted: false, canAskAgain: true }, request: { granted: true, canAskAgain: true } } });
  await asked.s.start();
  assert.ok(asked.log.includes("request"));
  assert.equal(asked.s.state.step, "recording");
  const refused = fake({ perm: { get: { granted: false, canAskAgain: true }, request: { granted: false, canAskAgain: true } } });
  await refused.s.start();
  assert.equal(refused.s.state.step, "denied");
  assert.equal(refused.s.state.canAskAgain, true);
  assert.ok(!refused.log.includes("prepare"));
  assert.deepEqual(refused.busy, [true, false]);
  const blocked = fake({ perm: { get: { granted: false, canAskAgain: false } } });
  await blocked.s.start();
  assert.equal(blocked.s.state.step, "denied");
  assert.equal(blocked.s.state.canAskAgain, false, "the screen then offers the phone's settings");
  assert.ok(!blocked.log.includes("request"), "asking again would do nothing");
  // back from the settings
  blocked.perm.get = { granted: true, canAskAgain: true };
  await blocked.s.settingsReturned();
  assert.equal(blocked.s.state.step, "idle");
  blocked.perm.get = { granted: false, canAskAgain: false };
  await blocked.s.start();
  await blocked.s.settingsReturned();
  assert.match(blocked.s.state.message, /아직 마이크가 허용되지 않았어요/);
});

test("the recording stops by itself at 10 s, or when the phone stopped it first", async () => {
  const f = fake();
  await f.s.start();
  await f.play(9_900, -56, -14, -30);
  assert.equal(f.s.state.step, "recording");
  await f.step(100, -14);
  assert.equal(f.s.state.step, "review", "10 s: finish");
  assert.equal(f.s.state.result!.readS, 9);
  const g = fake();
  await g.s.start();
  await g.play(5_000, -56, -14, -30);
  g.st.isRecording = false;                 // the phone stopped (its own limit, an interruption)
  await g.step(100, -14);
  assert.equal(g.s.state.step, "review");
});

test("a recording that is too short is thrown away with a hint, and nothing is offered for registering", async () => {
  const f = fake();
  await f.s.start();
  await f.play(2_000, -56, -14, -30);
  f.st.isRecording = false;
  f.clock.now += 2_000;                     // the phone had stopped 2 s ago
  await f.s.tick();
  assert.equal(f.s.state.step, "error");
  assert.match(f.s.state.message, /너무 짧아요/);
  assert.equal(f.files.size, 0, "the file is deleted");
  assert.equal(audios(f).length, 0);
  assert.equal(f.ready.length, 1, "only the null that cleared the previous recording at the start");
  assert.equal(f.busy.at(-1), false);
});

test("a voice that is too quiet or clipped is not offered; a noisy room is offered only after 그래도 사용하기", async () => {
  const quiet = fake();
  await quiet.s.start();
  await quiet.play(6_000, -62, -40, -50);
  await quiet.s.finish();
  assert.equal(quiet.s.state.result!.assessment.verdict, "quiet");
  assert.equal(audios(quiet).length, 0, "never offered");
  quiet.s.accept();
  assert.equal(audios(quiet).length, 0, "and 그래도 사용하기 does not work on a blocked recording");
  const noisy = fake();
  await noisy.s.start();
  await noisy.play(6_000, -37, -12, -30);
  assert.equal(noisy.s.state.ambient, "noisy", "the banner appears right after the quiet second");
  await noisy.s.finish();
  assert.equal(noisy.s.state.result!.assessment.warn, true);
  assert.equal(audios(noisy).length, 0, "waits for the person");
  noisy.s.accept();
  assert.equal(noisy.s.state.accepted, true);
  assert.equal(audios(noisy).length, 1);
  assert.equal(audios(noisy)[0].recorded, true);
});

test("when the app leaves the front or the screen closes, the microphone is let go and the file is deleted", async () => {
  const a = fake();
  await a.s.start();
  await a.play(3_000, -56, -14, -30);
  await a.s.appLeft();
  assert.equal(a.s.state.step, "error");
  assert.equal(a.s.state.message, BACKGROUNDED);
  assert.ok(a.log.includes("stop"));
  assert.equal(a.files.size, 0);
  assert.equal(a.busy.at(-1), false);
  const b = fake();
  await b.s.start();
  await b.play(3_000, -56, -14, -30);
  const events = b.states.length;
  b.s.dispose();
  assert.ok(b.log.includes("stop"));
  assert.equal(b.files.size, 0);
  await b.step(100, -14);
  await b.s.finish();
  await b.s.start();
  assert.equal(b.states.length, events, "nothing is reported after the screen is gone");
  const c = fake();
  await c.s.start();
  await c.play(5_600, -56, -14, -30);
  await c.s.finish();
  c.s.dispose();
  assert.equal(c.files.size, 0, "a recording that was never registered is deleted when the screen closes");
  assert.equal(await fake().s.appLeft(), undefined, "the app leaving with no recording does nothing");
});

test("a failing recorder, a double press and a recorder that never starts are handled", async () => {
  const f = fake();
  f.fail.prepare = true;
  await f.s.start();
  assert.equal(f.s.state.step, "error");
  assert.match(f.s.state.message, /녹음을 시작하지 못했어요/);
  assert.equal(f.busy.at(-1), false);
  f.fail.prepare = false;
  await f.s.start();
  assert.equal(f.s.state.step, "recording", "it can be tried again");
  const g = fake();
  await Promise.all([g.s.start(), g.s.start()]);
  assert.equal(g.log.filter((x) => x === "prepare").length, 1, "one press, one recorder");
  const h = fake();
  await h.s.start(true);
  assert.equal(h.s.state.step, "idle", "disabled (an upload is running): nothing starts");
  assert.deepEqual(h.log, []);
  const w = fake();
  await w.s.start();
  w.clock.now += 4_500;                     // 4.5 s on the clock and the recorder still says 0 ms
  await w.s.tick();
  assert.equal(w.s.state.step, "error");
  assert.match(w.s.state.message, /녹음이 시작되지 않았어요/);
  assert.ok(w.log.includes("stop"));
  assert.equal(w.files.size, 0);
});

test("the clock of the phone is used while the recorder still reports no time, and a missing meter gives no verdict", async () => {
  const f = fake();
  await f.s.start();
  for (let i = 0; i < 30; i++) { f.clock.now += 100; await f.s.tick(); }     // 3 s: the recorder says 0 ms and there is no meter value
  assert.equal(f.s.state.step, "recording", "under the 4 s the recorder is given to start");
  assert.ok(f.s.state.ms >= 2_900, "wall clock: " + f.s.state.ms);
  assert.equal(f.s.state.db, null);
  f.st.durationMillis = 5_600;                // now it reports real time (still no meter)
  await f.s.tick();
  await f.s.finish();
  assert.equal(f.s.state.step, "review");
  assert.equal(f.s.state.result!.assessment.verdict, "unknown");
  assert.equal(audios(f).length, 1, "unknown is not blocked");
});
