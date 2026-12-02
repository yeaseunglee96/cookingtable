import { confirmedInfo, emptyInfo } from "./domain";
// 숏폼에 쓸 장면 묶음 (S15P31E109-534). The phone's short used to be one photo per step slowly zooming ("frozen"). Now every step
// sends a burst of frames taken from the real video around the step's key moment (16 frames 0.125 s apart = about 2 s of real
// motion) and the server turns the burst into a moving clip. This file is the pure part: which moments to take, how to crop,
// and how to stay under the upload limit. No React, no device APIs, so it is unit tested.
import { keyTime } from "./domain";
import { toneOf, type Tone } from "./stylecore";
import type { Rec, Step } from "./types";

// -531: 8 frames a second blended up to 30 showed every movement twice (a see-through spatula). 15 a second of real frames, no blending
export const BURST = { frames: 24, gap: 1 / 15, maxSteps: 10 } as const;

// frames are cut to the shape the picture area of the style has: the full 9:16 screen, except the polaroid look (S15P31E109-747), whose
// footage sits in the square 600x600 photo box of the card. The server crops again if the shapes ever differ (an older app's frames too).
export const FRAME_ASPECT: Record<Tone, number> = { retro: 9 / 16, magazine: 9 / 16, neon: 9 / 16, counter: 9 / 16, sticker: 9 / 16, polaroid: 1, timeline: 9 / 16, wide: 9 / 16 };
// the same for a saved or passed name: an older style name (speed ...) is read as the design it became
export const frameAspect = (tone: unknown): number => FRAME_ASPECT[toneOf(tone)];
export const MAX_FRAME_HEIGHT = 1280;   // the short is 720x1280: more pixels than this are never shown
export const MAX_FRAME_WIDTH = 4096;    // a generous finite box: Android's thumbnail call scales a frame to fit it, and a missing limit is a huge number there
export const FRAME_QUALITY = 0.85;      // JPEG quality (-531: 0.6 showed blocky detail in the short); a 9:16 frame is then about 90-130 KB, 160 frames well under the 45 MB publish limit
export const UPLOAD_BUDGET = 36 * 1024 * 1024;   // the nginx limit for /publish/ is 45 MB, the server's is 60 MB (-531: 24 frames a step)

const round3 = (x: number) => Math.round(x * 1000) / 1000;
const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x));

// the seconds (3 decimals) of one step's frames, in play order: `frames` moments `gap` apart, centred on the step's key moment
// (keyTime), and kept inside the step (a little away from its cut) and inside the video. A step too short for a full burst gets
// as many frames as fit, a very short one a single frame (the server then makes a still).
export function burstTimes(step: Pick<Step, "start" | "end" | "key">, duration: number, o: { frames: number; gap: number } = BURST): number[] {
  const len = step.end - step.start;
  const margin = Math.min(0.2, Math.max(0, len) / 4);
  const lo = step.start + margin, hi = Math.min(step.end, duration > 0 ? duration - 0.1 : step.end) - margin;
  const key = keyTime(step as Step);
  if (!(hi > lo)) return [round3(Math.max(0, clamp(key, Math.min(lo, hi), Math.max(lo, hi))))];
  const n = Math.max(1, Math.min(o.frames, Math.floor((hi - lo) / o.gap + 1e-9) + 1));
  const span = (n - 1) * o.gap;
  const first = clamp(key - span / 2, lo, hi - span);
  return Array.from({ length: n }, (_, i) => round3(Math.max(0, first + i * o.gap)));
}

// the part of a w x h frame to keep so that it has the shape `aspect` (width / height): a centred crop, or null when it already fits
export function cropRect(w: number, h: number, aspect: number): { originX: number; originY: number; width: number; height: number } | null {
  if (!(w > 0 && h > 0 && aspect > 0)) return null;
  const cur = w / h;
  if (Math.abs(cur - aspect) / aspect < 0.01) return null;
  if (cur > aspect) {
    const nw = Math.max(1, Math.round(h * aspect));
    return { originX: Math.floor((w - nw) / 2), originY: 0, width: nw, height: h };
  }
  const nh = Math.max(1, Math.round(w / aspect));
  return { originX: 0, originY: Math.floor((h - nh) / 2), width: w, height: nh };
}

// `k` evenly spaced indices out of n (the first and the last included when k >= 2); one index = the middle one
export function evenly(n: number, k: number): number[] {
  if (n <= 0 || k <= 0) return [];
  if (k >= n) return Array.from({ length: n }, (_, i) => i);
  if (k === 1) return [Math.floor((n - 1) / 2)];
  return Array.from({ length: k }, (_, j) => Math.round((j * (n - 1)) / (k - 1)));
}

// Which frames of each step to send so that the whole upload stays within `budget` bytes. sizes[step][frame] = bytes.
// Everything fits: all frames. Otherwise every step keeps the same share of its frames (evenly spaced, at least `min`);
// if even that is too much the steps from the end keep a single frame (the server makes a still of it) until it fits.
export function keepWithin(sizes: number[][], budget: number, min = 4): number[][] {
  const total = (keep: number[][]) => keep.reduce((a, idx, s) => a + idx.reduce((b, i) => b + (sizes[s][i] ?? 0), 0), 0);
  let keep = sizes.map((z) => evenly(z.length, z.length));
  if (total(keep) <= budget) return keep;
  const all = sizes.reduce((a, z) => a + z.reduce((b, x) => b + x, 0), 0);
  const ratio = all > 0 ? budget / all : 1;
  keep = sizes.map((z) => evenly(z.length, Math.min(z.length, Math.max(min, Math.floor(z.length * ratio)))));
  for (let s = sizes.length - 1; s >= 0 && total(keep) > budget; s--) keep[s] = evenly(sizes[s].length, Math.min(1, sizes[s].length));
  return keep;
}

// "3 / 8 단계" style progress text for the extraction
export const pickingText = (done: number, total: number) => `영상에서 장면을 고르는 중… ${done}/${total}단계`;
export const uploadText = (sent: number, total: number) => (total > 0 && sent < total ? `올리는 중… ${Math.min(99, Math.floor((sent / total) * 100))}%` : "서버에서 숏폼을 만드는 중… (20~40초)");

// what the server may use besides the frames and the step names: all of it is already on the record
export function shortExtras(rec: Pick<Rec, "info" | "date">, steps: Pick<Step, "start">[]) {
  const info = confirmedInfo(rec.info || emptyInfo());
  return {
    level: (info?.level ?? "").trim().slice(0, 20),
    serv: (info?.serv ?? "").trim().slice(0, 20),
    date: /^\d{4}-\d{2}-\d{2}$/.test(rec.date ?? "") ? rec.date : "",
    at: steps.map((s) => String(Math.max(0, Math.round(s.start)))),
    note: (info?.note ?? "").trim().slice(0, 40),   // the person's own one-line intro; empty = the style writes the opening line
  };
}

// -531: where in a step its clip is taken. A fixed point (the key moment, or 60 % in) showed an empty pan for "팬에 기름 두르기",
// which reads as a frozen video. The phone looks at `n` candidate moments spread over the step, each as two tiny frames `pair` s
// apart; the server (POST /publish/short/probe) answers which one moves the most, and the burst is taken around it.
export const PROBE = { candidates: 10, pair: 0.4, width: 96, height: 170, quality: 0.6 } as const;
export function probeCenters(step: Pick<Step, "start" | "end">, duration: number, o: { candidates: number; pair: number } = PROBE): number[] {
  const end = Math.min(step.end, duration > 0 ? duration - 0.1 : step.end);
  // only the first three quarters of the step: its last part is often already the next action (11-10 불고기: "팬에 기름 두르기"
  // got the vegetables going in). The start stays in: that is where the oil was poured (cutting the first 10 % left an empty pan)
  const len = end - step.start;
  const lo = step.start + 0.2, hi = Math.min(end - 0.2, step.start + len * 0.75) - o.pair;
  if (!(hi > lo)) return [];
  if (o.candidates <= 1) return [round3((lo + hi) / 2)];
  return Array.from({ length: o.candidates }, (_, i) => round3(lo + ((hi - lo) * i) / (o.candidates - 1)));
}
// the steps with each one's key moved to its busiest candidate (the middle of its pair); steps without an answer keep theirs
export function withBusiest<T extends Pick<Step, "start" | "end" | "key">>(steps: T[], centers: number[][], best: number[] | null | undefined, pair: number = PROBE.pair): T[] {
  return steps.map((s, i) => {
    const c = centers[i]?.[best?.[i] ?? -1];
    // the burst starts where the movement starts (a burst centred there was half the still moment before it)
    return c == null ? s : { ...s, key: round3(c + ((BURST.frames - 1) * BURST.gap) / 2) };
  });
}
