import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

// S15P31E109-958: a hook under an early return closes the app when the return starts to happen (saving the card clears the draft on the result screen)
test("the result screen calls no hook after its early return", () => {
  const src = readFileSync(join(__dirname, "../src/app/result.tsx"), "utf8");
  const start = src.indexOf("export default function Result");
  const ret = src.indexOf("if (!draft) return finished.current", start);   // the early return of the screen itself (effects have their own "if (!draft) return;")
  assert.ok(start >= 0 && ret > start, "the screen and its early return are found");
  const end = src.indexOf("\n}\n", ret);   // the end of the screen's function
  const after = src.slice(ret, end < 0 ? undefined : end);
  const hooks = after.match(/\buse[A-Z]\w*(<[^()]*>)?\(/g) ?? [];   // also useRef<number | null>(…)
  assert.deepEqual(hooks, [], "hooks after the early return: " + hooks.join(", "));
});
