// 긴 글을 글자 수로 줄여 보여 주고 "더보기"로 펼친다 (S15P31E109-886: 둘러보기 글자 수 제한·더보기).
// 순수 함수라 React 없이 단위 시험을 한다(tests/domain.test.ts). 화면은 components/ClampText.tsx.
// 글자는 코드 포인트로 센다: 이모지(두 칸짜리 글자)를 반으로 자르지 않고, 풀어 쓴 자모(NFD)도 한 글자로 본다.

export type Clamped = {
  /** 접어 둔 모습: limit 글자까지 + "…" (줄일 게 없으면 글 전체) */
  text: string;
  /** limit 글자를 넘어서 줄였는가 = 더보기가 필요한가 */
  clipped: boolean;
  /** 펼친 모습: 앞뒤 공백만 뺀 글 전체 */
  full: string;
  /** 글자 수(공백 포함) */
  total: number;
};

export function clampText(raw: string | null | undefined, limit: number): Clamped {
  const full = (raw ?? "").normalize("NFC").trim();
  const chars = Array.from(full);
  const max = Math.max(1, Math.floor(Number.isFinite(limit) ? limit : 1));
  if (chars.length <= max) return { text: full, clipped: false, full, total: chars.length };
  return { text: `${chars.slice(0, max).join("").trimEnd()}…`, clipped: true, full, total: chars.length };
}
