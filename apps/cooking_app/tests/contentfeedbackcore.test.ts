import { test } from "node:test";
import assert from "node:assert/strict";
import { addAnswered, afterTry, answeredKey, body, canAsk, clean, EMPTY, feedbackId, hasAnswered, MAX_ANSWERED, MAX_PENDING, MAX_TRIES, outcomeOf, queued, readAnswered, REASONS, type Answer, type Pending } from "../src/lib/contentfeedbackcore";

const answer = (p: Partial<Answer> = {}): Answer => ({ channel: "video", like: false, reasons: ["cut_wrong"], steps: [1], comment: "", made: {}, ...p });
const pending = (p: Partial<Pending> = {}): Pending => ({ id: "cf-abc-12345678", recId: "r1", at: "2026-11-10T02:00:00.000Z", answer: answer(), tries: 0, ...p });
const steps2 = [{ label: "손질", start: 0, end: 30 }, { label: "볶기", start: 30, end: 60 }];

test("content feedback: asked for the four share tabs, not for the sample or a record without steps", () => {
  assert.equal(canAsk({ steps: steps2 }, "video"), true);
  assert.equal(canAsk({ steps: steps2 }, "cafe"), true);
  assert.equal(canAsk({ steps: steps2 }, "story"), false);
  assert.equal(canAsk({ steps: steps2, sample: true }, "blog"), false);
  assert.equal(canAsk({ steps: [] }, "blog"), false);
});

test("content feedback: every tab has reasons, codes fit the server's format and repeat nowhere within a tab", () => {
  for (const [tab, list] of Object.entries(REASONS)) {
    assert.ok(list.length >= 3, tab);
    assert.equal(new Set(list.map(([c]) => c)).size, list.length, tab);
    for (const [code, label] of list) { assert.match(code, /^[a-z0-9_]{1,40}$/); assert.ok(label.length > 3); }
  }
});

test("content feedback: clean keeps known reasons and steps that exist; 좋아요 carries nothing", () => {
  const c = clean(answer({ reasons: ["cut_wrong", "cut_wrong", "text_wrong", "nope"], steps: [3, 1, 1, -1, 0, 1.5], comment: "  끊겨요  " }), 2);
  assert.deepEqual(c.reasons, ["cut_wrong"], "text_wrong belongs to other tabs");
  assert.deepEqual(c.steps, [0, 1]);
  assert.equal(c.comment, "끊겨요");
  const good = clean(answer({ like: true, comment: "굿" }), 2);
  assert.deepEqual([good.reasons, good.steps, good.comment], [[], [], ""]);
  assert.equal(clean(answer({ comment: "가".repeat(600) }), 2).comment.length, 500);
});

test("content feedback: the body is what the server takes, and can go without step numbers", () => {
  const p = pending({ answer: answer({ reasons: ["cut_wrong", "voice_bad"], steps: [0, 1], comment: "끊겨요", made: { tone: "vlog", voice: "", theme: undefined } }) });
  assert.deepEqual(body(p, { stepRev: 3 }, "0.4.0"), {
    client_feedback_id: "cf-abc-12345678", channel: "video", verdict: "bad", rated_at: "2026-11-10T02:00:00.000Z",
    reasons: ["cut_wrong", "voice_bad"], step_indexes: [0, 1], step_revision: 3, comment: "끊겨요", made_with: { tone: "vlog" }, app_version: "0.4.0",
  });
  const bare = body(p, { stepRev: 3 }, null, false);
  assert.equal("step_indexes" in bare || "step_revision" in bare || "app_version" in bare, false);
  assert.deepEqual(body(pending({ answer: clean(answer({ like: true }), 2) }), {}, null), { client_feedback_id: "cf-abc-12345678", channel: "video", verdict: "good", rated_at: "2026-11-10T02:00:00.000Z" });
});

test("content feedback: the id is fixed when the person answers and fits the server", () => {
  const id = feedbackId(new Date("2026-11-10T02:00:00Z"), "k3j9x0aa");
  assert.match(id, /^[A-Za-z0-9_.:-]{8,64}$/);
  assert.equal(id, feedbackId(new Date("2026-11-10T02:00:00Z"), "k3j9x0aa"));
});

test("content feedback: what happens after a try", () => {
  assert.deepEqual([0, 404, 422, 400, 403, 401, 409, 429, 503].map(outcomeOf), ["wait", "wait", "nosteps", "drop", "drop", "retry", "retry", "retry", "retry"]);
  const now = new Date("2026-11-10T03:00:00Z");
  let s = queued(EMPTY, pending());
  assert.equal(afterTry(s, "cf-abc-12345678", "wait", now).pending[0].tries, 0, "waiting is not a failed try");
  assert.equal(afterTry(s, "cf-abc-12345678", "retry", now).pending[0].tries, 1);
  for (const o of ["sent", "drop", "nosteps"] as const) assert.equal(afterTry(s, "cf-abc-12345678", o, now).pending.length, 0, o);
  s = { pending: [pending({ tries: MAX_TRIES - 1 })] };
  assert.equal(afterTry(s, "cf-abc-12345678", "retry", now).pending.length, 0, "gives up after too many refusals");
  assert.equal(afterTry(queued(EMPTY, pending()), "cf-abc-12345678", "wait", new Date("2026-11-25T03:00:00Z")).pending.length, 0, "an answer two weeks old is let go");
  assert.equal(afterTry(queued(EMPTY, pending()), "other", "sent", now).pending.length, 1, "other answers are untouched");
});

test("content feedback: the queue keeps the newest answers and one row per id", () => {
  let s = EMPTY;
  for (let i = 0; i < MAX_PENDING + 5; i++) s = queued(s, pending({ id: `cf-abc-${String(i).padStart(8, "0")}` }));
  assert.equal(s.pending.length, MAX_PENDING);
  assert.equal(s.pending[0].id, "cf-abc-00000005");
  assert.equal(queued(s, pending({ id: "cf-abc-00000010" })).pending.length, MAX_PENDING, "the same id again replaces, not adds");
});

// S15P31E109-886: 평가한 글이 계속 보이고, 같은 글을 또 평가할 수 있었다 -> a tab of a record is answered once and the question is gone
test("content feedback: a tab of a record is answered once; other tabs and other records are other content", () => {
  let kept: string[] = [];
  assert.equal(answeredKey("r1", "blog"), "r1|blog");
  assert.equal(hasAnswered(kept, "r1", "blog"), false, "nothing answered yet: the row shows");
  kept = addAnswered(kept, "r1", "blog");
  assert.equal(hasAnswered(kept, "r1", "blog"), true, "answered: the row is gone and stays gone");
  assert.equal(hasAnswered(kept, "r1", "cafe"), false, "the cafe post of the same record is other content");
  assert.equal(hasAnswered(kept, "r1", "video"), false);
  assert.equal(hasAnswered(kept, "r2", "blog"), false, "the blog post of another record is other content");
  assert.deepEqual(addAnswered(kept, "r1", "blog"), kept, "answering the same tab again adds nothing");
  assert.deepEqual(addAnswered(kept, "r1", "cafe"), ["r1|blog", "r1|cafe"]);
});

test("content feedback: the answered list keeps the newest records and reads back safely", () => {
  let kept: string[] = [];
  for (let i = 0; i < MAX_ANSWERED + 5; i++) kept = addAnswered(kept, `rec${i}`, "video");
  assert.equal(kept.length, MAX_ANSWERED);
  assert.equal(kept[0], "rec5|video", "the oldest go first");
  assert.equal(hasAnswered(kept, `rec${MAX_ANSWERED + 4}`, "video"), true, "the newest is kept");
  // a damaged or foreign stored value never breaks the screen: only keys of the form "<record id>|<tab>" are read
  assert.deepEqual(readAnswered(["r1|blog", 5, null, "x|tiktok", "r2|video", {}]), ["r1|blog", "r2|video"]);
  assert.deepEqual([readAnswered(null), readAnswered("r1|blog"), readAnswered({ a: 1 }), readAnswered(undefined)], [[], [], [], []]);
  assert.deepEqual(readAnswered(JSON.parse(JSON.stringify(addAnswered([], "r9", "sns")))), ["r9|sns"], "what is stored comes back as it was");
});

test("content feedback: answering is not undone by a send, which only edits the waiting queue", () => {
  // the answered list is its own stored value: queued/afterTry return a queue and never carry or drop it
  const kept = addAnswered([], "r1", "video");
  const queue = queued(EMPTY, pending({ recId: "r1" }));
  assert.deepEqual(Object.keys(queue), ["pending"]);
  assert.deepEqual(Object.keys(afterTry(queue, "cf-abc-12345678", "sent", new Date("2026-11-10T03:00:00Z"))), ["pending"]);
  assert.equal(hasAnswered(kept, "r1", "video"), true, "a sent answer leaves the queue, the tab stays answered");
});
