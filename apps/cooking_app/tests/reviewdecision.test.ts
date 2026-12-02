import { strict as assert } from "node:assert";
import { test } from "node:test";
import { checkedEveryStep, sourceRecovery } from "../src/lib/reviewdecision";
import { editStep, moveBoundary } from "../src/lib/domain";

test("only a nonempty list of explicitly confirmed, non-wrong steps is fully checked", () => {
  assert.equal(checkedEveryStep([]), false);
  assert.equal(checkedEveryStep([{ confirmed: true }, {}]), false);
  assert.equal(checkedEveryStep([{ confirmed: true }, { confirmed: true, wrong: true }]), false);
  assert.equal(checkedEveryStep([{ confirmed: true }, { confirmed: true }]), true);
});

test("native recovery waits for a known prior source and rejects different bytes", () => {
  const prior = { sha256: "abc", size: 10 };
  assert.equal(sourceRecovery(prior, undefined, true), "wait");
  assert.equal(sourceRecovery(prior, { sha256: "abc", size: 10 }, true), "allow");
  assert.equal(sourceRecovery(prior, { sha256: "abc", size: 11 }, true), "conflict");
  assert.equal(sourceRecovery(prior, { sha256: "def", size: 10 }, true), "conflict");
  assert.equal(sourceRecovery({}, undefined, true), "allow");
  assert.equal(sourceRecovery(prior, undefined, false), "allow");
});

test("editing a confirmed boundary requires the affected steps to be checked again", () => {
  const steps = [{ label: "앞", start: 0, end: 10, confirmed: true }, { label: "뒤", start: 10, end: 20, confirmed: true }];
  assert.equal(checkedEveryStep(moveBoundary(steps, 1, 11)), false);
  assert.equal(checkedEveryStep(editStep(steps, "split", 0)), false);
  assert.equal(checkedEveryStep(editStep(steps, "merge", 0)), false);
});
