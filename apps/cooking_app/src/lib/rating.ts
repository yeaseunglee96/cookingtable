// 평가 모달의 저장과 보내기 (S15P31E109-528). ratingcore.ts decides; this keeps the state on the phone and makes the call.
// The stamp (time + nonce) is made once, when the person answers, and kept; every retry calls sendRating with that same
// stamp, so the same client_rating_id goes out and the server keeps one rating (checked on !419: 200 duplicate).
import AsyncStorage from "@react-native-async-storage/async-storage";
import { accessToken } from "./auth";
import { sendRating } from "./appsvc";
import { answered, outcomeOf, ready, resultRatingKey, tokenSubject, type RatingState } from "./ratingcore";
import { ratingStamp, type RatingInput } from "./readtrail";
import type { Rec } from "./types";

const KEY = "cooking-rating-v1";

let serial: Promise<unknown> = Promise.resolve();
function exclusive<T>(work: () => Promise<T>): Promise<T> {
  const next = serial.then(work, work);
  serial = next.catch(() => {});
  return next;
}
async function load(): Promise<RatingState> {
  const raw = await AsyncStorage.getItem(KEY);
  if (!raw) return { asked: [], pending: [] };
  const v = JSON.parse(raw);
  if (!v || !Array.isArray(v.asked) || !Array.isArray(v.pending)) throw new Error("저장된 평가를 읽을 수 없어요");
  return v;
}
async function save(s: RatingState) {
  await AsyncStorage.setItem(KEY, JSON.stringify(s));
}

export const askedIds = async () => (await load()).asked;

/** the person answered (input) or skipped (no input): 이번 분석 결과에는 자동으로 다시 묻지 않고; keep the answer to send */
export async function answer(recId: string, input?: RatingInput, snapshot?: Rec) {
  return exclusive(async () => {
  const s = await load();
  const stamp = ratingStamp();
  const ownerSubject = snapshot?.readOwnerSubject ?? tokenSubject(await accessToken());
  const key = snapshot ? resultRatingKey(snapshot) : recId;
  const next = answered(s, recId, input ? { input, resultKey: key, ownerSubject, ...(snapshot ? { snapshot: { id: snapshot.id, readId: snapshot.readId, origin: snapshot.origin, firstSteps: snapshot.firstSteps, made: snapshot.made, postVer: snapshot.postVer, readModel: snapshot.readModel, stepRev: snapshot.stepRev, steps: snapshot.steps.map(({ label, start, end }) => ({ label, start, end })) } } : {}), at: stamp.at.toISOString(), nonce: stamp.nonce } : undefined);
  next.asked = [...new Set([...s.asked, key])].slice(-500);
  if (input) next.responses = [...(s.responses ?? []).filter(x => x.resultKey !== key || x.ownerSubject !== ownerSubject), { resultKey: key, ownerSubject, input, at: stamp.at.toISOString() }].slice(-500);
  else next.responses = s.responses;
  await save(next);
  });
}

let running: Promise<number> | null = null;
/** sends every waiting rating whose record is already on the server; returns how many went */
export function flushRatings(recordOf: (id: string) => Rec | undefined): Promise<number> {
  if (running) return running;
  running = exclusive(async () => {
    let s = await load(), sent = 0;
    const token = await accessToken();
    const ownerSubject = tokenSubject(token);
    for (const p of s.pending) {
      if (!ownerSubject || !p.ownerSubject || p.ownerSubject !== ownerSubject) continue;
      const r = recordOf(p.recId);
      if (!r) continue;   // 결과 화면에서는 아직 기록 저장 전일 수 있어 평가를 보존한다
      if (!ready(r)) continue;
      try {
        await sendRating(p.snapshot ? { ...r, ...p.snapshot, stepRev: p.snapshot.stepRev } : r, p.input, { at: new Date(p.at), nonce: p.nonce }, token);
        s = { ...s, pending: s.pending.filter(x => x !== p) }; sent++;
      } catch (e) {
        const outcome = outcomeOf(Number((e as { status?: number }).status ?? 0));
        if (outcome === "drop") continue; // 권한/버전 거절도 로컬 원본을 버리지 않는다
        // 서버·네트워크 장애에서는 같은 ID로 보존한다. 횟수만으로 사용자 평가를 버리지 않는다.
      }
    }
    await save(s);
    return sent;
  }).finally(() => { running = null; });
  return running;
}

/** 기기에 보존한 원본 점수만 보여 준다. 서버 접수 성공으로 바꾸어 표시하지 않는다. */
export async function savedQuality(r: Pick<Rec, "id" | "readId">): Promise<RatingInput | undefined> {
  const subject = tokenSubject(await accessToken());
  return (await load()).responses?.find(x => x.resultKey === resultRatingKey(r) && x.ownerSubject === subject)?.input;
}
