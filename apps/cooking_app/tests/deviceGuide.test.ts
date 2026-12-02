// S15P31E109-863 (B안): which device notice the web app shows. PC needs width AND a mouse with no touch screen, never the
// user agent alone; iPhone/iPad (also iPad in desktop mode) see nothing because the web app is their real path.
import assert from "node:assert/strict";
import { test } from "node:test";
import { APK_URL, guideKind, isAppleMobile, phoneAddress, rememberClosed, showGuide, wasClosed } from "../src/lib/deviceGuide";

const WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36";
const MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15";
const ANDROID = "Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36";
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1";
const pc = { ua: WIN, maxTouchPoints: 0, finePointer: true, hover: true, width: 1280 };

test("a wide window with a mouse and no touch screen is a PC", () => {
  assert.equal(guideKind(pc), "pc");
  assert.equal(guideKind({ ...pc, ua: MAC }), "pc");
  assert.equal(guideKind({ ...pc, width: 840 }), "pc");
});

test("not a PC when any of the three is missing: narrow window, touch screen, or a coarse pointer", () => {
  assert.equal(guideKind({ ...pc, width: 839 }), null);
  assert.equal(guideKind({ ...pc, maxTouchPoints: 10 }), null);
  assert.equal(guideKind({ ...pc, finePointer: false, hover: false }), null);
  assert.equal(guideKind({ ...pc, hover: false }), null);
});

test("a desktop user agent on a phone-sized touch screen (e.g. a phone in desktop mode) is not treated as a PC", () => {
  assert.equal(guideKind({ ua: WIN, maxTouchPoints: 5, finePointer: false, hover: false, width: 412 }), null);
});

test("an Android browser gets the app notice at any width, even with a mouse attached", () => {
  assert.equal(guideKind({ ua: ANDROID, maxTouchPoints: 5, finePointer: false, hover: false, width: 412 }), "android");
  assert.equal(guideKind({ ua: ANDROID, maxTouchPoints: 10, finePointer: true, hover: true, width: 1280 }), "android");
});

test("iPhone, iPad and an iPad in desktop mode (a Mac user agent with touch) get no notice", () => {
  assert.equal(guideKind({ ua: IPHONE, maxTouchPoints: 5, finePointer: false, hover: false, width: 390 }), null);
  assert.equal(guideKind({ ua: MAC, maxTouchPoints: 5, finePointer: true, hover: true, width: 1180 }), null);
  assert.ok(isAppleMobile(MAC, 5));
  assert.ok(!isAppleMobile(MAC, 0), "a real Mac has no touch points");
});

test("the phone opens this page without the query or hash, so a one-time sign-in token never ends up in the QR code", () => {
  assert.equal(phoneAddress("https://k15e109.p.ssafy.io", "/app/explore"), "https://k15e109.p.ssafy.io/app/explore");
  assert.equal(APK_URL, "/app/recipick.apk");
});

test("closing is remembered per device and kind; blocked storage never throws and just shows it again", () => {
  const map = new Map<string, string>();
  const store = { getItem: (k: string) => map.get(k) ?? null, setItem: (k: string, v: string) => { map.set(k, v); } };
  assert.equal(wasClosed(store, "pc"), false);
  rememberClosed(store, "pc");
  assert.equal(wasClosed(store, "pc"), true);
  assert.equal(wasClosed(store, "android"), false);
  const blocked = { getItem: () => { throw new Error("SecurityError"); }, setItem: () => { throw new Error("QuotaExceeded"); } };
  assert.doesNotThrow(() => rememberClosed(blocked, "pc"));
  assert.equal(wasClosed(blocked, "pc"), false);
  assert.equal(wasClosed(undefined, "android"), false);
});

// S15P31E109-888 (QA 11/16: the notice about the screen going off is unnecessary): the Android notice talks about the screen being off, which only matters
// while a video is going up
test("the Android notice shows only while a video is being sent; the PC notice is as it was; no notice stays no notice", () => {
  assert.equal(showGuide("android", false), false);
  assert.equal(showGuide("android", true), true);
  assert.equal(showGuide("pc", false), true);
  assert.equal(showGuide("pc", true), true);
  assert.equal(showGuide(null, true), false);
  assert.equal(showGuide(null, false), false);
});
