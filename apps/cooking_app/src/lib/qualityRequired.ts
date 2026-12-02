import type { Rec } from "./types";
import type { RatingInput } from "./readtrail";

// 미응답·옛 건너뛰기 기록은 완료가 아니다. 낮은 점수도 같은 제출 조건을 만족한다.
export const needsQuality = (r: Pick<Rec, "origin" | "sample">) => r.origin === "read" && !r.sample;
export const completeQuality = (input: RatingInput | undefined) => input?.rating_schema === "segment_label_v1" && input.scale === 5
  && [input.segment_score, input.label_score].every(x => Number.isInteger(x) && Number(x) >= 1 && Number(x) <= 5);

// S15P31E109-886: a result that was rated is not asked about again. The screen says 평가 완료 with the latest scores and offers 다시 평가하기, which opens
// the sheet once more. The server keeps every rating (rating again adds a row, V12; the research history stays), so this only chooses what the
// screen shows: the latest rating. The two qualities are shown one by one and never averaged into one number (ratingcore.qualityInput keeps them apart).
export type RatedLine = { segment: number; label: number; text: string; spoken: string; again: string };
export function ratedLine(input: RatingInput | undefined): RatedLine | null {
  if (!input || !completeQuality(input)) return null;
  const segment = Number(input.segment_score), label = Number(input.label_score);
  return {
    segment, label,
    text: `평가 완료 · 구간 ★${segment} · 라벨링 ★${label}`,
    spoken: `평가 완료, 구간 품질 ${segment}점, 라벨링 품질 ${label}점`,
    again: "다시 평가하기",
  };
}

/**
 * What the rating row under the result's steps shows. `saved` is the latest rating kept on the phone for this result: undefined while it is still being
 * read (nothing is drawn, so an open prompt never flashes on a result that was rated), null when there is none (the prompt), else the rating (the line).
 * An old single score is not 평가 완료: only both qualities count (completeQuality).
 */
export type RatingRowView = { kind: "wait" } | { kind: "ask"; button: string } | { kind: "rated"; line: RatedLine };
export function ratingRowView(saved: RatingInput | null | undefined): RatingRowView {
  if (saved === undefined) return { kind: "wait" };
  const line = ratedLine(saved ?? undefined);
  return line ? { kind: "rated", line } : { kind: "ask", button: "구간·라벨링 품질 평가" };
}
