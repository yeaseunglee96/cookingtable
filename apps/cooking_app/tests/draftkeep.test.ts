// "새 영상을 시작할까요?": which answer does what (S15P31E109-760, 기존 단계 유지).
import assert from "node:assert/strict";
import { test } from "node:test";
import { afterFollowAnswer, afterReplaceAnswer, alreadySaved, needsReplaceAsk, type DraftState } from "../src/lib/draftkeep";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const steps: DraftState = { draft: {}, unavailable: false, hasVideo: true };
const none: DraftState = { draft: null, unavailable: false, hasVideo: false };
const gone: DraftState = { draft: null, unavailable: true, hasVideo: false };

test("the question is asked only when there are steps worth keeping (not for the sample, not for nothing)", () => {
  assert.equal(needsReplaceAsk(none), false);
  assert.equal(needsReplaceAsk({ draft: { sample: true }, unavailable: false, hasVideo: true }), false);
  assert.equal(needsReplaceAsk(steps), true);
  assert.equal(needsReplaceAsk(gone), true, "a kept draft that cannot be reopened is still not thrown away silently");
});

test("새 영상 시작 goes on and replaces", () => {
  assert.equal(afterReplaceAnswer("confirm", steps), "go");
  assert.equal(afterReplaceAnswer("confirm", gone), "go");
});

test("기존 단계 유지 opens the review of the kept steps", () => {
  assert.equal(afterReplaceAnswer("cancel", steps), "open-review");
});

test("기존 단계 유지 on a draft that cannot be opened says so instead of leaving the person with nothing", () => {
  assert.equal(afterReplaceAnswer("cancel", gone), "cannot-open");
  assert.equal(afterReplaceAnswer("cancel", { draft: {}, unavailable: false, hasVideo: false }), "cannot-open");
  assert.equal(afterReplaceAnswer("cancel", { draft: { sample: true }, unavailable: false, hasVideo: true }), "cannot-open");
});

test("tapping outside, the back key or dragging the sheet down keeps the steps and moves nobody", () => {
  assert.equal(afterReplaceAnswer("dismiss", steps), "stay");
  assert.equal(afterReplaceAnswer("dismiss", gone), "stay");
});

test("따라 찍기: 새 영상으로 시작 replaces, 단계 지키기 drops the recording and opens the steps, closing the sheet keeps recording", () => {
  assert.equal(afterFollowAnswer("confirm", steps), "replace");
  assert.equal(afterFollowAnswer("cancel", steps), "discard-open");
  assert.equal(afterFollowAnswer("cancel", gone), "discard");
  assert.equal(afterFollowAnswer("dismiss", steps), "keep-recording");
});

// ---- S15P31E109-883 (QA 11/16): "작성 중인 단계가 있어요" came up again and again ----
const st = (label: string, start: number, end: number, marks: { confirmed?: boolean; edited?: boolean; wrong?: boolean } = {}) => ({ label, start, end, ...marks });
const first = [st("a", 0, 30), st("b", 30, 100)];

test("a draft that is a copy of a saved record has nothing unsaved to lose: no question", () => {
  const saved = [{ id: "r1", steps: first }];
  assert.equal(alreadySaved({ id: "r1", steps: first }, saved), true, "the same steps");
  const marked = first.map((x) => ({ ...x, confirmed: true, edited: true }));
  assert.equal(alreadySaved({ id: "r1", steps: marked }, [{ id: "r1", steps: marked }]), true, "the same steps with the same marks");
  assert.equal(alreadySaved({ id: "r1", steps: marked.map((x) => ({ ...x, thumb: "p" })) }, [{ id: "r1", steps: marked }]), true, "a photo is no difference");
  assert.equal(needsReplaceAsk({ draft: {}, unavailable: false, hasVideo: true, saved: true }), false);
  assert.equal(needsReplaceAsk({ draft: {}, unavailable: false, hasVideo: true, saved: false }), true);
  assert.equal(needsReplaceAsk({ draft: {}, unavailable: false, hasVideo: true }), true, "unknown = not saved: the question is asked as before");
});

test("a copy of the reading that nobody touched is not unsaved work either, because what the person did is in the saved record", () => {
  const saved = [{ id: "r1", steps: [st("a", 0, 40, { edited: true }), st("b", 40, 100)] }];
  assert.equal(alreadySaved({ id: "r1", steps: first }, saved), true, "the AI's steps as they came, no mark on any step");
});

test("steps the saved record does not have are unsaved work: the question stays", () => {
  const saved = [{ id: "r1", steps: first }];
  assert.equal(alreadySaved({ id: "r1", steps: [st("a", 0, 40, { edited: true }), st("b", 40, 100)] }, saved), false, "a fixed boundary");
  assert.equal(alreadySaved({ id: "r1", steps: [st("a", 0, 30, { confirmed: true }), st("c", 30, 100, { confirmed: true })] }, saved), false, "a new name, confirmed");
  assert.equal(alreadySaved({ id: "r1", steps: [st("a", 0, 30), st("b", 30, 100, { wrong: true })] }, saved), false, "a step marked wrong");
  assert.equal(alreadySaved({ id: "r1", steps: first.map((x) => ({ ...x, confirmed: true })) }, saved), false, "the same steps, but looked at and confirmed since");
});

test("a draft of a record that is not saved, or no draft at all, is not 'already saved'", () => {
  assert.equal(alreadySaved({ id: "r2", steps: first }, [{ id: "r1", steps: first }]), false);
  assert.equal(alreadySaved({ id: "r2", steps: first }, []), false);
  assert.equal(alreadySaved(null, [{ id: "r1", steps: first }]), false);
});

test("the question is still asked for the draft being made, and for one that cannot be reopened", () => {
  assert.equal(needsReplaceAsk({ draft: {}, unavailable: false, hasVideo: true, saved: false }), true);
  assert.equal(needsReplaceAsk({ draft: null, unavailable: true, hasVideo: false, saved: false }), true);
  assert.equal(needsReplaceAsk({ draft: { sample: true }, unavailable: false, hasVideo: true, saved: false }), false);
});

test("lib/state.tsx asks draftkeep with the saved records of the moment the question is asked", () => {
  const state = readFileSync(join(__dirname, "..", "src", "lib", "state.tsx"), "utf8");
  assert.match(state, /const state: DraftState = \{ draft: before, unavailable, hasVideo: !!beforeUri, saved: alreadySaved\(before, ref\.current\.records\) \};/);
  assert.match(state, /import \{ afterReplaceAnswer, alreadySaved, needsReplaceAsk, type DraftState \} from "\.\/draftkeep";/);
});
