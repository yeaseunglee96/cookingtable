import { test } from "node:test";
import assert from "node:assert/strict";
import { autoReopen, originLine, originOf, reopenable, type KeptDraft } from "../src/lib/origin";
import type { Rec } from "../src/lib/types";

const rec = (p: Partial<Rec> = {}): Rec => ({ id: "r1", dish: "불고기", date: "2026-11-09", duration: 60, train: false, mark: true, mime: "video/mp4",
  steps: [{ label: "단계 1", start: 0, end: 30 }, { label: "단계 2", start: 30, end: 60 }], ...p });

test("origin: sample wins, then read, else manual", () => {
  assert.equal(originOf({ sample: true, read: true }), "sample");
  assert.equal(originOf({ sample: false, read: true }), "read");
  assert.equal(originOf({ sample: false, read: false }), "manual");
});

test("origin line names the source and counts fixed steps", () => {
  assert.equal(originLine(rec({ origin: "read" })), "AI가 영상을 읽고 나눈 단계예요");
  assert.match(originLine(rec({ origin: "manual" })), /^직접 나누는 단계예요/);
  assert.equal(originLine(rec({ origin: "sample" })), "미리 분석해 둔 예시 단계예요");
  const fixed = rec({ origin: "read", steps: [{ label: "양파 볶기", start: 0, end: 30, edited: true }, { label: "단계 2", start: 30, end: 60 }] });
  assert.equal(originLine(fixed), "AI가 영상을 읽고 나눈 단계예요 · 1단계 고침");
  assert.equal(originLine(rec()), ""); // records from before -511
});

test("a kept draft reopens only with steps and its video", () => {
  const k: KeptDraft = { rec: rec(), uri: "file:///v.mp4", at: "2026-11-09T01:00:00Z" };
  assert.equal(reopenable(k, () => true), true);
  assert.equal(reopenable(k, () => false), false);
  assert.equal(reopenable({ ...k, rec: rec({ steps: [] }) }, () => true), false);
  assert.equal(reopenable({ ...k, rec: rec({ sample: true }) }, () => true), false);
  assert.equal(reopenable(null, () => true), false);
});

test("a deferred draft remains recoverable without automatically reopening", () => {
  const kept: KeptDraft = { rec: rec(), uri: "file:///v.mp4", at: "2026-11-09T01:00:00Z", deferred: true };
  assert.equal(reopenable(kept, () => true), true);
  assert.equal(autoReopen(kept), false);
  assert.equal(autoReopen({ ...kept, deferred: false }), true);
});
