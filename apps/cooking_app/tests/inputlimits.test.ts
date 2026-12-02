// S15P31E109-883 (QA 11/16): the step name box took any length, and the boxes that wrap had no height limit, so one long text pushed the screen down.
// These look at the source text, the way tests/largefont.test.ts does, because the screens need a device to render. Every box a person types a
// name, a recipe line or a note into has a length limit, and a box that wraps (multiline) also has a height limit.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { BOX_MAX_HEIGHT, STEP_NAME_MAX } from "../src/lib/inputlimits";
import { QUESTIONS } from "../src/lib/recipeqs";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
// every <TextInput ... /> of a file, as text (they are all self-closing)
const inputs = (text: string) => [...text.matchAll(/<TextInput\b[\s\S]*?\/>/g)].map((m) => m[0]);

const FILES: [string, string[]][] = [
  ["the step fix view", ["components", "StepEditor.tsx"]],
  ["the dish name (분석)", ["app", "analyze.tsx"]],
  ["the recipe info (카드 질문 카드, 0.4.17)", ["components", "RecipeQuestions.tsx"]],
  ["the dish name (이름 바꾸기)", ["components", "RenameSheet.tsx"]],
  ["the dish name (영상 보내기)", ["app", "send.tsx"]],
  ["the repeat request (결과)", ["app", "result.tsx"]],
  ["the review comment", ["components", "ReviewFeedback.tsx"]],
  ["the content feedback", ["components", "ContentFeedback.tsx"]],
];

test("every box in the step and recipe screens has a length limit", () => {
  let seen = 0;
  for (const [what, path] of FILES) {
    const found = inputs(src(...path));
    assert.ok(found.length > 0, `${what}: no TextInput found (the test is out of date)`);
    for (const box of found) { seen++; assert.match(box, /maxLength=\{/, `${what}: a box without maxLength: ${box.slice(0, 90)}`); }
  }
  // 0.4.17: the recipe card's five boxes became one question box (RecipeQuestions.tsx), so 8 boxes in all
  assert.ok(seen >= 8, `looked at ${seen} boxes`);
});

test("a box that wraps stops growing at a maximum height", () => {
  let wraps = 0;
  for (const [what, path] of FILES) {
    for (const box of inputs(src(...path))) {
      if (!/\bmultiline\b/.test(box)) continue;
      wraps++;
      assert.match(box, /maxHeight: BOX_MAX_HEIGHT/, `${what}: a multiline box without a height limit: ${box.slice(0, 90)}`);
    }
  }
  assert.ok(wraps >= 3, `the three boxes that wrap (${wraps})`);
});

test("the step name is at most 40 characters and its box is a single line that cannot grow tall", () => {
  assert.equal(STEP_NAME_MAX, 40);
  const editor = src("components", "StepEditor.tsx");
  assert.match(editor, /<TextInput key=\{i\} [^\n]*maxLength=\{STEP_NAME_MAX\}/);
  const name = editor.split("\n").find((l) => l.includes("  nameInput: {"))!;
  assert.match(name, /minHeight: 48, maxHeight: 72/, "the 874 minimum stays (large text), and the box has a ceiling");
  assert.ok(BOX_MAX_HEIGHT >= 100 && BOX_MAX_HEIGHT <= 200, "a few lines, not the whole screen");
});

test("the recipe info keeps the limits it had: ingredients 300, one line 60, tip 120, dish name 30", () => {
  // 0.4.17: the five boxes of the card became one question at a time (RecipeQuestions.tsx); each question's box takes its limit from lib/recipeqs.ts
  const box = inputs(src("components", "RecipeQuestions.tsx"));
  assert.equal(box.length, 1);
  assert.match(box[0], /maxLength=\{q\.max\}/);
  const max = (k: string) => QUESTIONS.find((q) => q.key === k)!.max;
  assert.equal(max("ingr"), 300);
  assert.equal(max("note"), 60);
  assert.equal(max("tip"), 120);
  assert.match(inputs(src("app", "analyze.tsx"))[0], /maxLength=\{30\}/);
  assert.match(src("components", "RenameSheet.tsx"), /export const DISH_MAX = 30;/);
});
