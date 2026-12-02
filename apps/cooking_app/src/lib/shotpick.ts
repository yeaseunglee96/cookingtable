// S15P31E109-950 (QA 11/18: the egg post's steps 5 and 6 had the same photo). On Android the photo of a moment is the nearest key frame
// (expo-video-thumbnails asks MediaMetadataRetriever for OPTION_CLOSEST_SYNC), so in a video with key frames seconds apart two short steps
// can get the very same picture. The frames are told apart by their file size; a step takes its largest (sharpest) frame that no earlier
// step took, and only when every frame it could get was taken already does it keep the largest one (a repeated photo beats none).
export type Shot = { uri: string; size: number };
export function pickShot(shots: readonly Shot[], used: ReadonlySet<number>): Shot | null {
  if (!shots.length) return null;
  const bySize = [...shots].sort((a, b) => b.size - a.size);
  return bySize.find((x) => x.size > 0 && !used.has(x.size)) ?? bySize[0];
}
// more moments over the whole step, tried when the moments around its key all gave frames another step took (20%, 40%, 80% of the way through)
export function widerTimes(s: { start: number; end: number }): number[] {
  const len = s.end - s.start;
  return len > 0 ? [0.2, 0.4, 0.8].map((f) => Math.round((s.start + len * f) * 10) / 10) : [];
}
