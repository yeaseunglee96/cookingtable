// How a server analysis is drawn when it is not running (S15P31E109-895, 11/16 phone test). Two things were wrong for an analysis that stopped:
//  - the home card showed the green check that means "done" for a video that was not a cooking video (or whose analysis failed);
//  - the status screen showed its progress ring on "1/4 원본 영상 올리기" for it, because a stopped phase has no row (phaseRow -1) and the ring
//    clamped that to the first row.
// No React Native here, so it is unit tested (tests/analysisview.test.ts).
import type { ArtKind } from "../components/StageArt";
import type { AnalysisPhase } from "./durableAnalysis";

/** the small picture on the home card for a server analysis: a stopped one is a warning, never the green check that means done */
export function phaseArt(phase: AnalysisPhase): ArtKind {
  switch (phase) {
    case "uploading": return "upload";
    case "queued": return "queue";
    case "analysing": return "read";
    case "publishing": return "save";
    case "failed": case "cancelled": return "warn";
    default: return "done";   // ready, awaiting_steps
  }
}

/**
 * The status screen's line for a stopped analysis (failed, not a cooking video, cancelled): the first sentence is the headline and the rest,
 * if there is any, is said under it in smaller type ("요리 영상이 아니에요" / "요리하는 모습이 담긴 영상을 골라 주세요").
 */
export function stoppedLines(stage: string): { title: string; body: string } {
  const cut = stage.indexOf(". ");
  return cut > 0 ? { title: stage.slice(0, cut), body: stage.slice(cut + 2) } : { title: stage, body: "" };
}
