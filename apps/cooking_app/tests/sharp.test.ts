import assert from "node:assert/strict";
import { test } from "node:test";
import { laplacianVariance } from "../src/lib/sharp";

// w x h RGBA picture from a grey value per pixel
const pic = (w: number, h: number, f: (x: number, y: number) => number) => {
  const data: number[] = [];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const v = f(x, y); data.push(v, v, v, 255); }
  return { data, width: w, height: h };
};

test("a crisp checkerboard scores far higher than a smooth ramp", () => {
  const crisp = laplacianVariance(pic(16, 16, (x, y) => ((x + y) % 2 ? 255 : 0)));
  const soft = laplacianVariance(pic(16, 16, (x) => x * 16));
  assert.ok(crisp > soft * 10);
});

test("a flat picture has no detail", () => {
  assert.equal(laplacianVariance(pic(8, 8, () => 128)), 0);
});
