import assert from "node:assert/strict";
import { test } from "node:test";
import { cardAt, offsetOf, sidePad } from "../src/lib/swipepick";

// S15P31E109-977: a swipe that stops anywhere picks the card nearest the middle
test("the card nearest where the row stopped is picked", () => {
  assert.equal(cardAt(0, 162, 8), 0);
  assert.equal(cardAt(80, 162, 8), 0);
  assert.equal(cardAt(82, 162, 8), 1);
  assert.equal(cardAt(162 * 3, 162, 8), 3);
});

test("an overscroll stays on the first or the last card", () => {
  assert.equal(cardAt(-40, 162, 8), 0);
  assert.equal(cardAt(162 * 20, 162, 8), 7);
  assert.equal(cardAt(100, 0, 8), 0);
});

test("offsets and padding put a card in the middle", () => {
  assert.equal(offsetOf(3, 162), 486);
  assert.equal(cardAt(offsetOf(5, 162), 162, 8), 5);
  assert.equal(sidePad(360, 150), 105);
  assert.equal(sidePad(100, 150), 0);
});
