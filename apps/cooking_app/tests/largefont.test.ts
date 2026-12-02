// S15P31E109-874 (C-19): with the phone's larger text (Galaxy A32 at font size 1.7; the app allows up to 1.3x, lib/fontcap) four places
// cut their letters: the explore search box, the step name box, the timeline caption in the fix view and the "지금 장면" row. Input boxes
// had a fixed height, and the right-hand text of a space-between row could not shrink. These look at the source text, the way
// tests/reviewlayout.test.ts does, because the screens need a device to render.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8");
const line = (text: string, needle: string) => {
  const hit = text.split("\n").find((l) => l.includes(needle));
  assert.ok(hit, `not found: ${needle}`);
  return hit;
};

test("the shared input box has a minimum height, not a fixed one", () => {
  const input = line(src("lib", "theme.ts"), "  input: {");
  assert.match(input, /minHeight: 46/);
  assert.doesNotMatch(input, /height:/);
});

test("the explore search box grows with its text instead of filling a fixed box", () => {
  const box = line(src("app", "(tabs)", "explore.tsx"), 'placeholder="요리 이름 찾기"');
  assert.doesNotMatch(box, /height: "100%"/);
  assert.match(box, /minHeight: 44/);
});

test("the step name and dish name boxes have minimum heights", () => {
  const name = line(src("components", "StepEditor.tsx"), "  nameInput: {");
  assert.match(name, /minHeight: 48/);
  assert.doesNotMatch(name, /height:/);
  const dish = line(src("app", "analyze.tsx"), 'placeholder="예: 김치볶음밥"');
  assert.match(dish, /minHeight: 52/);
  assert.doesNotMatch(dish, /height: 52/);
});

test("the right-hand text of the fix view's header rows can shrink and wrap", () => {
  assert.match(line(src("components", "StepEditor.tsx"), "멈춘 곳에서 눌러요"), /flexShrink: 1/);
  const timeline = src("components", "Timeline.tsx");
  const title = timeline.indexOf(">타임라인</Text>");
  assert.ok(title >= 0, "timeline title not found");
  const caption = timeline.slice(title, timeline.indexOf("</Text>", title + 20));
  assert.match(caption, /flexShrink: 1/);
});
