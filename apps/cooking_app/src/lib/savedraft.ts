// 작성 중인 초안(draft)을 '내 요리'(data.records) 기록으로 옮기는 한 가지 방법 (S15P31E109-938, QA 4회차 이예승 13:35 "큰 문제").
// 전에는 레시피 카드 화면(app/card.tsx)의 "내 요리에 저장하기"만 기록을 만들었다. 단계 확인 화면(app/result.tsx)의 "마치기"는 저장 없이
// 홈으로 나가거나 카드로 보내기만 해서, 검수를 끝낸 사람은 '내 요리'에서 요리를 찾지 못했고 홈에는 "단계 이어서 하기"가 남았다.
// 이제 두 화면이 이 함수를 같이 쓴다: 영상 보관 → 점수 계산 → 기록 저장(실패하면 영상을 지움) → 초안 정리 → 서버 보내기 줄에 넣기.
// 이미 '내 요리'에 있는 기록의 초안이면 새 기록을 만들지 않고 그 기록의 단계를 갱신한다(중복 기록 금지).
// 견본(sample)을 저장할지는 부르는 쪽이 정한다: 결과 화면의 "마치기"는 견본을 저장하지 않고(lib/reviewsave.ts saveOnFinish), 카드 화면은 전처럼 저장한다.
// 기기·저장소 함수는 밖에서 넣어 주므로(SaveIO) React 없이 단위 테스트한다(tests/savedraft.test.ts).
import { emptyInfo, fixes, POINTS } from "./domain";
import type { Rec } from "./types";

export type SaveIO = {
  putVideo: (id: string, uri: string) => Promise<unknown>;
  deleteVideo: (id: string) => Promise<unknown>;
  saveRecord: (r: Rec, points: number) => Promise<{ title: string; points: number }[]>;
  updateRecord: (id: string, patch: Partial<Rec>) => Promise<boolean>;
  /** 초안을 비운다(홈의 "단계 이어서 하기" 카드도 사라진다) */
  clearDraft: () => void;
  /** 팀 서버로 보내기(연결되지 않았으면 아무것도 안 함). 기다리지 않는다 */
  syncToService: (id: string) => Promise<string>;
};

export type SaveOutcome =
  | { kind: "saved"; id: string; gain: number; synced: Promise<string> }   // 새 기록을 만들었다
  | { kind: "updated"; id: string; synced: Promise<string> }               // 이미 있던 기록을 갱신했다
  | { kind: "failed"; reason: "no-video" | "video" | "record" };

/** 레시피 카드 화면이 초안에서 처음 만드는 기록의 모양: 카드 정보(없으면 빈 칸), 학습 사용(견본만 아님), 공유 표시(없으면 기본값), 표지 */
export function recordFromDraft(draft: Rec, markDefault: boolean): Rec {
  return { ...draft, info: draft.info ?? emptyInfo(), train: !draft.sample, mark: draft.mark ?? markDefault, cover: draft.cover, coverPhoto: draft.coverPhoto };
}

/** 새 기록을 저장할 때 받는 점수: 영상 + (고친 단계가 있으면) 수정 + (공유 표시면) 표시 */
export function savePoints(r: Rec): number {
  return POINTS.video + (fixes(r) ? POINTS.fix : 0) + (r.mark ? POINTS.mark : 0);
}

/** 이미 있는 기록을 초안으로 다시 확인했을 때 기록에 옮길 것: 단계와 확인 방식, 요리 이름 */
export function patchFromDraft(draft: Rec): Partial<Rec> {
  return { steps: draft.steps, confirmMode: draft.confirmMode, dish: draft.dish };
}

/**
 * 초안을 '내 요리'에 저장한다. `rec`은 저장할 기록(카드 화면은 사람이 고친 정보를 얹은 것, 결과 화면은 recordFromDraft),
 * `uri`는 초안의 영상, `records`는 지금 기록장. 실패하면 초안은 그대로 둔다(다시 누를 수 있게).
 */
export async function saveDraftToMine(rec: Rec, uri: string | null, records: readonly { id: string }[], io: SaveIO): Promise<SaveOutcome> {
  if (records.some((r) => r.id === rec.id)) {
    if (!(await io.updateRecord(rec.id, patchFromDraft(rec)))) return { kind: "failed", reason: "record" };
    io.clearDraft();
    return { kind: "updated", id: rec.id, synced: io.syncToService(rec.id) };
  }
  if (!uri) return { kind: "failed", reason: "no-video" };
  const toSave: Rec = { ...rec, train: !rec.sample };
  try { await io.putVideo(rec.id, uri); } catch { return { kind: "failed", reason: "video" }; }
  const base = savePoints(toSave);
  let earned: { points: number }[];
  // -511: "저장했어요" only once the record is really on the phone
  try { earned = await io.saveRecord(toSave, base); } catch { await io.deleteVideo(rec.id).catch(() => {}); return { kind: "failed", reason: "record" }; }
  io.clearDraft();
  return { kind: "saved", id: rec.id, gain: base + earned.reduce((n, b) => n + b.points, 0), synced: io.syncToService(rec.id) };
}
