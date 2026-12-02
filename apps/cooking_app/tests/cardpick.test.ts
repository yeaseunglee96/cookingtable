// S15P31E109-763 (QA C-12): /card?id=<a record this phone does not have> showed the draft being made.
import assert from "node:assert/strict";
import { test } from "node:test";
import { cardBase } from "../src/lib/cardpick";

type R = { id: string; dish: string };
const saved: R = { id: "1731470000000", dish: "불고기" };
const draft: R = { id: "1731479999999", dish: "청경채 볶음" };

test("the QA case: an id the phone does not have shows no card (the screen says 기록을 찾을 수 없어요), not the draft", () => {
  assert.equal(cardBase("nope123", [saved], draft, null), undefined);
});

test("a saved record opens by its id, also while a draft is being made", () => {
  assert.equal(cardBase(saved.id, [saved], draft, null), saved);
});

test("without an id the card is the draft, as before", () => {
  assert.equal(cardBase(undefined, [saved], draft, null), draft);
});

test("an address naming the draft itself still opens the draft", () => {
  assert.equal(cardBase(draft.id, [saved], draft, null), draft);
});

test("just after saving, a card that came back without its id reopens the record saved on this visit (-390)", () => {
  assert.equal(cardBase(undefined, [saved], null, saved.id), saved);
  assert.equal(cardBase("nope123", [saved], null, saved.id), undefined);   // only without an id, as before
});

test("no draft and no record: nothing to show", () => {
  assert.equal(cardBase(undefined, [], null, null), undefined);
  assert.equal(cardBase("nope123", [], null, null), undefined);
});
