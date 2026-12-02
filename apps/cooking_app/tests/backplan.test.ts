// What the Android back key does on the screens with something to protect (S15P31E109-760).
import assert from "node:assert/strict";
import { test } from "node:test";
import { applyAnalysis, askWelcome, backOnAnalyze, backOnCapture, backOnFollow, backOnResult, cardBack, mayTakeEnd, noticeKey, openWelcome, recentKeys } from "../src/lib/backplan";

test("result screen: back closes the fix view first, then leaves", () => {
  assert.equal(backOnResult({ editing: true }), "close-edit");
  assert.equal(backOnResult({ editing: false }), "leave");
});

test("a running analysis, a camera recording and a 따라 찍기 recording ask before back; otherwise back just leaves", () => {
  assert.equal(backOnAnalyze({ running: true }), "go-home-keep-running");
  assert.equal(backOnAnalyze({ running: false }), "leave");
  assert.equal(backOnCapture({ recording: true }), "ask-end-recording");
  assert.equal(backOnCapture({ recording: false }), "leave");
  assert.equal(backOnFollow({ recording: true }), "ask-discard-follow");
  assert.equal(backOnFollow({ recording: false }), "leave");
});

test("-773: with a step picked to look at (한 단계씩 확인하기), back first goes back to the overview; the fix view still closes first", () => {
  assert.equal(backOnResult({ editing: false, looking: true }), "close-look");
  assert.equal(backOnResult({ editing: true, looking: true }), "close-edit");
  assert.equal(backOnResult({ editing: false, looking: false }), "leave");
});

test("-772 (QA C-15): a camera recording not split yet asks before back; a gallery video or the sample leaves; a running split asks to stop", () => {
  assert.equal(backOnAnalyze({ running: false, freshRecording: true }), "ask-discard-recording");
  assert.equal(backOnAnalyze({ running: false, freshRecording: false }), "leave");
  assert.equal(backOnAnalyze({ running: true, freshRecording: true }), "go-home-keep-running");
});

test("card screen: a card saved from a draft goes home in one step, a card from a list goes back, a card with nothing behind it goes to 기록장", () => {
  assert.equal(cardBack({ justSaved: true, canGoBack: true }), "home");
  assert.equal(cardBack({ justSaved: true, canGoBack: false }), "home");
  assert.equal(cardBack({ justSaved: false, canGoBack: true }), "back");
  assert.equal(cardBack({ justSaved: false, canGoBack: false }), "records");
});

test("a finished analysis is used only when its screen is still there and it was not stopped", () => {
  assert.equal(applyAnalysis({ gone: false, cancelled: false }), true);
  assert.equal(applyAnalysis({ gone: true, cancelled: false }), false);
  assert.equal(applyAnalysis({ gone: false, cancelled: true }), false);
});

// S15P31E109-888 (QA 11/16: "갑자기 다른 화면으로 이동"): the moves the app makes on its own are once, and only while the screen they were meant for is in front
// (the first -888 test, "the kept draft is reopened once, and only while home is what the person sees", went with the automatic reopen itself: S15P31E109-891,
// tests/tabback.test.ts checks that nothing opens 결과 확인 by itself at start any more)
test("-888: one notification tap is one screen: the same response delivered twice is handled once, a later tap is another", () => {
  let t = 0;
  const first = recentKeys(5000, () => t);
  const tap = { actionIdentifier: "expo.modules.notifications.actions.DEFAULT", notification: { date: 1700000000, request: { identifier: "n1" } } };
  assert.equal(noticeKey(tap), "n1|expo.modules.notifications.actions.DEFAULT|1700000000");
  assert.equal(first(noticeKey(tap)), true, "the listener");
  t = 40;
  assert.equal(first(noticeKey(tap)), false, "the 'last response' asked at start is the same tap");
  assert.equal(first(noticeKey({ ...tap, notification: { ...tap.notification, request: { identifier: "n2" } } })), true, "another notice is another tap");
  t = 6000;
  assert.equal(first(noticeKey(tap)), true, "the same notice tapped again later is a new tap");
  assert.equal(noticeKey({}), "||", "a response with nothing in it still has a key");
});

test("-888: the welcome pages are asked about once per run, with the records loaded and none of them there, and opened only while home is in front", () => {
  assert.equal(askWelcome({ ready: true, hasRecords: false, asked: false }), true);
  assert.equal(askWelcome({ ready: false, hasRecords: false, asked: false }), false, "records still being read");
  assert.equal(askWelcome({ ready: true, hasRecords: true, asked: false }), false, "people who have records skip the welcome pages");
  assert.equal(askWelcome({ ready: true, hasRecords: false, asked: true }), false, "once per run");
  assert.equal(openWelcome({ onboarded: false, focused: true }), true);
  assert.equal(openWelcome({ onboarded: false, focused: false }), false, "the answer came late and the person is already in the camera");
  assert.equal(openWelcome({ onboarded: true, focused: true }), false);
});

test("-888: the end of a split is taken by the analyze screen that is in front, once for each run", () => {
  assert.equal(mayTakeEnd({ focused: true, takenId: null, jobId: "r1" }), true);
  assert.equal(mayTakeEnd({ focused: false, takenId: null, jobId: "r1" }), false, "a screen under another one leaves it to the screen in front");
  assert.equal(mayTakeEnd({ focused: true, takenId: "r1", jobId: "r1" }), false, "already taken");
  assert.equal(mayTakeEnd({ focused: true, takenId: "r1", jobId: "r2" }), true, "the next run is another end");
});
