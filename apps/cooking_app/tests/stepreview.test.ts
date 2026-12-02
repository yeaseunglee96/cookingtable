// Pure logic of the step review screen (S15P31E109-743): next unconfirmed step, the −1 s … +1 s step edge buttons, the bottom bar.
import assert from "node:assert/strict";
import { test } from "node:test";
import { fixes } from "../src/lib/domain";
import { barPlan, canNudge, clock, confirmAll, confirmStep, deleteNote, edgeTime, fixedText, hasLooked, lengthText, NUDGES, nextUnconfirmed, nudgeEdge, nudgeShort, nudgeText, rangeText, WHAT } from "../src/lib/stepreview";
import type { Step } from "../src/lib/types";

const DUR = 300;
const mk = (marks: string, spans: [number, number][] = []): Step[] =>
  [...marks].map((m, i) => ({ label: `단계 ${i + 1}`, start: spans[i]?.[0] ?? i * 30, end: spans[i]?.[1] ?? (i + 1) * 30, confirmed: m === "c" || undefined, wrong: m === "w" || undefined, edited: m === "e" || undefined }));
// three steps, 0–30, 30–200, 200–300
const three = (): Step[] => [{ label: "a", start: 0, end: 30 }, { label: "b", start: 30, end: 200 }, { label: "c", start: 200, end: 300 }];
const spans = (steps: Step[]) => steps.map((x) => [x.start, x.end]);

test("nextUnconfirmed goes on to the next step not confirmed yet, then wraps to the ones before", () => {
  assert.equal(nextUnconfirmed(mk("---"), -1), 0);      // "한 단계씩 확인하기" starts at step 1
  assert.equal(nextUnconfirmed(mk("c--"), 0), 1);
  assert.equal(nextUnconfirmed(mk("-c-c-"), 1), 2);     // skips what is already confirmed
  assert.equal(nextUnconfirmed(mk("-c-c-"), 2), 4);
  assert.equal(nextUnconfirmed(mk("-c-c-"), 4), 0);     // nothing after it: back to the first one before it
  assert.equal(nextUnconfirmed(mk("c-c-c"), 3), 1);
  assert.equal(nextUnconfirmed(mk("c-c-c"), 1), 3);     // the step being left is never its own answer when it is confirmed
  assert.equal(nextUnconfirmed(mk("-c-"), 9), 0);       // an index past the end behaves like "from the end"
});

test("nextUnconfirmed: -1 when every step is confirmed; a step marked wrong still counts as open", () => {
  assert.equal(nextUnconfirmed(mk("ccc"), -1), -1);
  assert.equal(nextUnconfirmed(mk("ccc"), 1), -1);
  assert.equal(nextUnconfirmed([], -1), -1);
  assert.equal(nextUnconfirmed(mk("cwc"), 0), 1);
  assert.equal(nextUnconfirmed(mk("e--"), -1), 0);       // edited but not confirmed is still open
});

test("confirmStep confirms one step, clears an older wrong mark, keeps edited, and never mutates the list", () => {
  const steps = [{ ...three()[0], wrong: true, edited: true }, three()[1], three()[2]];
  const frozen = JSON.stringify(steps);
  const next = confirmStep(steps, 0);
  assert.equal(JSON.stringify(steps), frozen);
  assert.deepEqual([next[0].confirmed, next[0].wrong, next[0].edited], [true, false, true]);
  assert.equal(next[1], steps[1]);                       // the other steps are the same objects
  assert.equal(confirmStep(next, 0), next);              // already confirmed: the same list
  assert.equal(confirmStep(steps, 7), steps);            // no such step
});

test("a step that was only looked at is confirmed but not counted as a fix (scoring is unchanged)", () => {
  const steps = confirmStep(three(), 1);
  assert.equal(steps[1].confirmed, true);
  assert.equal(steps[1].edited, undefined);
  assert.equal(fixes({ steps }), 0);
});

test("nudgeEdge moves the start or the end of a step and keeps joined neighbours joined", () => {
  const start = nudgeEdge(three(), 1, "start", 0.5, DUR);     // the boundary between step 0 and step 1
  assert.equal(start[0].end, 30.5);
  assert.equal(start[1].start, 30.5);
  assert.ok(start[0].edited && start[1].edited && !start[2].edited);
  const end = nudgeEdge(three(), 1, "end", -1, DUR);          // the boundary between step 1 and step 2
  assert.equal(end[1].end, 199);
  assert.equal(end[2].start, 199);
  assert.ok(!end[0].edited && end[1].edited && end[2].edited);
  for (let i = 1; i < start.length; i++) assert.equal(start[i].start, start[i - 1].end);   // still no gap or overlap
  for (let i = 1; i < end.length; i++) assert.equal(end[i].start, end[i - 1].end);
});

test("a nudge unconfirms the steps it touched: they have to be looked at again", () => {
  const confirmed = three().map((x) => ({ ...x, confirmed: true }));
  const next = nudgeEdge(confirmed, 1, "start", 1, DUR);
  assert.deepEqual(next.map((x) => !!x.confirmed), [false, false, true]);
  assert.equal(nextUnconfirmed(next, 1), 0);             // …so "이어서 확인하기" goes back to them
});

test("nudgeEdge presses add up: two −0.5 equal one −1, and a press undoes the opposite one", () => {
  const a = nudgeEdge(nudgeEdge(three(), 1, "start", -0.5, DUR), 1, "start", -0.5, DUR);
  assert.equal(a[1].start, 29);
  assert.deepEqual(spans(a), spans(nudgeEdge(three(), 1, "start", -1, DUR)));
  const back = nudgeEdge(nudgeEdge(three(), 1, "end", 1, DUR), 1, "end", -1, DUR);
  assert.deepEqual(spans(back), spans(three()));
});

test("nudgeEdge keeps at least 1 s on both sides and refuses a press that cannot move", () => {
  const short = [{ label: "a", start: 0, end: 2 }, { label: "b", start: 2, end: 10 }, { label: "c", start: 10, end: 12 }];
  assert.equal(nudgeEdge(short, 1, "start", -0.5, 12)[1].start, 1.5);
  const tight = nudgeEdge(short, 1, "start", -1, 12);    // wants 1, which is exactly 1 s after the start of step a
  assert.equal(tight[0].end, 1);
  assert.equal(nudgeEdge(tight, 1, "start", -0.5, 12), tight);        // step a would shrink below 1 s: same list
  assert.equal(canNudge(tight, 1, "start", -1, 12), false);
  assert.equal(canNudge(tight, 1, "start", 0.5, 12), true);
  const far = nudgeEdge(short, 1, "end", 1, 12);
  assert.equal(far[1].end, 11);
  assert.equal(nudgeEdge(far, 1, "end", 1, 12), far);    // step c would be 1 s long already
  // a press that asks for more than the room is clamped to the room, not refused: only 0.5 s of room, −1 s pressed
  const room = [{ label: "a", start: 0, end: 1.5 }, { label: "b", start: 1.5, end: 10 }];
  const clamped = nudgeEdge(room, 1, "start", -1, 10);
  assert.equal(clamped[1].start, 1);
  assert.equal(clamped[0].end, 1);
});

test("the video's own start and end stay where they are: no press moves them, so no seconds are left with no step", () => {
  // S15P31E109-883 (QA 11/16): the last step's end used to be trimmed inwards and leave the end of the video unlabeled (tests/stepgap.test.ts has the rest)
  const steps = three();
  for (const d of NUDGES) {
    assert.equal(nudgeEdge(steps, 0, "start", d, DUR), steps, `start ${d}`);
    assert.equal(canNudge(steps, 0, "start", d, DUR), false);
    assert.equal(nudgeEdge(steps, 2, "end", d, DUR), steps, `end ${d}`);
    assert.equal(canNudge(steps, 2, "end", d, DUR), false);
  }
  assert.equal(nudgeEdge([{ label: "only", start: 0, end: 60 }], 0, "end", 1, 60).length, 1);
  assert.equal(nudgeEdge([{ label: "only", start: 0, end: 60 }], 0, "end", -1, 60)[0].end, 60);
  assert.equal(nudgeEdge([{ label: "only", start: 0, end: 60 }], 0, "start", 1, 60)[0].start, 0);
});

test("an edge with a gap beside it moves alone into the gap, up to the neighbour and not into it, and never away from it", () => {
  const gap = [{ label: "a", start: 0, end: 10 }, { label: "b", start: 15, end: 30 }];
  assert.deepEqual(spans(nudgeEdge(gap, 1, "start", -1, 30)), [[0, 10], [14, 30]]);
  assert.equal(nudgeEdge(gap, 1, "start", 1, 30), gap, "later would widen the gap");
  assert.deepEqual(spans(nudgeEdge(gap, 1, "start", -1, 30).slice(0, 1)), [[0, 10]]);        // step a is not touched
  assert.deepEqual(spans(nudgeEdge(gap, 0, "end", 1, 30)), [[0, 11], [15, 30]]);
  assert.equal(nudgeEdge(gap, 0, "end", -1, 30), gap, "earlier would widen it");
  assert.equal(nudgeEdge(nudgeEdge(gap, 1, "start", -1, 30), 1, "start", -10, 30)[1].start, 10);   // clamped at the neighbour's end
  assert.equal(nudgeEdge(gap, 1, "start", -1, 30)[0].edited, undefined);
  assert.ok(nudgeEdge(gap, 1, "start", -1, 30)[1].edited);
});

test("a boundary that is off the 0.5 s grid snaps to it, always in the direction pressed", () => {
  const odd = [{ label: "a", start: 0, end: 12.37 }, { label: "b", start: 12.37, end: 40 }];
  assert.equal(nudgeEdge(odd, 1, "start", 0.5, 40)[1].start, 13);
  assert.equal(nudgeEdge(odd, 1, "start", -0.5, 40)[1].start, 12);
  assert.equal(nudgeEdge(odd, 1, "start", 1, 40)[1].start, 13.5);
  assert.equal(nudgeEdge(odd, 1, "start", -1, 40)[1].start, 11.5);
  for (const d of NUDGES) {                               // never "no move" and never the wrong way, whatever the offset
    for (const off of [0, 0.01, 0.24, 0.25, 0.26, 0.49, 0.5, 0.74, 0.99]) {
      const b = [{ label: "a", start: 0, end: 20 + off }, { label: "b", start: 20 + off, end: 60 }];
      const t = nudgeEdge(b, 1, "start", d, 60)[1].start;
      assert.ok(Math.sign(t - (20 + off)) === Math.sign(d), `offset ${off}, delta ${d}: ${t}`);
    }
  }
});

test("a nudge clears the photo of both steps it touched so they are taken again", () => {
  const withPhotos = three().map((x, i) => ({ ...x, thumb: `t${i}` }));
  const next = nudgeEdge(withPhotos, 1, "end", 0.5, DUR);
  assert.deepEqual(next.map((x) => x.thumb), ["t0", undefined, undefined]);
});

test("edgeTime is where the step starts or ends now; a time or a delta that is not a number moves nothing", () => {
  const steps = nudgeEdge(three(), 1, "start", 0.5, DUR);
  assert.equal(edgeTime(steps, 1, "start"), 30.5);
  assert.equal(edgeTime(steps, 0, "end"), 30.5);
  assert.equal(edgeTime(steps, 2, "end"), 300);
  assert.equal(edgeTime(steps, 8, "end"), 0);
  assert.equal(nudgeEdge(steps, 9, "start", 1, DUR), steps);     // no such step
  assert.equal(nudgeEdge(steps, 1, "end", Number.NaN, DUR), steps);
});

test("clock shows a step edge to a tenth of a second", () => {
  assert.equal(clock(0), "0:00.0");
  assert.equal(clock(40.5), "0:40.5");
  assert.equal(clock(65), "1:05.0");
  assert.equal(clock(311), "5:11.0");
  assert.equal(clock(59.96), "1:00.0");                  // no "0:60.0"
  assert.equal(clock(12.37), "0:12.4");
  assert.equal(clock(-3), "0:00.0");
  assert.equal(clock(Number.NaN), "0:00.0");
});

test("the bar: start, then resume, then only the card button; the fix view offers only 완료", () => {
  assert.deepEqual(barPlan(mk("---"), false, false), { primary: "start", links: ["all", "none"] });
  assert.deepEqual(barPlan(mk("---"), true, false), { primary: null, links: ["none"] });       // a step is picked: its own buttons lead, 모두 맞아요 waits
  assert.deepEqual(barPlan(mk("c--"), false, false), { primary: "resume", links: ["rest"] });
  assert.deepEqual(barPlan(mk("c--"), true, false), { primary: null, links: ["rest"] });
  assert.deepEqual(barPlan(mk("-e-"), false, false), { primary: "resume", links: ["rest"] });  // a fixed but unconfirmed step counts as started
  assert.deepEqual(barPlan(mk("-w-"), false, false), { primary: "resume", links: ["rest"] });
  assert.deepEqual(barPlan(mk("ccc"), false, false), { primary: "make", links: [] });
  assert.deepEqual(barPlan(mk("ccc"), true, false), { primary: "make", links: [] });      // looking at a confirmed step again
  assert.deepEqual(barPlan(mk("c--"), true, true), { primary: "done", links: [] });       // the fix view: only its way out
  assert.deepEqual(barPlan(mk("ccc"), true, true), { primary: "done", links: [] });
  assert.deepEqual(barPlan([], false, false), { primary: "make", links: [] });            // nothing to check
});

test("the bar of a server-read draft keeps the accept and skip actions: accept is the big button once every step is confirmed", () => {
  assert.deepEqual(barPlan(mk("---"), false, false, true), { primary: "start", links: ["accept", "skip"] });
  assert.deepEqual(barPlan(mk("---"), true, false, true), { primary: null, links: ["accept", "skip"] });
  assert.deepEqual(barPlan(mk("ce-"), false, false, true), { primary: "resume", links: ["accept", "skip"] });
  assert.deepEqual(barPlan(mk("ccc"), false, false, true), { primary: "accept", links: ["skip"] });
  assert.deepEqual(barPlan(mk("ccc"), true, false, true), { primary: "accept", links: ["skip"] });
  assert.deepEqual(barPlan(mk("c--"), true, true, true), { primary: "done", links: [] });       // the fix view hides accept and skip
});

test("walking the review: confirm each step and the next unconfirmed one follows until none is left", () => {
  let steps = three();
  let at = nextUnconfirmed(steps, -1);
  const seen: number[] = [];
  while (at >= 0) {
    seen.push(at);
    steps = confirmStep(steps, at);
    at = nextUnconfirmed(steps, at);
  }
  assert.deepEqual(seen, [0, 1, 2]);
  assert.deepEqual(barPlan(steps, false, false), { primary: "make", links: [] });
  assert.equal(fixes({ steps }), 0);
  // a fix in the middle: step 1's start is moved (수정할래요 → +1초 → 완료). Moving the boundary unconfirms step 0 as well, so the
  // walk comes back to it before the card button appears.
  let s2 = three();
  s2 = confirmStep(s2, 0);
  s2 = confirmStep(nudgeEdge(s2, 1, "start", 1, DUR), 1);
  assert.equal(nextUnconfirmed(s2, 1), 2);
  s2 = confirmStep(s2, 2);
  assert.equal(nextUnconfirmed(s2, 2), 0);               // wraps to the step the move unconfirmed
  s2 = confirmStep(s2, 0);
  assert.equal(nextUnconfirmed(s2, 0), -1);
  assert.deepEqual(s2.map((x) => [x.confirmed, !!x.edited]), [[true, true], [true, true], [true, false]]);   // moving a boundary edits both neighbours
  assert.equal(fixes({ steps: s2 }), 2);
});

// ---- S15P31E109-760: the page is not a pinned bar any more; 모두 맞아요 is a button; the fix view's words ----
test("hasLooked: confirmed, fixed or marked wrong counts as looked, an untouched list does not", () => {
  assert.equal(hasLooked(mk("---")), false);
  assert.equal(hasLooked(mk("-c-")), true);
  assert.equal(hasLooked(mk("-e-")), true);
  assert.equal(hasLooked(mk("-w-")), true);
  assert.equal(hasLooked([]), false);
});

test("confirmAll marks every step confirmed, clears a wrong mark, keeps edited, and returns the same list when nothing changes", () => {
  const steps = [{ ...three()[0], wrong: true, edited: true }, three()[1], { ...three()[2], confirmed: true }];
  const frozen = JSON.stringify(steps);
  const all = confirmAll(steps);
  assert.equal(JSON.stringify(steps), frozen, "does not mutate");
  assert.deepEqual(all.map((x) => [x.confirmed, !!x.wrong]), [[true, false], [true, false], [true, false]]);
  assert.equal(all[0].edited, true);
  assert.equal(all[2], steps[2], "a step that was already confirmed is the same object");
  assert.equal(confirmAll(all), all);
  assert.equal(fixes({ steps: confirmAll(three()) }), 0, "모두 맞아요 is not a fix");
});

test("the 모두 맞아요 button is offered under the big button until the person starts, and not next to a picked step's own 맞아요", () => {
  assert.deepEqual(barPlan(mk("---"), false, false).links, ["all", "none"]);
  assert.deepEqual(barPlan(mk("---"), true, false).links, ["none"]);
  assert.deepEqual(barPlan(mk("c--"), false, false).links, ["rest"]);
  assert.equal(barPlan(mk("c--"), true, false).links.includes("all"), false);
  assert.equal(barPlan(mk("ccc"), false, false).links.includes("all"), false);
});

test("the texts of the fix view: button names, a step's time and length, what an undo says", () => {
  assert.deepEqual(NUDGES.map(nudgeText), ["−5초", "−1초", "−0.5초", "+0.5초", "+1초", "+5초"]);
  assert.deepEqual(NUDGES.map(nudgeShort), ["−5", "−1", "−0.5", "+0.5", "+1", "+5"], "the face of a button has no unit: six of them fit on a 360 px line");
  assert.equal(rangeText({ start: 8, end: 18 }), "0:08.0 – 0:18.0");
  assert.equal(rangeText({ start: 183, end: 193.5 }), "3:03.0 – 3:13.5");
  assert.equal(lengthText(10), "10초");
  assert.equal(lengthText(10.5), "10.5초");
  assert.equal(lengthText(0.5), "0.5초");
  assert.equal(lengthText(59.96), "1분", "rounds to a whole minute instead of 60초");
  assert.equal(lengthText(65), "1분 5초");
  assert.equal(lengthText(125.5), "2분 5.5초");
  assert.equal(lengthText(120), "2분");
  assert.equal(lengthText(NaN), "0초");
  assert.equal(lengthText(-3), "0초");
  assert.equal(fixedText(3), "4단계를 고쳤어요");
  assert.equal(new Set(Object.values(WHAT)).size, Object.values(WHAT).length, "every action has its own words");
});

// S15P31E109-905: 단계 삭제 hands the deleted step's time to a neighbour (domain.deleteSegment), and the words say who: the step before it, or the next one for the first step
test("deleteNote says who takes the deleted step's time over, and never that the time is deleted", () => {
  assert.equal(deleteNote(0), "단계 이름만 지우고, 그 시간은 다음 단계가 이어받아요.");
  assert.equal(deleteNote(1), "단계 이름만 지우고, 그 시간은 앞 단계가 이어받아요.");
  assert.equal(deleteNote(7), deleteNote(1), "every step but the first");
  for (const i of [0, 1, 4]) assert.doesNotMatch(deleteNote(i), /시간(만|을)? 삭제/);
});
