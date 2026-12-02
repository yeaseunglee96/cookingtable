// 보관된 원본 영상 받는 화면 (S15P31E109-938, 시안 B안): 막대·받은 양·남은 시간 문구. 순수 계산이라 시험(tests/originalfetch.test.ts)으로 본다.
// 받기는 serveroriginal.restoreVideo, 화면은 app/original.tsx. 남은 시간은 이번 받기에서 지금까지 받은 속도(받은 양 ÷ 지난 시간)로 잰다.
const MIB = 1048576;

/** 처음 이만큼(초)은 속도가 들쭉날쭉해서 남은 시간을 말하지 않는다 */
export const WARMUP_S = 3;

export const CALC_TEXT = "남은 시간을 계산하고 있어요";

/** 전체 크기: 받는 쪽이 알려 준 크기(Content-Length)가 있으면 그것, 없으면 서버 답의 size_bytes. 둘 다 모르면 0 */
export function totalOf(serverSize: number, reported: number): number {
  if (reported > 0) return reported;
  return serverSize > 0 ? serverSize : 0;
}

/** 막대 비율 0~1. 전체를 모르면 0 */
export function fraction(got: number, total: number): number {
  if (!(total > 0) || !(got > 0)) return 0;
  return Math.min(1, got / total);
}

function mb(bytes: number, small: boolean): string {
  const v = Math.max(0, bytes) / MIB;
  return small ? v.toFixed(1) : String(Math.round(v));
}

/** "21 / 36MB". 전체가 10MB보다 작으면 소수 한 자리. 전체를 모르면 받은 양만 "21MB" */
export function amountLine(got: number, total: number): string {
  if (!(total > 0)) return `${mb(got, got < 10 * MIB)}MB`;
  const small = total < 10 * MIB;
  return `${mb(Math.min(got, total), small)} / ${mb(total, small)}MB`;
}

/** 남은 초. 아직 말할 수 없으면 null(처음 WARMUP_S초, 받은 것이 없음, 전체를 모름) */
export function etaSeconds(got: number, total: number, elapsedS: number): number | null {
  if (!(total > 0) || !(got > 0) || !(elapsedS >= WARMUP_S)) return null;
  if (got >= total) return 0;
  const rate = got / elapsedS;   // 바이트/초
  return (total - got) / rate;
}

/** "약 20초 남았어요". 사람이 말하듯 반올림: 10초 미만은 "곧 끝나요", 1분 미만은 5초 단위로 올림, 그 위는 분 단위로 올림 */
export function remainLine(got: number, total: number, elapsedS: number): string {
  const left = etaSeconds(got, total, elapsedS);
  if (left === null || !Number.isFinite(left)) return CALC_TEXT;
  if (left <= 0) return "거의 다 받았어요";
  if (left < 10) return "곧 끝나요";
  if (left < 60) return `약 ${Math.ceil(left / 5) * 5}초 남았어요`;
  if (left < 90) return "약 1분 남았어요";
  const min = Math.ceil(left / 60);
  if (min < 60) return `약 ${min}분 남았어요`;
  const h = Math.floor(min / 60), m = min % 60;
  return `약 ${h}시간${m ? ` ${m}분` : ""} 남았어요`;
}

/** 가운데 설명. 요리 이름이 비면 "이 요리" */
export function whyLine(dish: string): string {
  const name = dish.trim() || "이 요리";
  return `이 휴대폰에는 ${name} 영상이 없어서\n서버에 보관된 원본을 받아 와요.`;
}
