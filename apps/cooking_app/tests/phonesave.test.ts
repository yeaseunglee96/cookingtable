// 휴대폰에 저장 (S15P31E109-891): copying a record's video into the phone's gallery, only when the person asks.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { phoneSaveAvailable, phoneSaveNote, savePhoneVideo, type PhoneSaveIO } from "../src/lib/phonesave";

const read = (p: string) => fs.readFileSync(path.resolve(p), "utf8");
function io(over: Partial<PhoneSaveIO> = {}): { io: PhoneSaveIO; calls: string[] } {
  const calls: string[] = [];
  return {
    calls,
    io: {
      video: async () => { calls.push("video"); return "file:///docs/videos/r1.mp4"; },
      allow: async () => { calls.push("allow"); return true; },
      save: async (uri) => { calls.push(`save ${uri}`); },
      ...over,
    },
  };
}

test("saved: the video is found, the permission is given, then the copy is made, in that order", async () => {
  const t = io();
  assert.deepEqual(await savePhoneVideo(t.io), { kind: "saved" });
  assert.deepEqual(t.calls, ["video", "allow", "save file:///docs/videos/r1.mp4"]);
});

test("a record whose video is gone asks for no permission and saves nothing", async () => {
  const t = io({ video: async () => { t.calls.push("video"); return null; } });
  assert.deepEqual(await savePhoneVideo(t.io), { kind: "no-video" });
  assert.deepEqual(t.calls, ["video"]);
});

test("a refused permission saves nothing", async () => {
  const t = io({ allow: async () => { t.calls.push("allow"); return false; } });
  assert.deepEqual(await savePhoneVideo(t.io), { kind: "denied" });
  assert.deepEqual(t.calls, ["video", "allow"]);
});

test("a failing save, permission or video lookup is a failure with its reason, never a thrown error", async () => {
  const saveFails = await savePhoneVideo(io({ save: async () => { throw new Error("disk full"); } }).io);
  assert.deepEqual(saveFails, { kind: "failed", why: "disk full" });
  const allowFails = await savePhoneVideo(io({ allow: async () => { throw new Error("no module"); } }).io);
  assert.deepEqual(allowFails, { kind: "failed", why: "no module" });
  const videoFails = await savePhoneVideo(io({ video: async () => { throw "odd"; } }).io);
  assert.deepEqual(videoFails, { kind: "failed", why: "odd" });
});

test("each outcome has its own words; only a success is not an error", () => {
  assert.deepEqual(phoneSaveNote({ kind: "saved" }), { text: "휴대폰에 저장했어요", sub: "갤러리에서 볼 수 있어요", tone: "ok" });
  for (const r of [{ kind: "no-video" }, { kind: "denied" }, { kind: "failed", why: "x" }] as const) {
    const n = phoneSaveNote(r);
    assert.equal(n.tone, "error", r.kind);
    assert.ok(n.text && n.sub, r.kind);
  }
  const texts = [{ kind: "saved" }, { kind: "no-video" }, { kind: "denied" }, { kind: "failed", why: "x" }].map((r) => phoneSaveNote(r as Parameters<typeof phoneSaveNote>[0]).text);
  assert.equal(new Set(texts).size, 4, "four different lines");
  assert.match(phoneSaveNote({ kind: "denied" }).text, /허용/);
  // the reason of a failure goes to the log, not onto the screen
  assert.doesNotMatch(JSON.stringify(phoneSaveNote({ kind: "failed", why: "EACCES /data/user/0/secret" })), /EACCES|secret/);
});

test("the menu row is only on the phone, and only for a record whose video is on this phone", () => {
  assert.equal(phoneSaveAvailable({}, "android"), true);
  assert.equal(phoneSaveAvailable({}, "ios"), true);
  assert.equal(phoneSaveAvailable({}, "web"), false, "the web has no gallery");
  assert.equal(phoneSaveAvailable({ restored: true }, "android"), false, "a recipe brought back from another phone has no video here");
  assert.equal(phoneSaveAvailable({ sample: true }, "android"), false);
  assert.equal(phoneSaveAvailable(null, "android"), false);
  assert.equal(phoneSaveAvailable(undefined, "android"), false);
});

test("it uses what is already in the app (expo-media-library, with its permission text) and copies only when the menu row is pressed", () => {
  const pkg = JSON.parse(read("package.json")) as { dependencies: Record<string, string> };
  assert.ok(pkg.dependencies["expo-media-library"], "no new native dependency: expo-media-library was already installed");
  const plugins = (JSON.parse(read("app.json")) as { expo: { plugins: (string | [string, unknown])[] } }).expo.plugins;
  assert.ok(plugins.some((p) => (Array.isArray(p) ? p[0] : p) === "expo-media-library"), "its permission text is already configured");

  const me = read("src/app/(tabs)/me.tsx");
  assert.match(me, /from "expo-media-library\/legacy"/);
  assert.match(me, /requestPermissionsAsync\(true, \["photo"\]\)/, "write-only, the same call as the SNS cards and the 숏폼");
  assert.equal((me.match(/saveToLibraryAsync\(/g) ?? []).length, 1);
  assert.match(me, /휴대폰에 저장/);
  assert.match(me, /onPress=\{\(\) => menu && saveToPhone\(menu\)\}/);

  // the default stays app-only: saving a record keeps the video in the app's folder and nowhere else
  for (const file of ["src/lib/store.ts", "src/lib/state.tsx", "src/app/card.tsx", "src/app/analyze.tsx", "src/app/cook/[key].tsx"]) {
    assert.doesNotMatch(read(file), /expo-media-library|MediaLibrary/, file);
  }
});
