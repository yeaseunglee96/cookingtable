// The bottom tab bar (S15P31E109-760): one line of label under each icon fits at the largest size the phone's setting can give it.
import assert from "node:assert/strict";
import { test } from "node:test";
import { BAR_H, labelWidth, PILL_H, TAB_LABEL, TAB_LABEL_MAX_SCALE, tabWidth } from "../src/lib/tabcore";

test("the longest label (둘러보기, 4 syllables) fits on one line in its tab on phones from 360px, at the largest label size", () => {
  for (const win of [360, 375, 390, 412, 480]) {
    assert.ok(labelWidth(4) <= tabWidth(win) - 8, `${win}px: label ${labelWidth(4)} in a tab of ${tabWidth(win)}`);
  }
});

test("on a 320px phone it can only just fit, which is why the label is allowed to shrink a little instead of wrapping", () => {
  assert.ok(tabWidth(320) < labelWidth(4) + 8);
  assert.ok(labelWidth(4) * 0.85 <= tabWidth(320) - 8, "at the smallest shrink it fits");
});

test("the label is one centred line and the larger-text setting grows it by 10% at most", () => {
  assert.equal(TAB_LABEL.textAlign, "center");
  assert.equal(TAB_LABEL.fontSize, 15);
  assert.ok(TAB_LABEL.lineHeight >= TAB_LABEL.fontSize * TAB_LABEL_MAX_SCALE, "the line is tall enough for the largest size");
  assert.equal(TAB_LABEL_MAX_SCALE, 1.1);
});

test("the pill is as tall as the 찍기 circle, so the two line up, and holds the icon, the gap and the line", () => {
  assert.equal(PILL_H, BAR_H);
  const item = PILL_H - 2 * 5;   // the item's top and bottom margin
  assert.ok(24 + 2 + TAB_LABEL.lineHeight <= item, `${24 + 2 + TAB_LABEL.lineHeight} of ${item}`);
});
