// 홈 진행 카드가 서버에 분석 상태를 물을 때, 대답이 없으면 어떻게 보일지 (S15P31E109-938, QA 4회차 a3).
// 비행기 모드로 바꾸면 홈 위쪽 카드가 마지막으로 안 상태("분석 중 · 3/4 AI가 단계 나누기")를 그대로 띄우고 그림도 계속 돌았다.
// 연결이 없는데 진행 중처럼 보인 것이다. 이제 대답이 없으면 카드는 남기되 "인터넷 연결을 확인하는 중이에요 · 마지막 확인 hh:mm"이라고
// 사실대로 말하고 움직이지 않는 그림으로 바뀐다. 연결이 돌아오면 10초 안에 다시 물어 원래 카드로 돌아간다.
// React와 기기 기능 없이 단위 테스트한다(tests/homepoll.test.ts).
import type { AnalysisPhase } from "./durableAnalysis";
import { noAnswer } from "./netfail";

/** 상태 질문 하나를 기다리는 최대 시간(ms). 안드로이드 fetch는 연결이 끊긴 채 끝없이 기다릴 수 있어서, 넘으면 "대답 없음"으로 본다 */
export const HOME_STATUS_WAIT_MS = 15_000;
/** 분석이 진행 중일 때 다시 묻는 간격(ms) */
export const HOME_POLL_MS = 20_000;
/** 연결이 끊겼을 때 다시 묻는 간격(ms): 연결이 돌아오면 이 시간 안에 원래 카드로 돌아간다 */
export const HOME_OFFLINE_POLL_MS = 10_000;

/** 서버가 아직 일하는 단계(올리기·대기·분석·저장). 이때만 "진행 중"처럼 보이므로, 연결이 끊기면 그 표시를 멈춘다 */
export function isGoingPhase(phase: AnalysisPhase): boolean {
  return phase === "uploading" || phase === "queued" || phase === "analysing" || phase === "publishing";
}

/** 상태 질문이 실패했을 때: 대답이 아예 없었으면(연결 없음·시간 초과) 카드를 남기고 오프라인으로 표시, 서버가 거절했으면 예전처럼 카드를 내린다 */
export function afterStatusError(e: unknown): "offline" | "drop" {
  return noAnswer(e) ? "offline" : "drop";
}

type Netted = { recordId: string; owner: string; offline?: boolean };
/**
 * 대답이 없을 때 카드를 어떻게 둘지. 같은 계정·같은 분석의 카드가 이미 보이고 있었다면 그 카드를 오프라인으로 바꿔 남긴다.
 * 보이던 카드가 없거나(앱을 오프라인으로 켬) 다른 계정·다른 분석이면 null(카드 없음): 모르는 상태를 지어내지 않는다.
 * recordId를 모를 때(로그인 토큰을 오프라인이라 못 받음)는 계정만 맞으면 남긴다.
 */
export function cardWhenNoAnswer<T extends Netted>(prev: T | null, owner: string | null, recordId?: string): T | null {
  if (!prev || !owner || prev.owner !== owner) return null;
  if (recordId !== undefined && prev.recordId !== recordId) return null;
  return prev.offline ? prev : { ...prev, offline: true };
}

/** 몇 시 몇 분(기기 시각, 24시간) */
export function clockText(ms: number): string {
  const d = new Date(ms);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

/** 연결이 끊긴 진행 카드의 제목과 아랫줄. checkedAt은 서버가 마지막으로 대답한 시각(ms) */
export function offlineCardText(dish: string | undefined, checkedAt: number | null): { title: string; sub: string } {
  const name = dish || "오늘의 요리";
  return {
    title: `${name} 분석 상태를 지금은 확인할 수 없어요`,
    sub: checkedAt ? `인터넷 연결을 확인하는 중이에요 · 마지막 확인 ${clockText(checkedAt)}` : "인터넷 연결을 확인하는 중이에요",
  };
}

/** 카드가 다시 물을 간격(ms). 연결이 끊긴 카드는 10초마다(돌아오면 바로 알도록), 진행 중이면 20초마다, 끝난 카드는 묻지 않는다(null) */
export function homePollMs(card: { phase: AnalysisPhase; offline?: boolean } | null): number | null {
  if (!card) return null;
  if (card.offline) return HOME_OFFLINE_POLL_MS;
  return isGoingPhase(card.phase) ? HOME_POLL_MS : null;
}
