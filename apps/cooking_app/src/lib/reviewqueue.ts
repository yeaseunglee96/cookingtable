// A review is observed locally before the record exists on the server. Keep the same IDs across retries.
import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Crypto from "expo-crypto";
import { Platform } from "react-native";
import { call } from "./appsvc";
import { draftBody } from "./readtrail";
import { fileSource } from "./chunksource";
import { hashSource } from "./chunkcore";
import { sourceRecovery } from "./reviewdecision";
import { auditBatches, isWaiting, nextPending, recoveryState, refusedAgain, resendDue, resendPause, resendVerdict, secondRoundRow, waitingFollowups, waitingReviews, type Refusal } from "./reviewaudit";
import type { Feedback } from "../components/ReviewFeedback";
import type { Rec } from "./types";

type WireStep = { label: string; start_s: number; end_s: number };
export type ChangeKind = "label_change" | "boundary_move" | "segment_move" | "split" | "merge" | "delete";
type ReviewChange = { client_change_id: string; kind: ChangeKind; client_changed_at?: string; before: WireStep[]; after: WireStep[] };
const wire = (steps: Rec["steps"]): WireStep[] => steps.map(x => ({ label: x.label, start_s: x.start, end_s: x.end }));

type PendingReview = {
  recordId: string; readId?: string; ownerId?: string; clientId: string; observedAt: string; duration: number; previousReviewId?: string;
  reviewId?: string; completion?: { clientId: string; kind: "accepted_unchanged" | "corrected"; steps: { label: string; start_s: number; end_s: number }[]; revisionClientId?: string; revisionId?: string; sent?: boolean };
  changes?: ReviewChange[]; parentRevisionId?: string; pendingPreviousClientId?: string; revisionBatches?: { clientId: string; revisionId?: string }[];
  feedback?: (Feedback & { clientId: string; eventId?: string; requestClientId?: string; requestSent?: boolean; sent?: boolean })[];
  videoIdentity?: { sha256: string; size: number; sent?: boolean };
  followup?: { resultEventId: string; clientId: string; satisfaction: "satisfied" | "dissatisfied"; sent?: boolean };
  followups?: { resultEventId: string; clientId: string; satisfaction: "satisfied" | "dissatisfied"; sent?: boolean }[];
  repeatRequests?: { resultEventId: string; comment: string; feedbackClientId: string; requestClientId: string; feedbackEventId?: string; requestEventId?: string }[];
};
const KEY = "cooking-review-queue-v1";
let serial: Promise<unknown> = Promise.resolve();
function exclusive<T>(fn: () => Promise<T>): Promise<T> {
  const next = serial.then(fn, fn);
  serial = next.catch(() => {});
  return next;
}
async function load(): Promise<PendingReview[]> {
  const raw = await AsyncStorage.getItem(KEY);
  if (!raw) return [];
  const value: unknown = JSON.parse(raw);
  if (!Array.isArray(value) || value.some((x) => !x || typeof x.recordId !== "string" || typeof x.clientId !== "string" || typeof x.duration !== "number" || (x.feedback !== undefined && !Array.isArray(x.feedback)))) throw new Error("검수 대기 기록을 읽을 수 없어요");
  return value as PendingReview[];
}
async function save(rows: PendingReview[]) { await AsyncStorage.setItem(KEY, JSON.stringify(rows)); }
const makeId = () => `review-${Crypto.randomUUID()}`;
async function currentOwner(signal: AbortSignal): Promise<string | undefined> {
  const me: { user_id?: string } = await call("/me", { signal });
  return me.user_id;
}

/** Record a result screen visit, but never create a satisfaction response for a visit alone. */
export function observeReview(r: Rec): Promise<void> {
  if (r.origin !== "read" || r.sample) return Promise.resolve();
  return exclusive(async () => {
    const rows = await load();
    if (!rows.some((x) => x.recordId === r.id && x.readId === r.readId)) {
      const observedAt = new Date().toISOString();
      rows.push({ recordId: r.id, readId: r.readId, clientId: makeId(), observedAt, duration: Math.ceil(r.duration * 1000) / 1000 });
      await save(rows);
    }
  });
}

/** 각 편집의 전후를 기기에 순서대로 보관한다. */
export function recordReviewChange(r: Rec, before: Rec["steps"], after: Rec["steps"], kind: ChangeKind): Promise<void> {
  if (r.origin !== "read" || r.sample || JSON.stringify(wire(before)) === JSON.stringify(wire(after))) return Promise.resolve();
  const changedAt = new Date().toISOString();
  return exclusive(async () => {
    const rows = await load();
    let row = rows.filter(x => x.recordId === r.id && x.readId === r.readId).slice(-1)[0];
    if (!row) { row = { recordId: r.id, readId: r.readId, clientId: makeId(), observedAt: new Date().toISOString(), duration: Math.ceil(r.duration * 1000) / 1000 }; rows.push(row); }
    if (row.completion) {
      row = { recordId: r.id, readId: r.readId, ownerId: row.ownerId, clientId: makeId(), observedAt: new Date().toISOString(), duration: row.duration, previousReviewId: row.reviewId, parentRevisionId: row.completion.revisionId ?? row.parentRevisionId, ...(!row.completion.sent || !row.reviewId ? { pendingPreviousClientId: row.clientId } : {}) };
      rows.push(row);
    }
    const changes = row.changes ?? [];
    if (changes.length && JSON.stringify(changes[changes.length - 1].after) !== JSON.stringify(wire(before))) throw new Error("편집 이력이 이어지지 않아요");
    changes.push({ client_change_id: makeId(), client_changed_at: changedAt, kind, before: wire(before), after: wire(after) });
    row.changes = changes;
    await save(rows);
  });
}

/**
 * 되돌리기 (S15P31E109-760): takes the newest changes back out of the on-device journal, so that it still ends where the steps are
 * after an undo. `ops` are the changes to take out, oldest first, exactly as they were written (before and after). Changes only go to
 * the server when a review is completed (flushReview), so before that nothing that was sent is taken back; once this review has a
 * completion, or the journal does not end with exactly these changes, nothing is removed and the answer is false (the screen then
 * leaves the steps as they are). A draft that is not a server reading has no journal: nothing to take out, true.
 * The caller changes the draft first and calls this after, so a crash in between is mended by recoverReviewDraft (the journal is still
 * ahead of the draft, which is the case it already handles).
 */
export function retractReviewChanges(r: Rec, ops: { before: Rec["steps"]; after: Rec["steps"] }[]): Promise<boolean> {
  if (r.origin !== "read" || r.sample || !ops.length) return Promise.resolve(true);
  return exclusive(async () => {
    const rows = await load();
    const row = rows.filter((x) => x.recordId === r.id && x.readId === r.readId).slice(-1)[0];
    const changes = row?.changes ?? [];
    if (!row || row.completion || changes.length < ops.length) return false;
    const tail = changes.slice(changes.length - ops.length);
    if (!tail.every((c, k) => JSON.stringify(c.before) === JSON.stringify(wire(ops[k].before)) && JSON.stringify(c.after) === JSON.stringify(wire(ops[k].after)))) return false;
    row.changes = changes.slice(0, changes.length - ops.length);
    await save(rows);
    return true;
  });
}

/** 저널이 초안보다 먼저 저장된 뒤 종료됐다면 마지막 변경을 초안에 복구한다. */
export function recoverReviewDraft(r: Rec): Promise<{ steps: Rec["steps"]; conflict: boolean }> {
  return exclusive(async () => {
    const rows = await load();
    const row = rows.filter(x => x.recordId === r.id && x.readId === r.readId).slice(-1)[0];
    const change = row?.changes?.at(-1);
    if (!change) return { steps: r.steps, conflict: false };
    const state = recoveryState(wire(r.steps), change.before, change.after);
    if (state === "current") return { steps: r.steps, conflict: false };
    if (state === "conflict") return { steps: r.steps, conflict: true };
    return { steps: change.after.map(x => ({ label: x.label, start: x.start_s, end: x.end_s, edited: true, confirmed: false })), conflict: false };
  });
}

/**
 * S15P31E109-882: the steps the on-device journal ends with (what the person last had on screen), or null when it holds no change for this result.
 * recoverReviewDraft answers `conflict` when the draft is neither the last change's before nor its after (the result opened again from the server after
 * edits were made, a draft that lags more than one edit behind). The journal is written before every edit and is what goes to the server as the
 * person's review, so the screen takes its steps from it instead of waiting for an operator. Nothing in the journal is changed or removed here.
 */
export function journalSteps(r: Rec): Promise<Rec["steps"] | null> {
  return exclusive(async () => {
    const rows = await load();
    const row = rows.filter(x => x.recordId === r.id && x.readId === r.readId).slice(-1)[0];
    const change = row?.changes?.at(-1);
    return change ? change.after.map(x => ({ label: x.label, start: x.start_s, end: x.end_s, edited: true, confirmed: false })) : null;
  });
}

/** This is called only for the explicit all-correct action. */
export function completeReview(r: Rec): Promise<void> {
  if (r.origin !== "read" || r.sample) return Promise.resolve();
  return exclusive(async () => {
    const rows = await load();
    let row = rows.filter((x) => x.recordId === r.id && x.readId === r.readId).slice(-1)[0];
    if (!row) { row = { recordId: r.id, readId: r.readId, clientId: makeId(), observedAt: new Date().toISOString(), duration: Math.ceil(r.duration * 1000) / 1000 }; rows.push(row); }
    const steps = r.steps.map((x) => ({ label: x.label, start_s: x.start, end_s: x.end }));
    const original = (r.firstSteps ?? []).map((x) => ({ label: x.label, start_s: x.start, end_s: x.end }));
    if (!original.length) throw new Error("처음 표시한 단계를 찾지 못했어요");
    if (row.completion && JSON.stringify(row.completion.steps) !== JSON.stringify(steps)) {
      row = { recordId: r.id, readId: r.readId, ownerId: row.ownerId, clientId: makeId(), observedAt: new Date().toISOString(), duration: Math.ceil(r.duration * 1000) / 1000, previousReviewId: row.reviewId, ...(row.videoIdentity ? { videoIdentity: { ...row.videoIdentity, sent: false } } : {}) };
      rows.push(row);
    }
    if (!row.completion) {
      const kind = JSON.stringify(original) === JSON.stringify(steps) ? "accepted_unchanged" : "corrected";
      row.completion = { clientId: makeId(), kind, steps, ...((kind === "corrected" || row.changes?.length) ? { revisionClientId: makeId() } : {}) };
    }
    await save(rows);
  });
}

/** Hash only on native, in small chunks, without holding up the person's review. */
export async function captureVideoIdentity(r: Rec, uri: string): Promise<void> {
  if (Platform.OS === "web" || r.origin !== "read" || !r.readId || r.sample) return;
  const source = await fileSource(uri);
  if (!Number.isSafeInteger(source.size) || source.size <= 0) return;
  // S15P31E109-882: `...source` keeps the phone's own whole-file digest, so opening a result no longer hashes the whole video in JS (and holds the screen) every time
  const sha256 = await hashSource({ ...source, read: async (offset, length) => {
    const bytes = await source.read(offset, length);
    if (bytes.length !== length) throw new Error("원본 영상을 끝까지 읽지 못했어요");
    return bytes;
  } }, 1024 * 1024);
  await exclusive(async () => {
    const rows = await load();
    for (const row of rows.filter((x) => x.recordId === r.id && x.readId === r.readId)) {
      if (row.videoIdentity && (row.videoIdentity.sha256 !== sha256 || row.videoIdentity.size !== source.size)) throw new Error("원본 영상이 바뀌었어요");
      if (!row.videoIdentity) row.videoIdentity = { sha256, size: source.size };
    }
    await save(rows);
  });
  // A recovery held for the native hash can now continue; the person's review never waits on hashing.
  await flushReview(r);
  await flushVideoIdentity(r);
}

export function flushVideoIdentity(r: Rec): Promise<void> {
  return exclusive(async () => {
    const rows = await load();
    const row = rows.filter((x) => x.recordId === r.id && x.readId === r.readId).slice(-1)[0];
    if (!row?.reviewId || !row.ownerId || !row.videoIdentity || row.videoIdentity.sent) return;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
      if (await currentOwner(controller.signal) !== row.ownerId) return;
      await call(`/reviews/${encodeURIComponent(row.reviewId)}/video-identity`, { method: "POST", signal: controller.signal,
        body: JSON.stringify({ video_sha256: row.videoIdentity.sha256, video_size_bytes: row.videoIdentity.size }) });
      row.videoIdentity.sent = true;
      await save(rows);
    } finally { clearTimeout(timeout); }
  });
}

type ReviewEvent = { event_id: string; kind: string; payload: { reference_event_id?: string; result_read_id?: string; satisfaction?: string } };
type ResultView = { resultEventId: string; steps: { label: string; start_s: number; end_s: number }[]; answered: boolean };
type FollowupStatus = { state: "waiting" | "ready" | "answered"; results: ResultView[]; currentResultEventId?: string; pendingSend: { resultEventId: string; comment: string } | null };
// S15P31E109-857: 이 선택은 reviewaudit.ts 한 곳에 두어 후속 답변을 다시 보낼 기록을 고르는 쪽(waitingFollowups)과 같게 한다.
function reviewRow(rows: PendingReview[], r: Rec) {
  return secondRoundRow(rows, r.id, r.readId);
}
function followups(row: PendingReview) {
  if (!row.followups) row.followups = row.followup ? [row.followup] : [];
  return row.followups;
}
export function reviewFollowup(r: Rec): Promise<FollowupStatus | null> {
  return exclusive(async () => {
    const rows = await load(), row = reviewRow(rows, r);
    if (!row?.reviewId || !row.ownerId) return null;
    const controller = new AbortController(), timeout = setTimeout(() => controller.abort(), 10000);
    try {
      if (await currentOwner(controller.signal) !== row.ownerId) return null;
      const out: { events: ReviewEvent[] } = await call(`/reviews/${encodeURIComponent(row.reviewId)}`, { signal: controller.signal });
      const requests = out.events.filter(x => x.kind === "relabel_requested");
      const requestIds = new Set(requests.map(x => x.event_id));
      const linked = out.events.filter(x => x.kind === "relabel_result" && x.payload.result_read_id && requestIds.has(x.payload.reference_event_id ?? ""));
      const results: ResultView[] = [];
      for (const result of linked) {
        const draft: { steps: ResultView["steps"] } = await call(`/reads/${encodeURIComponent(result.payload.result_read_id!)}/draft`, { signal: controller.signal });
        results.push({ resultEventId: result.event_id, steps: draft.steps, answered: out.events.some(x => x.kind === "followup_satisfaction" && x.payload.reference_event_id === result.event_id) });
      }
      const pendingSend = row.repeatRequests?.find(x => !x.requestEventId) ?? null;
      const latestRequest = requests.at(-1);
      const latestResult = latestRequest && linked.filter(x => x.payload.reference_event_id === latestRequest.event_id).at(-1);
      const current = latestResult && results.find(x => x.resultEventId === latestResult.event_id);
      return { state: pendingSend || !current ? "waiting" : current.answered ? "answered" : "ready", results, currentResultEventId: current?.resultEventId, pendingSend };
    } finally { clearTimeout(timeout); }
  });
}

export function sendFollowup(r: Rec, resultEventId: string, satisfaction: "satisfied" | "dissatisfied"): Promise<void> {
  return exclusive(async () => {
    const rows = await load(), row = reviewRow(rows, r);
    if (!row?.reviewId || !row.ownerId) throw new Error("요청을 찾을 수 없어요");
    const controller = new AbortController(), timeout = setTimeout(() => controller.abort(), 10000);
    try {
      if (await currentOwner(controller.signal) !== row.ownerId) throw new Error("요청한 계정으로 로그인해 주세요");
      const items = followups(row);
      let item = items.find(x => x.resultEventId === resultEventId);
      if (item && item.satisfaction !== satisfaction) throw new Error("이미 선택한 답변이 있어요");
      if (!item) { item = { resultEventId, clientId: makeId(), satisfaction }; items.push(item); await save(rows); }
      if (!item.sent) {
        await call(`/reviews/${encodeURIComponent(row.reviewId)}/events`, { method: "POST", signal: controller.signal, body: JSON.stringify({ client_event_id: item.clientId, kind: "followup_satisfaction", reference_event_id: resultEventId, satisfaction }) });
        item.sent = true; await save(rows);
      }
    } finally { clearTimeout(timeout); }
  });
}

/** 재요청은 사용자가 사유와 함께 명시적으로 선택한 경우에만 기록한다. */
export function requestRepeatRelabel(r: Rec, resultEventId: string, comment: string): Promise<void> {
  return exclusive(async () => {
    const reason = comment.trim();
    if (!reason) throw new Error("다시 요청할 이유를 적어 주세요");
    const rows = await load(), row = reviewRow(rows, r);
    if (!row?.reviewId || !row.ownerId) throw new Error("요청을 찾을 수 없어요");
    const controller = new AbortController(), timeout = setTimeout(() => controller.abort(), 10000);
    try {
      if (await currentOwner(controller.signal) !== row.ownerId) throw new Error("요청한 계정으로 로그인해 주세요");
      const items = row.repeatRequests ?? (row.repeatRequests = []);
      let item = items.find(x => x.resultEventId === resultEventId);
      if (item && item.comment !== reason) throw new Error("저장한 요청 내용으로 다시 보내 주세요");
      if (!item) { item = { resultEventId, comment: reason, feedbackClientId: makeId(), requestClientId: makeId() }; items.push(item); await save(rows); }
      if (!item.feedbackEventId) {
        const event: { event_id: string } = await call(`/reviews/${encodeURIComponent(row.reviewId)}/events`, { method: "POST", signal: controller.signal, body: JSON.stringify({ client_event_id: item.feedbackClientId, kind: "dissatisfied", reference_event_id: resultEventId, comment: item.comment }) });
        item.feedbackEventId = event.event_id; await save(rows);
      }
      if (!item.requestEventId) {
        const event: { event_id: string } = await call(`/reviews/${encodeURIComponent(row.reviewId)}/events`, { method: "POST", signal: controller.signal, body: JSON.stringify({ client_event_id: item.requestClientId, kind: "relabel_requested", reference_event_id: item.feedbackEventId }) });
        item.requestEventId = event.event_id; await save(rows);
      }
    } finally { clearTimeout(timeout); }
  });
}

export function addReviewFeedback(r: Rec, feedback: Feedback): Promise<void> {
  if (r.origin !== "read" || r.sample) return Promise.reject(new Error("자동 판독 기록이 없어요"));
  return exclusive(async () => {
    const rows = await load();
    let row = rows.filter((x) => x.recordId === r.id && x.readId === r.readId).slice(-1)[0];
    if (!row) { row = { recordId: r.id, readId: r.readId, clientId: makeId(), observedAt: new Date().toISOString(), duration: Math.ceil(r.duration * 1000) / 1000 }; rows.push(row); }
    if (row.completion) {
      const previous = row;
      row = { recordId: r.id, readId: r.readId, ownerId: previous.ownerId, clientId: makeId(), observedAt: new Date().toISOString(), duration: previous.duration, previousReviewId: previous.reviewId, ...(!previous.completion?.sent || !previous.reviewId ? { pendingPreviousClientId: previous.clientId } : {}) };
      rows.push(row);
    }
    row.feedback = [...(row.feedback ?? []), { ...feedback, clientId: makeId(), ...(feedback.relabel ? { requestClientId: makeId() } : {}) }];
    await save(rows);
  });
}

/** A review is independent of saving a recipe card; a guest reading stays on the device. */
export function flushReview(r: Rec): Promise<"sent" | "local"> {
  if (!r.readId) return Promise.resolve("local");
  const sending = exclusive(async () => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
    const rows = await load();
    const matching = rows.filter((x) => x.recordId === r.id && x.readId === r.readId);
    const row = nextPending(matching);
    if (!row) return "local";
    if (row.pendingPreviousClientId) {
      const previous = matching.find(x => x.clientId === row.pendingPreviousClientId);
      if (!previous?.completion?.sent || !previous.reviewId) return "local";
      row.previousReviewId = previous.reviewId;
      row.parentRevisionId = previous.completion.revisionId ?? previous.parentRevisionId;
      delete row.pendingPreviousClientId;
      await save(rows);
    }
    const owner = await currentOwner(controller.signal);
    if (!owner || (row.ownerId && owner !== row.ownerId)) return "local";
    if (!row.reviewId) {
      // A successful draft request proves this read belongs to the current owner and the original steps match.
      // A conflict is not treated as success here: it may be a different original draft.
      await call(`/reads/${encodeURIComponent(r.readId!)}/draft`, { method: "POST", signal: controller.signal, body: JSON.stringify(draftBody(r)) });
      if (await currentOwner(controller.signal) !== owner) return "local";
      if (!row.ownerId) { row.ownerId = owner; await save(rows); }
      const start = () => call(`/reads/${encodeURIComponent(r.readId!)}/reviews`, {
        method: "POST", signal: controller.signal, body: JSON.stringify({ client_review_id: row.clientId, read_id: row.readId, video_duration_s: row.duration, client_observed_at: row.observedAt, ...(row.previousReviewId ? { previous_review_id: row.previousReviewId } : {}) }),
      }) as Promise<{ review_id: string }>;
      let out: { review_id: string };
      try { out = await start(); }
      catch (error) {
        if ((error as { status?: number }).status !== 409 || row.previousReviewId) throw error;
        // Another device may have already opened this person's initial review. The owner-only endpoint
        // identifies it without creating a second initial sample; completed reviews become a linked follow-up.
        const prior: { review_id: string; video_sha256?: string | null; video_size_bytes?: number | null; events: { kind: string }[] } = await call(`/reads/${encodeURIComponent(r.readId!)}/reviews/initial`, { signal: controller.signal });
        const identity = sourceRecovery({ sha256: prior.video_sha256, size: prior.video_size_bytes }, row.videoIdentity, Platform.OS !== "web");
        if (identity === "wait") throw new Error("원본 영상을 확인한 뒤 다시 보낼 수 있어요");
        if (identity === "conflict") throw new Error("이전에 확인한 영상과 원본이 달라요");
        if (prior.events.some((event) => event.kind === "accepted_unchanged" || event.kind === "corrected")) {
          row.previousReviewId = prior.review_id;
          await save(rows);
          out = await start();
        } else out = { review_id: prior.review_id };
      }
      row.reviewId = out.review_id;
      await save(rows);
    }
    for (const item of row.feedback ?? []) {
      if (!item.sent) {
        const event: { event_id: string } = await call(`/reviews/${encodeURIComponent(row.reviewId)}/events`, {
          method: "POST", signal: controller.signal, body: JSON.stringify({ client_event_id: item.clientId, kind: "dissatisfied", problem_seconds: item.problem_seconds, comment: item.comment }),
        });
        item.eventId = event.event_id; item.sent = true;
        await save(rows);
      }
      if (item.relabel && !item.requestSent && item.eventId) {
        await call(`/reviews/${encodeURIComponent(row.reviewId)}/events`, {
          method: "POST", signal: controller.signal, body: JSON.stringify({ client_event_id: item.requestClientId, kind: "relabel_requested", reference_event_id: item.eventId }),
        });
        item.requestSent = true;
        await save(rows);
      }
    }
    if (row.completion && !row.completion.sent) {
      const complete = row.completion;
      if ((complete.kind === "corrected" || row.changes?.length) && !complete.revisionId) {
        // 구서버는 이력 전체를 받지 못하므로 성공으로 표시하지 않는다.
        const capability: { revision_audit_version?: number; timestamp_audit_version?: number } = await call(`/reviews/${encodeURIComponent(row.reviewId)}`, { signal: controller.signal });
        if (capability.revision_audit_version !== 1 || !row.changes?.length || (row.changes.some(change => !!change.client_changed_at) && capability.timestamp_audit_version !== 1)) return "local";
        if (JSON.stringify(row.changes[row.changes.length - 1].after) !== JSON.stringify(complete.steps)) return "local";
        const batches = auditBatches(row.changes);
        if (!row.revisionBatches) {
          row.revisionBatches = batches.map((_, i) => ({ clientId: i === 0 ? complete.revisionClientId! : makeId() }));
          await save(rows);
        }
        let parent = row.parentRevisionId;
        for (let i = 0; i < batches.length; i++) {
          const batch = row.revisionBatches[i];
          if (!batch.revisionId) {
            const revision: { review_revision_id: string } = await call(`/reviews/${encodeURIComponent(row.reviewId)}/revisions`, {
              method: "POST", signal: controller.signal, body: JSON.stringify({ client_revision_id: batch.clientId, steps: batches[i][batches[i].length - 1].after, ...(parent ? { parent_revision_id: parent } : {}), changes: batches[i] }),
            });
            batch.revisionId = revision.review_revision_id;
            await save(rows);
          }
          parent = batch.revisionId;
        }
        complete.revisionId = parent;
        await save(rows);
      }
      await call(`/reviews/${encodeURIComponent(row.reviewId)}/events`, {
        method: "POST", signal: controller.signal, body: JSON.stringify({ client_event_id: complete.clientId, kind: complete.kind, ...(complete.kind === "corrected" ? { review_revision_id: complete.revisionId } : { accepted_steps: complete.steps }) }),
      });
      complete.sent = true;
      await save(rows);
    }
    return matching.some(x => x !== row && isWaiting(x)) ? "more" : "sent";
    } finally { clearTimeout(timeout); }
  });
  return sending.then((outcome) => {
    if (outcome === "more") return flushReview(r);
    if (outcome === "sent") flushVideoIdentity(r).catch(() => {});
    return outcome;
  });
}

/** S15P31E109-857: 서버가 거절한 기록의 다음 자동 재전송 시각. 기기에 저장하지 않아 앱을 다시 켜면 처음부터이고, 결과 화면의 버튼은 이것을 보지 않는다. */
const refused = new Map<string, Refusal>();
const jobKey = (part: string, recordId: string, readId: string) => `${part}\n${recordId}\n${readId}`;
type ResendLog = (where: string, message: string, more?: { recordId?: string; status?: number }) => unknown;
let resending: Promise<number> | null = null;
/** S15P31E109-852: 결과 화면을 떠난 뒤에도 기다리는 확인 완료를 별점처럼 다시 보낸다(앱 시작, 앞으로 올 때, 다시 온라인, 동기화 뒤).
 * 처음과 같은 client ID로 보내므로 서버에는 한 번만 남는다. 실패해도 기기 사본은 그대로 두고 다음 기회에 다시 보낸다. 돌려주는 값은 서버에 들어간 기록 수.
 * S15P31E109-857: 후속 답변과 다시 나누기 요청도 같은 길로 보낸다. 서버에 닿지 못하면 이번 차례를 멈추고, 앱이 스스로 보류한 기록(다른 기기가 먼저 연 첫 검수와 영상이 다름
 * 등)은 건너뛰고 뒤의 기록을 계속 보내며, 서버가 거절한 기록은 1분, 5분, 30분, 2시간(반복)이 지나야 다시 보낸다. 거절은 `log` 로 한 번씩 남긴다(상태·코드·횟수만). */
export function flushPendingReviews(recordOf: (id: string) => Rec | undefined, opts: { now?: () => number; log?: ResendLog } = {}): Promise<number> {
  if (resending) return resending;
  const now = opts.now ?? Date.now;
  const report: ResendLog = (...args) => { try { void Promise.resolve(opts.log?.(...args)).catch(() => {}); } catch { /* 기록이 재전송을 막지 않는다 */ } };
  resending = (async () => {
    let sent = 0;
    const rows = await exclusive(load);
    const jobs = [
      ...waitingReviews(rows).map(x => ({ part: "review" as const, ...x })),
      ...waitingFollowups(rows).map(x => ({ part: "followup" as const, ...x })),
    ];
    const live = new Set(jobs.map(j => jobKey(j.part, j.recordId, j.readId)));
    for (const key of [...refused.keys()]) if (!live.has(key)) refused.delete(key);   // 이미 들어갔거나 지워진 것의 간격은 잊는다
    for (const job of jobs) {
      const r = recordOf(job.recordId);
      if (!r || r.readId !== job.readId) continue;   // 지운 기록, 판독이 바뀐 기록: 다른 판독의 단계로 초안을 보내지 않도록 기기에 둔다
      const key = jobKey(job.part, job.recordId, job.readId);
      if (!resendDue(refused.get(key), now())) continue;
      try {
        if (job.part === "review") { if (await flushReview(r) === "sent") sent++; }
        else {
          for (const a of job.answers) await sendFollowup(r, a.resultEventId, a.satisfaction);
          for (const q of job.requests) await requestRepeatRelabel(r, q.resultEventId, q.comment);
          sent++;
        }
        refused.delete(key);
      } catch (e) {
        const verdict = resendVerdict(e);
        if (verdict === "unreachable") break;   // 서버에 닿지 않으면 이번 차례는 멈춘다
        if (verdict === "held") continue;       // 앱이 스스로 보류한 기록은 건너뛰고 뒤의 기록을 보낸다
        const { status, code } = e as { status?: number; code?: string };
        const before = refused.get(key), next = refusedAgain(before, now(), { status, code });
        refused.set(key, next);
        if (!before || before.status !== next.status || before.code !== next.code) report("review.resend", `${job.part} status=${status} code=${code ?? "-"} tries=${next.tries} pause=${Math.round(resendPause(next.tries) / 1000)}s`, { recordId: job.recordId, status });
      }
    }
    return sent;
  })().finally(() => { resending = null; });
  return resending;
}
