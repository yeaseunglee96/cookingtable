import { test } from "node:test";
import assert from "node:assert/strict";
import { draftBody, firstSteps, ratingBody, ratingStamp, stepSourceOf } from "../src/lib/readtrail";
import type { Rec } from "../src/lib/types";

const rec = (p: Partial<Rec> = {}): Rec => ({ id: "rmw8abc", dish: "불고기", date: "2026-11-09", duration: 60, train: false, mark: true, mime: "video/mp4",
  steps: [{ label: "양파 볶기", start: 0, end: 30, edited: true }, { label: "고기 넣기", start: 30, end: 60 }], ...p });
const RID = "3f1c2a4e-1111-4222-8333-444455556666";

test("step source: read_id from a reading, otherwise manual / sample / old placeholder", () => {
  assert.deepEqual(stepSourceOf({ readId: RID, origin: "read" }), { analyzer: "read", read_id: RID, request_id: null, artifact_id: null });
  assert.equal(stepSourceOf({ origin: "manual" }).analyzer, "manual");
  assert.equal(stepSourceOf({ origin: "sample" }).analyzer, "sample");
  assert.equal(stepSourceOf({}).analyzer, "app-placeholder");
  assert.equal("read_id" in stepSourceOf({}), false);
  // the draft could not be registered (failed reading, server without -526): send without read_id
  assert.deepEqual(stepSourceOf({ readId: RID, origin: "read" }, true), { analyzer: "manual", request_id: null, artifact_id: null });
});

test("draft body: the steps first shown, in seconds, with the post-processing version", () => {
  const r = rec({ readId: RID, firstSteps: firstSteps([{ label: "팬에 기름 두르기", start: 0, end: 42, key: 7 }]), postVer: "readsteps@2026-11-09", made: "2026-11-09T06:30:00.000Z" });
  assert.deepEqual(draftBody(r), { steps: [{ label: "팬에 기름 두르기", start_s: 0, end_s: 42 }], postprocess_version: "readsteps@2026-11-09", record_id: "rmw8abc", shown_at: "2026-11-09T06:30:00.000Z" });
});

test("rating body: read_id when read, the first-shown draft otherwise", () => {
  const now = new Date("2026-11-09T07:00:00Z");
  const a = ratingBody(rec({ readId: RID, stepRev: 2 }), { score: 1, scale: 2, reasons: ["missing_step", "Bad Code!"] }, "0.4.0", now, "n1");
  assert.equal(a.read_id, RID);
  assert.equal("draft_steps" in a, false);
  assert.deepEqual(a.reasons, ["missing_step"]);
  assert.equal(a.rated_revision, 2);
  assert.match(a.client_rating_id, /^[A-Za-z0-9_.:-]{8,64}$/);
  const b = ratingBody(rec({ origin: "manual", firstSteps: [{ label: "단계 1", start: 0, end: 60 }] }), { score: 2, scale: 2 }, null, now, "n2");
  assert.deepEqual(b.draft_steps, [{ label: "단계 1", start_s: 0, end_s: 60 }]);
  assert.equal(b.analyzer, "manual");
  assert.equal("read_id" in b, false);
  assert.equal("rated_revision" in b, false);
  // two ratings of the same record are two rows
  assert.notEqual(ratingBody(rec(), { score: 2, scale: 2 }, null, now, "x1").client_rating_id, ratingBody(rec(), { score: 2, scale: 2 }, null, now, "x2").client_rating_id);
});

test("a retry with the same stamp is the same rating; a new answer is a new one", () => {
  const st = ratingStamp(new Date("2026-11-09T08:00:00Z"));
  const a = ratingBody(rec(), { score: 1, scale: 2 }, null, st.at, st.nonce);
  const again = ratingBody(rec(), { score: 1, scale: 2 }, null, st.at, st.nonce);
  assert.equal(a.client_rating_id, again.client_rating_id);
  assert.equal(a.rated_at, again.rated_at);
  const next = ratingStamp(new Date("2026-11-09T08:00:00Z"));
  assert.notEqual(ratingBody(rec(), { score: 1, scale: 2 }, null, next.at, next.nonce).client_rating_id, a.client_rating_id);
});
