// Whether a picked file at least says it is a video (S15P31E109-390). No React Native here, so it is unit tested;
// videocheck.ts then opens the file to be sure.
const EXT = /\.(mp4|m4v|mov|webm|3gp|mkv)$/i;
export const FORMATS = "MP4·MOV·WEBM";

export function claimsVideo(name?: string | null, mime?: string | null): boolean {
  if (mime && mime.startsWith("video/")) return true;
  return !!name && EXT.test(name);
}

/**
 * S15P31E109-895 (11/16 phone test: "열 수 없는 영상을 고르면 아무 안내 없이 홈으로 돌아감"): whether the length that came back for a video means it cannot be
 * opened. Media.duration answers the file's own length, else the picker's, else 0, so 0 is a video that neither opened nor came with a length. The analyze
 * screen asks as soon as it opens, so that is said then and there, and not only after the dish is named and 단계 나누기 is pressed (or, for a person who went
 * home meanwhile, never). The sample has its own length, and a run that has started makes this decision itself (analyze.tsx run).
 */
export function cannotBeOpened(o: { lengthS: number; sample: boolean; running: boolean }): boolean {
  return !o.sample && !o.running && !(o.lengthS > 0);
}
