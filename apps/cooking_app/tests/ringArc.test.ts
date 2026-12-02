import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { MIN_DASH, arcDash, arcOffset, arcOffsetRange, ringGeometry, visibleStartDeg } from "../src/lib/ringArc";

// S15P31E109-843: the big progress ring (StageRing, 200px box, 14px line) must start exactly at 12 o'clock.
const g = ringGeometry(200, 14);
const near = (a: number, b: number, eps = 1e-9) => assert.ok(Math.abs(a - b) < eps, `${a} != ${b}`);

test("보이는 시작점은 정확히 12시다 (둥근 끝 포함)", () => {
  near(visibleStartDeg(g), 0);
  // the dash itself starts a little after 12 (about 4.3 degrees for a 93px radius) so its round end reaches 12
  assert.ok(g.startDeg > -90 && g.startDeg < -85, String(g.startDeg));
  for (const [size, stroke] of [[120, 10], [200, 14], [320, 20]]) near(visibleStartDeg(ringGeometry(size, stroke)), 0);
});

test("채운 비율만큼 12시부터 시계 방향으로 보인다", () => {
  // visible length = dash + one round end at each side
  for (const f of [0.1, 0.25, 0.5, 0.9]) near(arcDash(g, f) + 2 * g.cap, g.len * f, 1e-6);
  assert.equal(arcDash(g, 0), 0);                    // nothing yet: no arc anywhere
  assert.equal(arcDash(g, 0.01), MIN_DASH);          // a small number: a dot at 12 (a dash of 0 draws nothing on Android)
  assert.equal(arcDash(g, 1), g.len);                // full: one closed ring, no notch where the round ends would meet
  assert.equal(arcOffset(g, 1), 0);
});

test("범위 밖 값과 숫자가 아닌 값은 0~1로 자른다", () => {
  assert.equal(arcDash(g, -1), 0);
  assert.equal(arcDash(g, Number.NaN), 0);
  assert.equal(arcDash(g, 2), arcDash(g, 1));
});

test("움직이는 원의 보간은 arcOffset과 같다", () => {
  const { inputRange, outputRange } = arcOffsetRange(g);
  assert.ok(inputRange.every((x, i) => i === 0 || x > inputRange[i - 1]), "input range goes up");
  const lerp = (v: number) => {
    const i = inputRange.findIndex((x, k) => k > 0 && v <= x);
    const a = inputRange[i - 1], b = inputRange[i];
    return outputRange[i - 1] + ((v - a) / (b - a)) * (outputRange[i] - outputRange[i - 1]);
  };
  for (const v of [0.01, 0.05, 0.25, 0.5, 0.9, 0.999]) near(lerp(v), arcOffset(g, v), 1e-6);
  near(outputRange[0], arcOffset(g, 0)); near(outputRange[outputRange.length - 1], arcOffset(g, 1));
});

test("원은 돌지 않고, 숫자가 없을 때도 같은 계산(12시 시작)으로 채운다", () => {
  const src = readFileSync(new URL("../src/components/StageRing.tsx", import.meta.url), "utf8");
  assert.ok(!/rotate:\s*(turning|spin|rotate)/.test(src), "no turning wrapper around the ring");
  assert.ok(!/useNativeDriver:\s*true/.test(src), "dash props are not native-driven");
  assert.ok(src.includes("ringGeometry(size, STROKE)") && src.includes("rotate(${g.startDeg}") && src.includes("arcOffsetRange(g)"),
    "the arc uses the 12 o'clock geometry and interpolation");
});
