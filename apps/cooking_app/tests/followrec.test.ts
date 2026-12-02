// 따라 찍기로 만든 기록 (S15P31E109-891): the card a record followed, the line it shows, and the three ways out of a recording.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import {
  FOLLOWED_LABEL, FOLLOWED_MAP_MAX, FOLLOW_DISH_MAX, FOLLOW_EXIT_ASK, FOLLOW_KEY_MAX,
  followedFrom, followExitPick, followLine, followParams, parseFollowed, parseFollowedMap, putFollowed, stampFollowed, type FollowedMap,
} from "../src/lib/followrec";
import type { Rec } from "../src/lib/types";

const read = (p: string) => fs.readFileSync(path.resolve(p), "utf8");
const rec = (p: Partial<Rec> = {}): Rec => ({ id: "r1", dish: "불고기", date: "2026-11-16", duration: 60, train: false, mark: true, mime: "video/mp4",
  steps: [{ label: "단계 1", start: 0, end: 60 }], ...p });

test("a record that followed a card says '따라 한 요리 · <원본 요리 이름>'; one that did not says nothing", () => {
  assert.equal(followLine({ followedFrom: { key: "feed-1", dish: "김치볶음밥" } }), "따라 한 요리 · 김치볶음밥");
  assert.equal(FOLLOWED_LABEL, "따라 한 요리");
  assert.equal(followLine({}), "");
  assert.equal(followLine({ followedFrom: null }), "");
  assert.equal(followLine({ followedFrom: { key: "k", dish: "" } }), "", "no name, nothing to say");
  assert.equal(followLine(rec()), "", "a record from before -891");
});

test("the followed card is kept as its key and its name, trimmed; a card without either is no link", () => {
  assert.deepEqual(followedFrom({ key: " feed-1 ", dish: " 불고기 " }), { key: "feed-1", dish: "불고기" });
  assert.equal(followedFrom({ key: "feed-1", dish: "" }), undefined);
  assert.equal(followedFrom({ key: "", dish: "불고기" }), undefined);
  assert.equal(followedFrom({ key: "feed-1", dish: "   " }), undefined);
  assert.equal(followedFrom({ key: 5, dish: {} }), undefined, "not text");
  assert.equal(followedFrom(undefined), undefined);
  assert.equal(followedFrom(null), undefined);
  // a card passed whole (the cook screen has the Card) gives only its key and name
  assert.deepEqual(followedFrom({ key: "r9", dish: "라면", steps: [1, 2] } as { key: string; dish: string }), { key: "r9", dish: "라면" });
  // what comes in through a link is cut, not trusted
  const long = followedFrom({ key: "k".repeat(500), dish: "가".repeat(500) })!;
  assert.equal(long.key.length, FOLLOW_KEY_MAX);
  assert.equal(long.dish.length, FOLLOW_DISH_MAX);
});

test("the card travels from the cook screen to the analyze screen as route parameters, and back", () => {
  const f = followedFrom({ key: "r1abc", dish: "된장찌개" });
  assert.deepEqual(followParams(f), { fromKey: "r1abc", fromDish: "된장찌개" });
  assert.deepEqual(followParams(undefined), {}, "no parameters for a take that followed nothing");
  const p = followParams(f);
  assert.deepEqual(parseFollowed(p.fromKey, p.fromDish), f);
  assert.deepEqual(parseFollowed(["r1abc"], ["된장찌개"]), f, "expo-router may give a list");
  assert.equal(parseFollowed(undefined, "된장찌개"), undefined);
  assert.equal(parseFollowed("r1abc", undefined), undefined);
  assert.equal(parseFollowed("r1abc", ""), undefined);
});

test("kept by record id until the record is saved: unreadable storage starts again, bad entries are dropped, the newest few stay", () => {
  assert.deepEqual(parseFollowedMap(null), {});
  assert.deepEqual(parseFollowedMap(""), {});
  assert.deepEqual(parseFollowedMap("not json"), {});
  assert.deepEqual(parseFollowedMap("[]"), {});
  assert.deepEqual(
    parseFollowedMap(JSON.stringify({ a: { key: "k1", dish: "불고기" }, b: { key: "k2" }, c: "x", d: null, e: { key: "k5", dish: "라면" } })),
    { a: { key: "k1", dish: "불고기" }, e: { key: "k5", dish: "라면" } });

  const f1 = { key: "k1", dish: "불고기" }, f2 = { key: "k2", dish: "라면" };
  const m1 = putFollowed({}, "r1", f1);
  const m2 = putFollowed(m1, "r2", f2);
  assert.deepEqual(m2, { r1: f1, r2: f2 });
  assert.deepEqual(m1, { r1: f1 }, "the map it was given is not changed");
  const m3 = putFollowed(m2, "r1", f2);   // the same record again: replaced, and now the newest
  assert.deepEqual(Object.keys(m3), ["r2", "r1"]);
  assert.deepEqual(m3.r1, f2);

  let big: FollowedMap = {};
  for (let i = 0; i < FOLLOWED_MAP_MAX + 10; i++) big = putFollowed(big, `r${i}`, f1);
  assert.equal(Object.keys(big).length, FOLLOWED_MAP_MAX);
  assert.ok(!("r0" in big), "the oldest go first");
  assert.ok(`r${FOLLOWED_MAP_MAX + 9}` in big);
  assert.deepEqual(parseFollowedMap(JSON.stringify(big)), big, "what is written can be read back");
});

test("a record gets the card its recording followed, unless it has its own", () => {
  const f = { key: "k1", dish: "불고기" };
  assert.deepEqual(stampFollowed(rec(), f).followedFrom, f);
  const own = { key: "k9", dish: "라면" };
  assert.deepEqual(stampFollowed(rec({ followedFrom: own }), f).followedFrom, own);
  const plain = rec();
  assert.equal(stampFollowed(plain, undefined), plain, "nothing to add: the same record");
  assert.equal("followedFrom" in plain, false);
  // the rest of the record is untouched
  assert.deepEqual({ ...stampFollowed(plain, f), followedFrom: undefined }, { ...plain, followedFrom: undefined });
});

test("leaving while the camera records offers 저장하고 단계 나누기, 버리기 and 계속 찍기: the first is the main button, the second is drawn as the dangerous one", () => {
  assert.equal(FOLLOW_EXIT_ASK.confirm, "저장하고 단계 나누기");
  assert.equal(FOLLOW_EXIT_ASK.extra, "버리기");
  assert.equal(FOLLOW_EXIT_ASK.cancel, "계속 찍기");
  assert.equal(FOLLOW_EXIT_ASK.tone, "brand");
  assert.equal(FOLLOW_EXIT_ASK.extraTone, "danger");
  assert.equal(new Set([FOLLOW_EXIT_ASK.confirm, FOLLOW_EXIT_ASK.extra, FOLLOW_EXIT_ASK.cancel]).size, 3);
});

test("each button does its own thing, and closing the question any other way goes on recording", () => {
  assert.equal(followExitPick("confirm"), "save");
  assert.equal(followExitPick("extra"), "discard");
  assert.equal(followExitPick("cancel"), "continue");
  assert.equal(followExitPick("dismiss"), "continue");   // outside the sheet, the back key, a drag down
});

test("the screens use them: cook asks the three-way question and saves like 완성, analyze and the status screen keep the card, the lists show it", () => {
  const cook = read("src/app/cook/[key].tsx");
  assert.match(cook, /choose\(FOLLOW_EXIT_ASK\)/);
  assert.match(cook, /followExitPick\(/);
  assert.match(cook, /if \(pick === "save"\) return done\(\)/, "saving is the same function as 완성");
  assert.doesNotMatch(cook, /따라 찍은 영상을 버릴까요|confirm: "버리고 나가기"/, "the two-way question is gone");
  assert.match(cook, /\.\.\.followParams\(followedFrom\(c\)\)/, "the analyze screen is opened with the card it followed");

  const analyze = read("src/app/analyze.tsx");
  assert.match(analyze, /parseFollowed\(fromKey, fromDish\)/);
  assert.match(analyze, /bindFollowed\(id, followed\)/, "kept by record id for the status screen");
  assert.match(analyze, /\.\.\.\(followed \? \{ followedFrom: followed \} : \{\}\)/, "the draft carries it");
  assert.equal((analyze.match(/\.\.\.followParams\(followed\)/g) ?? []).length, 2, "the login round trip and the job parameters carry it");

  const status = read("src/app/analysis-status.tsx");
  assert.match(status, /followedOfRecord\(pointer\.recordId\)/);
  assert.match(status, /stampFollowed\(/);

  for (const file of ["src/app/card.tsx", "src/app/(tabs)/index.tsx", "src/app/(tabs)/me.tsx"]) assert.match(read(file), /followLine\(/, file);
});

test("it stays on this phone: nothing that is sent to the team server mentions it", () => {
  for (const file of ["src/lib/appsvc.ts", "src/lib/upload.ts", "src/lib/sendOriginal.ts", "src/lib/consentHttp.ts", "src/lib/delivery.ts"]) {
    assert.doesNotMatch(read(file), /followedFrom|fromKey|fromDish/, file);
  }
});
