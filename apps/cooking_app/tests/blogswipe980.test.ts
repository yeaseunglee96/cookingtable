import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

// S15P31E109-980 (S22, 0.4.14): swiping the blog styles closed the app. The ten layouts are components (React Compiler gives each a
// memo-cache hook); calling one as a plain function puts its hooks in BlogDesignView, so a swipe to another layout broke the hook list.
test("BlogDesignView renders the layout as a component, never calls it", () => {
  const src = readFileSync(join(__dirname, "../src/components/BlogDesigns.tsx"), "utf8");
  const view = src.slice(src.indexOf("export function BlogDesignView"));
  assert.ok(view.length > 0, "BlogDesignView is found");
  assert.doesNotMatch(view.slice(0, 1500), /\bLayout\(/, "Layout(...) is called as a function");
  assert.match(view.slice(0, 1500), /<Layout\b/, "Layout is rendered as <Layout />");
});
