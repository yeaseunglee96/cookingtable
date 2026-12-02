// 촬영 준비 (S15P31E109-873): the place chosen for the phone changes the dotted frame and its words, the live preview camera runs only while it
// can be seen, and the two cameras are handed over one after the other.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import {
  CAMERA_HANDOFF_MS, DEFAULT_SPOT, SPOT_KEYS, SPOT_MAP_MAX, SPOT_NOTE, guideBox, guideStyle, handOffCamera, handoffWaitMs, isSpot, parseSpot, parseSpotMap,
  previewCameraOn, previewSize, putSpot, spotInfo, stampSpot, type SpotKey,
} from "../src/lib/capturespot";

const S22 = 1080 / 2340;   // the phone the shapes were drawn on
const EDGE = 0.04;

test("three places, and each one has its own words for the card, the preview, the camera screen and the shooting habit", () => {
  assert.deepEqual([...SPOT_KEYS], ["top", "side", "board"]);
  assert.ok(SPOT_KEYS.includes(DEFAULT_SPOT));
  for (const key of SPOT_KEYS) for (const word of Object.values(spotInfo(key)).filter((v) => typeof v === "string")) assert.ok((word as string).trim().length > 0, key);
  // choosing another place must change what the screen says, not only an icon
  for (const field of ["label", "hint", "tag", "tip", "band", "center", "note"] as const) {
    assert.equal(new Set(SPOT_KEYS.map((k) => spotInfo(k)[field])).size, SPOT_KEYS.length, field);
  }
  assert.equal(spotInfo("top").label, "위에서");
  assert.equal(spotInfo("side").label, "옆에서");
  assert.equal(spotInfo("board").label, "도마 앞");
});

test("a place is read from a route parameter, a stored string or a list; anything else is nothing", () => {
  assert.equal(parseSpot("side"), "side");
  assert.equal(parseSpot(["board", "top"]), "board");
  for (const bad of [undefined, null, "", "TOP", "left", 3, {}, [], ["x"]]) assert.equal(parseSpot(bad), undefined, String(bad));
  assert.equal(isSpot("top"), true);
  assert.equal(isSpot("bottom"), false);
});

test("the dotted frame stays inside the picture, away from every edge, on tall, ordinary and wide phones", () => {
  for (const aspect of [0.3, 0.4, S22, 0.5, 9 / 16, 0.75, 1, 1.2, 2]) {
    for (const key of SPOT_KEYS) {
      const b = guideBox(key, aspect);
      assert.ok(b.width > 0.3 && b.height > 0.1, `${key} ${aspect}`);
      assert.ok(b.left >= EDGE - 1e-9 && b.top >= EDGE - 1e-9, `${key} ${aspect} starts inside`);
      assert.ok(b.left + b.width <= 1 - EDGE + 1e-9 && b.top + b.height <= 1 - EDGE + 1e-9, `${key} ${aspect} ends inside`);
      assert.ok(b.height <= 0.6 + 1e-9, `${key} ${aspect} not too tall`);
    }
  }
});

test("위에서 is a wide square round the middle, 옆에서 lies in the lower half, 도마 앞 is a wide flat board", () => {
  const top = guideBox("top", S22), side = guideBox("side", S22), board = guideBox("board", S22);
  // shape as the eye sees it on the phone: width in pixels ÷ height in pixels
  const eye = (b: { width: number; height: number }) => (b.width / b.height) * S22;
  assert.ok(Math.abs(eye(top) - 1) < 1e-9);
  assert.ok(Math.abs(eye(side) - 1.3) < 1e-9);
  assert.ok(Math.abs(eye(board) - 1.6) < 1e-9);
  assert.ok(eye(board) > eye(side) && eye(side) > eye(top));
  // the pan frame is centred; the side frame begins in the lower half; the board frame is a little below the middle
  assert.ok(Math.abs(top.left + top.width / 2 - 0.5) < 1e-9 && Math.abs(top.top + top.height / 2 - 0.5) < 1e-9);
  assert.ok(side.top >= 0.5 && side.top + side.height < 0.9);
  assert.ok(board.top + board.height / 2 > 0.5 && board.top + board.height / 2 < 0.6);
  // the three frames are different frames
  assert.notDeepEqual(top, side); assert.notDeepEqual(side, board); assert.notDeepEqual(top, board);
});

test("a view shape that cannot be measured falls back to the reference phone; a very wide view keeps the frame small enough", () => {
  for (const key of SPOT_KEYS) for (const bad of [NaN, 0, -1, Infinity]) assert.deepEqual(guideBox(key, bad), guideBox(key, S22), `${key} ${bad}`);
  const wide = guideBox("top", 1.2);
  assert.ok(wide.height <= 0.6 + 1e-9 && wide.width <= 0.92 + 1e-9);
});

test("the frame becomes the percentages a style takes, with one decimal", () => {
  assert.deepEqual(guideStyle(guideBox("top", S22)), { left: "8%", top: "30.6%", width: "84%", height: "38.8%" });
  assert.deepEqual(guideStyle({ left: 0.1, top: 0.28, width: 0.8, height: 0.44 }), { left: "10%", top: "28%", width: "80%", height: "44%" });
});

test("the preview is a small copy of the camera screen: the window's shape, between 170 and 290 high", () => {
  assert.deepEqual(previewSize({ width: 360, height: 780 }), { height: 250, aspect: 360 / 780 });
  assert.equal(previewSize({ width: 320, height: 480 }).height, 170);
  assert.equal(previewSize({ width: 800, height: 1600 }).height, 290);
  assert.equal(previewSize({ width: 1280, height: 800 }).aspect, 0.75);   // a wide window does not make a wide preview
  assert.equal(previewSize({ width: 100, height: 1000 }).aspect, 0.4);
  assert.deepEqual(previewSize({ width: 0, height: 0 }), { height: 170, aspect: S22 });
  assert.deepEqual(previewSize({ width: NaN, height: NaN }), { height: 170, aspect: S22 });
});

test("the preview camera runs only on the prep screen, in front, with the camera allowed, before 녹화 시작", () => {
  const on = { prep: true, granted: true, focused: true, appActive: true, starting: false };
  assert.equal(previewCameraOn(on), true);
  for (const key of ["prep", "granted", "focused", "appActive"] as const) assert.equal(previewCameraOn({ ...on, [key]: false }), false, key);
  assert.equal(previewCameraOn({ ...on, starting: true }), false);
  // the recording screen (prep over) and a screen without permission never run the preview camera
  assert.equal(previewCameraOn({ ...on, prep: false }), false);
  assert.equal(previewCameraOn({ ...on, granted: false }), false);
});

test("a running preview camera is let go before the recording camera is mounted; with none running there is nothing to wait for", async () => {
  assert.ok(CAMERA_HANDOFF_MS >= 100 && CAMERA_HANDOFF_MS <= 1000);
  assert.equal(handoffWaitMs(true), CAMERA_HANDOFF_MS);
  assert.equal(handoffWaitMs(false), 0);
  for (const previewWasOn of [true, false]) {
    const events: string[] = [];
    await handOffCamera({
      previewWasOn,
      stopPreview: () => { events.push("preview camera down"); },
      wait: async (ms) => { events.push(`wait ${ms}`); },
      startRecording: async () => { events.push("recording camera up"); },
    });
    assert.deepEqual(events, previewWasOn ? ["preview camera down", `wait ${CAMERA_HANDOFF_MS}`, "recording camera up"] : ["preview camera down", "recording camera up"]);
  }
});

test("the recording camera is not mounted before the wait is over, and a failing step stops the hand-over", async () => {
  let up = false, release: () => void = () => {};
  const waiting = handOffCamera({ previewWasOn: true, stopPreview: () => {}, wait: () => new Promise<void>((r) => { release = r; }), startRecording: () => { up = true; } });
  await Promise.resolve();
  assert.equal(up, false);   // still waiting for the preview camera to let go
  release();
  await waiting;
  assert.equal(up, true);
  await assert.rejects(handOffCamera({ previewWasOn: true, stopPreview: () => {}, wait: async () => { throw new Error("stop"); }, startRecording: () => { up = false; } }));
  assert.equal(up, true);    // the failed hand-over did not start a recording camera
});

test("the place of a recording: read from storage without trusting it, kept by record id, only the newest kept", () => {
  assert.deepEqual(parseSpotMap(null), {});
  assert.deepEqual(parseSpotMap(""), {});
  assert.deepEqual(parseSpotMap("not json"), {});
  assert.deepEqual(parseSpotMap("[]"), {});
  assert.deepEqual(parseSpotMap('{"a":"top","b":"left","c":3,"d":"board"}'), { a: "top", d: "board" });

  const m1 = putSpot({}, "r1", "top");
  const m2 = putSpot(m1, "r2", "board");
  assert.deepEqual(m2, { r1: "top", r2: "board" });
  assert.deepEqual(m1, { r1: "top" });   // the old map is not changed
  const m3 = putSpot(m2, "r1", "side");   // the same record again: replaced, and now the newest
  assert.deepEqual(Object.entries(m3), [["r2", "board"], ["r1", "side"]]);

  let big = {};
  for (let i = 0; i < SPOT_MAP_MAX + 10; i++) big = putSpot(big, `r${i}`, SPOT_KEYS[i % 3]);
  const ids = Object.keys(big);
  assert.equal(ids.length, SPOT_MAP_MAX);
  assert.equal(ids[0], "r10");
  assert.equal(ids[ids.length - 1], `r${SPOT_MAP_MAX + 9}`);
  assert.deepEqual(parseSpotMap(JSON.stringify(big)), big);   // what is written can be read back
});

test("a record gets the place of its recording once; a place it already has is kept; nothing known changes nothing", () => {
  type Row = { id: string; dish?: string; spot?: SpotKey };
  const rec: Row = { id: "r1", dish: "볶음밥" };
  assert.deepEqual(stampSpot(rec, "side"), { id: "r1", dish: "볶음밥", spot: "side" });
  const has: Row = { id: "r2", spot: "top" };
  assert.equal(stampSpot(has, "board"), has);
  assert.equal(stampSpot(rec, undefined), rec);
  assert.deepEqual(rec, { id: "r1", dish: "볶음밥" });   // the original record is not changed
});

// ---------- S15P31E109-906 (team QA 11/17): people took 도마 앞 for a place they had to film from; "약 1분" at the top right confused them ----------
const captureSrc = () => readFileSync(join(__dirname, "..", "src", "app", "capture.tsx"), "utf8").replace(/\r\n/g, "\n");

test("906: the three cards say what the phone sees from there, none of them sounds like a rule about what to film", () => {
  for (const key of SPOT_KEYS) assert.match(spotInfo(key).hint, /잘 보여요$/, key);
  assert.equal(spotInfo("board").hint, "도마가 잘 보여요");
  assert.ok(!/위주|만 찍|꼭|반드시/.test(SPOT_KEYS.map((k) => spotInfo(k).hint).join(" ")));
  // the labels are the places, as before (the choice, its frame and its words are unchanged)
  assert.deepEqual(SPOT_KEYS.map((k) => spotInfo(k).label), ["위에서", "옆에서", "도마 앞"]);
});

test("906: the 약 1분 at the right of the 촬영 준비 bar is gone, and nothing else is on that bar", () => {
  const capture = captureSrc();
  assert.ok(!capture.includes("<Text style={s.small}>약 1분</Text>"));
  assert.ok(!/약 1분/.test(capture.replace(/^\s*\{?\/\*.*\*\/\}?\s*$/gm, "").replace(/^\s*\/\/.*$/gm, "")), "no 약 1분 in what the screen draws (the note that explains the removal is a comment)");
  assert.ok(capture.includes('<BackBar title="촬영 준비" onBack={() => goBack(router)} />'));
});

// 0.4.17 (장효준 2026-11-22 최종 미리보기 ④): 873·906 의 위치 고르기와 점선 박스를 되돌린다. 위치 글귀(spotInfo)는 옛 기록을 읽는 데 남는다(위 시험들)
test("0.4.17: 촬영 준비에 위치 고르기·점선 박스·밝기 줄이 없고, 새 녹화에는 위치가 붙지 않는다", () => {
  const capture = captureSrc();
  const drawn = capture.replace(/^\s*\{?\/\*.*\*\/\}?\s*$/gm, "").replace(/^\s*\/\/.*$/gm, "");
  for (const gone of ["어디에 휴대폰을 둘까요?", "SPOT_KEYS", "chooseSpot", "guideBox", "guideStyle", "밝은 곳에서", "borderStyle: \"dashed\""]) assert.ok(!drawn.includes(gone), gone);
  assert.ok(capture.includes('<Text style={s.title}>손과 냄비가 보이게 세워 주세요</Text>'));
  assert.ok(capture.includes('params: { ms: String((Date.now() - started.current)), mime: "video/mp4" } }'), "analyze gets no spot");
  // 휴대폰 고정은 센서 값으로만: 센서가 없으면 줄이 없다
  assert.ok(capture.includes("Accelerometer.isAvailableAsync()") && capture.includes("if (!ok) { setSteady(null); return; }"));
  assert.ok(capture.includes("{steady ? ("), "the row is drawn only with a sensor");
});
