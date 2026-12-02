// 완성된 결과물 피드백의 저장과 보내기 (S15P31E109-539). contentfeedbackcore.ts decides; this keeps the waiting answers on
// the phone and makes the call. An answer is saved first and sent after, so it is not lost when the phone is offline, the
// person is not logged in, or the record reaches the server a moment later.
import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import { call } from "./appsvc";
import { addAnswered, afterTry, body, clean, EMPTY, feedbackId, outcomeOf, queued, readAnswered, type Answer, type Channel, type Pending, type State } from "./contentfeedbackcore";
import type { Rec } from "./types";

const KEY = "cooking-content-feedback-v1";
const ANSWERED_KEY = "cooking-content-feedback-answered-v1";   // S15P31E109-886: which record tabs were answered (answeredKey), apart from the waiting queue

async function load(): Promise<State> {
  try {
    const v = JSON.parse((await AsyncStorage.getItem(KEY)) || "null");
    return v && Array.isArray(v.pending) ? v : EMPTY;
  } catch { return EMPTY; }
}
async function save(s: State) {
  try { await AsyncStorage.setItem(KEY, JSON.stringify(s)); } catch { /* storage blocked: this answer is sent once, now */ }
}

/** the record tabs answered on this phone, as answeredKey strings (empty when nothing was kept or the storage is blocked) */
export async function loadAnswered(): Promise<string[]> {
  try { return readAnswered(JSON.parse((await AsyncStorage.getItem(ANSWERED_KEY)) || "null")); } catch { return []; }
}
let writing: Promise<unknown> = Promise.resolve();   // one write at a time, so two quick answers both stay in the list
/** remember that this record tab was answered; done before the answer is queued or sent, so the question stays gone even when the phone is offline */
export function markAnswered(recId: string, channel: Channel): Promise<string[]> {
  const next = writing.then(async () => {
    const list = addAnswered(await loadAnswered(), recId, channel);
    try { await AsyncStorage.setItem(ANSWERED_KEY, JSON.stringify(list)); } catch { /* storage blocked: the screen still hides the row until it is closed */ }
    return list;
  });
  writing = next.catch(() => 0);
  return next;
}

const post = (r: Rec, p: Pending, withSteps: boolean) =>
  call(`/records/${encodeURIComponent(r.id)}/content-feedback`, { method: "POST", body: JSON.stringify(body(p, r, Constants.expoConfig?.version ?? null, withSteps)) });

let running: Promise<number> | null = null;
/** sends every waiting answer; returns how many went */
export function flushFeedback(recordOf: (id: string) => Rec | undefined): Promise<number> {
  if (running) return running;
  running = (async () => {
    let s = await load(), sent = 0;
    for (const p of s.pending) {
      const r = recordOf(p.recId);
      if (!r) { s = afterTry(s, p.id, "drop", new Date()); continue; }   // the record was deleted: its feedback goes with it
      try {
        await post(r, p, true);
        s = afterTry(s, p.id, "sent", new Date()); sent++;
      } catch (e) {
        let o = outcomeOf(Number((e as { status?: number }).status ?? 0));
        // the steps were edited since the server last saw them: the answer still counts without the step numbers
        if (o === "nosteps") { try { await post(r, p, false); o = "sent"; sent++; } catch { o = "drop"; } }
        s = afterTry(s, p.id, o, new Date());
      }
    }
    await save(s);
    return sent;
  })().finally(() => { running = null; });
  return running;
}

/** the person answered: keep it, then try to send it (and anything still waiting) */
export async function giveFeedback(rec: Rec, answer: Answer, recordOf: (id: string) => Rec | undefined) {
  await markAnswered(rec.id, answer.channel);   // first of all: one answer per tab of a record, whatever happens to the sending below
  if (running) await running.catch(() => 0);   // a send in progress would save over this answer
  const at = new Date();
  const p = { id: feedbackId(at, Math.random().toString(36).slice(2, 10)), recId: rec.id, at: at.toISOString(), answer: clean(answer, rec.steps.length) };
  await save(queued(await load(), p));
  return flushFeedback(recordOf).catch(() => 0);
}
