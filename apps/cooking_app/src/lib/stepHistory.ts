// 되돌리기 · 다시 하기 (S15P31E109-760): the undo history of the step edits on the result screen. Pure logic, no React and no device
// APIs, so it is unit tested (tests/stepHistory.test.ts). The screen (app/result.tsx) keeps one History and calls these.
//
// What an entry holds. `before` and `after` are the whole step list around one edit, marks included (confirmed / edited / wrong), so an
// undo puts back exactly what was there: the confirmations a moved boundary took away come back, and the fix count behind the "+50점"
// line (domain.fixes, counted from the marks) follows the list that is on screen. `ops` are the changes that went into the on-device
// review journal for that edit (lib/reviewqueue, S15P31E109-573); an edit that only changed a mark has none. An undo takes them out
// of the journal again (reviewqueue.retractReviewChanges) and a redo puts them back, so the journal stays a chain that ends where the
// steps are. The journal is not sent before a review is completed, so nothing that was sent is ever taken back.
import type { ChangeKind } from "./reviewqueue";
import type { Step } from "./types";

export type Op = { before: Step[]; after: Step[]; kind: ChangeKind };
export type Entry = {
  before: Step[]; after: Step[];
  ops: Op[];
  fix: boolean;     // the edit changed something (times, name, split, merge, delete, a wrong mark), not only a confirmation
  what: string;     // said in words after an undo: "시작 옮기기"
  key?: string;     // identifies the control; every committed change remains its own undo entry
  at: number;
};
export type History = { past: Entry[]; future: Entry[] };

export const emptyHistory = (): History => ({ past: [], future: [] });

// label, start and end only: what the review journal and the server see of a step
export function sameWire(a: readonly Step[], b: readonly Step[]): boolean {
  return a === b || (a.length === b.length && a.every((x, i) => x.label === b[i].label && x.start === b[i].start && x.end === b[i].end));
}
// the same steps for the person: times, name and the three marks (a photo that was taken in between is no difference)
export function sameSteps(a: readonly Step[], b: readonly Step[]): boolean {
  return a === b || (sameWire(a, b) && a.every((x, i) => !!x.wrong === !!b[i].wrong && !!x.edited === !!b[i].edited && !!x.confirmed === !!b[i].confirmed));
}
const fixMarks = (a: readonly Step[], b: readonly Step[]) => a.length === b.length && a.every((x, i) => !!x.wrong === !!b[i].wrong && !!x.edited === !!b[i].edited);

/** one edit as an entry (without its time). The journal op is there only when the times or names changed. */
export function entryOf(before: Step[], after: Step[], kind: ChangeKind, what: string, key?: string): Omit<Entry, "at"> {
  const journaled = !sameWire(before, after);
  return { before, after, ops: journaled ? [{ before, after, kind }] : [], fix: journaled || !fixMarks(before, after), what, ...(key ? { key } : {}) };
}

/**
 * One committed change is one undo, including quick repeats of the same control (S15P31E109-825).
 * Keep the current draft's whole history so early edits and session marks remain reachable.
 * A new edit empties the redo side. An edit that changed nothing is not recorded.
 */
export function record(h: History, e: Omit<Entry, "at">, now: number): History {
  if (!e.ops.length && sameSteps(e.before, e.after)) return h;
  return { past: [...h.past, { ...e, at: now }], future: [] };
}

export const canUndo = (h: History) => h.past.length > 0;
export const canRedo = (h: History) => h.future.length > 0;
/** what the next undo / redo is about, for the button's spoken name and the line after it */
export const nextUndo = (h: History) => h.past[h.past.length - 1]?.what;
export const nextRedo = (h: History) => h.future[h.future.length - 1]?.what;

export type Moved = { history: History; steps: Step[]; entries: Entry[] };

/**
 * Take back the newest edit. `current` is the list on screen right now (it may have its photos by now); the entry keeps it as its
 * `after`, so a redo brings back what was seen. `entries` is what was taken back (one), `steps` the list to show.
 */
export function undo(h: History, current: readonly Step[]): Moved | null {
  const top = h.past[h.past.length - 1];
  if (!top) return null;
  return { history: { past: h.past.slice(0, -1), future: [...h.future, { ...top, after: [...current] }] }, steps: top.before, entries: [top] };
}

/** Do the edit that was taken back last again. `current` becomes the entry's `before` for the next undo. */
export function redo(h: History, current: readonly Step[]): Moved | null {
  const top = h.future[h.future.length - 1];
  if (!top) return null;
  return { history: { past: [...h.past, { ...top, before: [...current] }], future: h.future.slice(0, -1) }, steps: top.after, entries: [top] };
}

/**
 * Take back everything after the first `length` entries (a whole edit session, or all of them with 0). `entries` come oldest first,
 * which is the order their journal ops were written in. Each one can be redone, oldest first.
 */
export function undoTo(h: History, length: number, current: readonly Step[]): Moved | null {
  const keep = Math.max(0, length);
  if (h.past.length <= keep) return null;
  const entries = h.past.slice(keep);
  const back = entries.map((e, i) => (i === entries.length - 1 ? { ...e, after: [...current] } : e)).reverse();
  return { history: { past: h.past.slice(0, keep), future: [...h.future, ...back] }, steps: entries[0].before, entries };
}
export const undoAll = (h: History, current: readonly Step[]) => undoTo(h, 0, current);

/** the journal ops of some entries, in the order they were written */
export const opsOf = (entries: readonly Entry[]): Op[] => entries.flatMap((e) => e.ops);

/**
 * "AI가 나눈 처음 단계로 되돌리기" is possible when every edit since the AI's split is on this history (the oldest entry starts from
 * the steps as first shown), so taking all of them back ends exactly there.
 */
export function canResetToFirst(h: History, first: readonly { label: string; start: number; end: number }[] | undefined): boolean {
  return !!first?.length && h.past.length > 0 && sameWire(h.past[0].before, first);
}

/** how many edits came after the first `mark` ones, and whether any of them changed something (not only confirmed) */
export function since(h: History, mark: number): { count: number; fixed: boolean } {
  const rest = h.past.slice(Math.max(0, mark));
  return { count: rest.length, fixed: rest.some((e) => e.fix) };
}

/**
 * Where the video should go after an undo or a redo: the time of the first thing that differs between the list that was on screen
 * (`from`) and the one that is now (`to`): a step's start, else its end (a moved end), else (name, marks) the step's start. Steps that
 * are gone at the end (a split taken back) point at the end of the last one. null when nothing differs.
 */
export function pointOf(from: readonly Step[], to: readonly Step[]): number | null {
  const n = Math.min(from.length, to.length);
  for (let k = 0; k < n; k++) {
    const a = from[k], b = to[k];
    if (a.start !== b.start) return b.start;
    if (a.end !== b.end) return from.length === to.length ? b.end : Math.min(a.end, b.end);   // a split or a join: where the cut was
    if (a.label !== b.label || !sameSteps([a], [b])) return b.start;
  }
  if (from.length === to.length) return null;
  return to.length ? (to.length > n ? to[n].start : to[to.length - 1].end) : 0;
}
