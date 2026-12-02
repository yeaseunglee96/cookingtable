// Video facts the app needs from a local file: its length and one small photo per step.
// Native uses expo-video / expo-video-thumbnails; web draws frames from a hidden <video>.
import { pickShot, widerTimes, type Shot } from "./shotpick";
import { File } from "expo-file-system";
import { createVideoPlayer, type VideoPlayer } from "expo-video";
import * as VideoThumbnails from "expo-video-thumbnails";
import { Image, Platform } from "react-native";
import { COVER, coverFits } from "./cover";
import { laplacianVariance } from "./sharp";
import { burstTimes, cropRect, evenly, FRAME_QUALITY, MAX_FRAME_HEIGHT, MAX_FRAME_WIDTH, PROBE } from "./shortframes";
import { FRAME_LIMIT_MS, FRAMES_AT_ONCE, inTurns, within } from "./waitcore";

function webVideo(uri: string): Promise<HTMLVideoElement | null> {
  return new Promise((resolve) => {
    const v = document.createElement("video");
    v.muted = true; v.playsInline = true; v.preload = "auto"; v.src = uri;
    v.onloadedmetadata = () => {
      // MediaRecorder WebM files can report Infinity until the end has been read
      if (isFinite(v.duration)) return resolve(v);
      v.currentTime = 1e9;
      v.ontimeupdate = () => { v.ontimeupdate = null; v.currentTime = 0; resolve(v); };
    };
    v.onerror = () => resolve(null);
  });
}

// seconds, read from the file itself; `hint` (from the picker or the recording clock) only when reading fails,
// because pickers disagree on units (milliseconds on native, seconds on web)
export async function duration(uri: string, hint?: number | null): Promise<number> {
  const d = await measure(uri).catch(() => 0);
  return d > 0 ? d : hint && hint > 0 ? hint : 0;
}
async function measure(uri: string): Promise<number> {
  if (Platform.OS === "web") return (await webVideo(uri))?.duration || 0;
  const p = createVideoPlayer(uri);
  try {
    return await new Promise<number>((resolve) => {
      const t = setTimeout(() => resolve(p.duration || 0), 8000);
      p.addListener("sourceLoad", (e) => { clearTimeout(t); resolve(e.duration); });
    });
  } finally {
    p.release();
  }
}

// one JPEG per requested time (seconds); "" where a frame could not be taken
// quality: JPEG quality on the phone (the photos are full size there); step reading sends ~100 frames, so it asks for less
export async function thumbs(uri: string, times: number[], onProgress?: (done: number, total: number) => void, quality = 0.6): Promise<string[]> {
  let done = 0;
  const tick = () => onProgress?.(++done, times.length);
  if (Platform.OS !== "web") {
    // -694 (QA C-07): a few at a time, and a frame that does not come back in FRAME_LIMIT_MS counts as missing ("")
    return inTurns(times, FRAMES_AT_ONCE, (t) => within(VideoThumbnails.getThumbnailAsync(uri, { time: Math.round(t * 1000), quality }), FRAME_LIMIT_MS)
      .then((r) => r.uri, () => "").finally(tick));
  }
  const v = await webVideo(uri);
  if (!v) return times.map(() => "");
  const out: string[] = [];
  for (const t of times) {
    await new Promise<void>((r) => { v.onseeked = () => r(); v.currentTime = Math.min(t, Math.max(0, v.duration - 0.1)); });
    const c = document.createElement("canvas");
    c.width = 480; c.height = Math.round(480 * (v.videoHeight / v.videoWidth || 0.75));
    try { c.getContext("2d")!.drawImage(v, 0, 0, c.width, c.height); out.push(c.toDataURL("image/jpeg", 0.75)); } catch { out.push(""); }
    tick();
  }
  return out;
}

// The photo for each step (S15P31E109-342). Blog/SNS cards print these large, and one frame at a fixed moment was often
// caught mid-stir (motion blur) or saved small and heavily compressed. So: try a few moments around the step's key time,
// keep the sharpest, and save it at a higher quality.
//   phone: full video resolution; sharpness = JPEG size at the same quality (a blurred frame has less detail and compresses smaller)
//   web: 720 px wide (records live in browser storage); sharpness = variance of a Laplacian filter on a small grey copy
const TRY = [-1.2, -0.6, 0, 0.6, 1.2];
function candidates(s: { start: number; end: number }, key: number) {
  const lo = s.start + Math.min(0.3, (s.end - s.start) / 4), hi = s.end - Math.min(0.3, (s.end - s.start) / 4);
  return [...new Set(TRY.map((d) => Math.round(Math.min(hi, Math.max(lo, key + d)) * 10) / 10))];
}
export async function stepShots<T extends { start: number; end: number }>(uri: string, steps: T[], key: (s: T) => number,
                                onProgress?: (done: number, total: number) => void): Promise<string[]> {
  const out: string[] = [];
  const v = Platform.OS === "web" ? await webVideo(uri) : null;
  const used = new Set<number>();   // -950: sizes of the frames earlier steps took (lib/shotpick.ts)
  for (const s of steps) {
    const times = candidates(s, key(s));
    out.push(Platform.OS === "web" ? (v ? await sharpestWeb(v, times) : "") : await sharpestNative(uri, times, used, s));
    onProgress?.(out.length, steps.length);
  }
  return out;
}
async function frames(uri: string, times: number[]): Promise<Shot[]> {
  const got: Shot[] = [];
  for (const t of times) {
    const r = await VideoThumbnails.getThumbnailAsync(uri, { time: Math.round(t * 1000), quality: 0.9 }).catch(() => null);
    if (!r) continue;
    let size = 0;
    try { size = new File(r.uri).size ?? 0; } catch { /* unknown size: still usable */ }
    got.push({ uri: r.uri, size });
  }
  return got;
}
async function sharpestNative(uri: string, times: number[], used: Set<number>, s: { start: number; end: number }): Promise<string> {
  let shots = await frames(uri, times);
  if (shots.length && shots.every((x) => used.has(x.size))) shots = [...shots, ...(await frames(uri, widerTimes(s)))];
  const best = pickShot(shots, used);
  if (!best) return "";
  if (best.size > 0) used.add(best.size);
  return best.uri;
}
async function sharpestWeb(v: HTMLVideoElement, times: number[]): Promise<string> {
  const W = Math.min(720, v.videoWidth || 720), H = Math.round(W * (v.videoHeight / v.videoWidth || 0.75));
  const big = document.createElement("canvas"), small = document.createElement("canvas");
  big.width = W; big.height = H; small.width = 160; small.height = Math.round(160 * H / W);
  let best = "", most = -1;
  for (const t of times) {
    await new Promise<void>((r) => { v.onseeked = () => r(); v.currentTime = Math.min(t, Math.max(0, v.duration - 0.1)); });
    try {
      big.getContext("2d")!.drawImage(v, 0, 0, W, H);
      const g = small.getContext("2d", { willReadFrequently: true })!;
      g.drawImage(v, 0, 0, small.width, small.height);
      const score = laplacianVariance(g.getImageData(0, 0, small.width, small.height));
      if (score > most) { most = score; best = big.toDataURL("image/jpeg", 0.85); }
    } catch { /* a frame that cannot be drawn is skipped */ }
  }
  return best;
}

// ---------- 숏폼 장면 묶음 (S15P31E109-534) ----------
// For the moving short every step needs a burst of REAL frames around its key moment: 16 pictures 0.125 s apart. Which moments
// and how to crop them is in shortframes.ts (unit tested); this is the device part.
//   phone: expo-video's generateThumbnailsAsync gives exact frames (and shrinks them natively); expo-image-manipulator crops each to
//          the shape of the style's picture area and saves a JPEG. expo-video-thumbnails on Android only returns the nearest KEY
//          frame (about one picture a second), so a burst taken with it is the same two or three pictures; it stays the fallback
//          (an app build without the manipulator, or a step the exact way failed on), and the repeated pictures are dropped.
//   web: the frames are drawn from the hidden <video> after seeking (exact), cropped the same way.
type Manip = typeof import("expo-image-manipulator");
let manip: Manip | null | undefined;
// loaded lazily, like expo-notifications in remind.ts: an app build that lacks this native module falls back instead of failing at startup
function manipulator(): Manip | null {
  if (manip !== undefined) return manip;
  try { manip = require("expo-image-manipulator") as Manip; } catch { manip = null; }
  return manip;
}

export type BurstOpts = { aspect: number; quality?: number; onProgress?: (done: number, total: number) => void };

/** per step, the frames of its burst in play order (data: URLs on the web, file URIs on the phone); [] where none could be taken */
export async function stepBursts(uri: string, steps: { start: number; end: number; key?: number }[], duration: number, o: BurstOpts): Promise<string[][]> {
  const times = steps.map((s) => burstTimes(s, duration));
  const q = o.quality ?? FRAME_QUALITY;
  return Platform.OS === "web" ? webBursts(uri, times, q, o) : nativeBursts(uri, times, q, o);
}

async function webBursts(uri: string, times: number[][], q: number, o: BurstOpts): Promise<string[][]> {
  const v = await webVideo(uri);
  if (!v) return times.map(() => []);
  const crop = cropRect(v.videoWidth, v.videoHeight, o.aspect);
  const sw = crop?.width ?? v.videoWidth, sh = crop?.height ?? v.videoHeight, sx = crop?.originX ?? 0, sy = crop?.originY ?? 0;
  const k = Math.min(1, MAX_FRAME_HEIGHT / Math.max(1, sh)), dw = Math.max(1, Math.round(sw * k)), dh = Math.max(1, Math.round(sh * k));
  const c = document.createElement("canvas");
  c.width = dw; c.height = dh;
  const g = c.getContext("2d")!;
  const out: string[][] = [];
  for (let s = 0; s < times.length; s++) {
    const frames: string[] = [];
    for (const t of times[s]) {
      // a seek that lands where the video already is may not fire "seeked": do not wait for ever
      await new Promise<void>((r) => { const to = setTimeout(r, 3000); v.onseeked = () => { clearTimeout(to); r(); }; v.currentTime = Math.min(t, Math.max(0, v.duration - 0.1)); });
      try { g.drawImage(v, sx, sy, sw, sh, 0, 0, dw, dh); frames.push(c.toDataURL("image/jpeg", q)); } catch { /* a frame that cannot be drawn is skipped */ }
    }
    out.push(frames);
    o.onProgress?.(s + 1, times.length);
  }
  return out;
}

async function nativeBursts(uri: string, times: number[][], q: number, o: BurstOpts): Promise<string[][]> {
  const M = manipulator();
  let player: VideoPlayer | null = null;
  if (M) { try { player = createVideoPlayer(uri); } catch { player = null; } }
  const out: string[][] = [];
  try {
    for (let s = 0; s < times.length; s++) {
      let frames: string[] = [];
      if (M && player) frames = await exactFrames(M, player, times[s], q, o.aspect).catch(() => []);
      if (frames.length < Math.min(2, times[s].length)) frames = await keyFrames(uri, times[s], q);   // the exact way is not possible here: the nearest key frames
      out.push(frames);
      o.onProgress?.(s + 1, times.length);
    }
  } finally {
    try { player?.release(); } catch { /* already released */ }
  }
  return out;
}

// Four pictures at a time: every thumbnail is a full-size picture held in memory until it is cropped and saved (a 1080p frame is
// 8 MB, so a whole burst of 16 would be 130 MB at once). iOS answers [] while the player has no item yet; then the caller falls back.
async function exactFrames(M: Manip, player: VideoPlayer, times: number[], q: number, aspect: number): Promise<string[]> {
  const out: string[] = [];
  for (let i = 0; i < times.length; i += 4) {
    const thumbs = await player.generateThumbnailsAsync(times.slice(i, i + 4), { maxWidth: MAX_FRAME_WIDTH, maxHeight: MAX_FRAME_HEIGHT });
    for (const t of thumbs) {
      try {
        const crop = cropRect(t.width, t.height, aspect);
        let ctx = M.ImageManipulator.manipulate(t);
        if (crop) ctx = ctx.crop(crop);
        const img = await ctx.renderAsync();
        out.push((await img.saveAsync({ format: M.SaveFormat.JPEG, compress: q })).uri);
      } finally {
        try { t.release(); } catch { /* the native picture is freed with the object anyway */ }
      }
    }
    if (!thumbs.length && i === 0) return [];
  }
  return out;
}

/** -531: per step, tiny frames at the given moments (in order), for the server to tell which moment moves the most; [] where none */
// aspect: the short's picture shape, so only what the short will show is compared (a hand at the edge of a landscape video
// turning the stove knob moved the most, but the 9:16 short cuts it off and showed an empty pan)
export async function probeFrames(uri: string, times: number[][], aspect: number): Promise<string[][]> {
  if (Platform.OS === "web") {
    const v = await webVideo(uri);
    if (!v) return times.map(() => []);
    const c = document.createElement("canvas");
    c.width = PROBE.width; c.height = PROBE.height;
    const g = c.getContext("2d")!;
    const crop = cropRect(v.videoWidth, v.videoHeight, aspect);
    const out: string[][] = [];
    for (const ts of times) {
      const fr: string[] = [];
      for (const t of ts) {
        await new Promise<void>((r) => { const to = setTimeout(r, 3000); v.onseeked = () => { clearTimeout(to); r(); }; v.currentTime = Math.min(t, Math.max(0, v.duration - 0.1)); });
        try { g.drawImage(v, crop?.originX ?? 0, crop?.originY ?? 0, crop?.width ?? v.videoWidth, crop?.height ?? v.videoHeight, 0, 0, c.width, c.height); fr.push(c.toDataURL("image/jpeg", PROBE.quality)); } catch { fr.push(""); }
      }
      out.push(fr);
    }
    return out;
  }
  const M = manipulator();
  if (!M) return times.map(() => []);
  let player: VideoPlayer | null = null;
  try { player = createVideoPlayer(uri); } catch { return times.map(() => []); }
  const out: string[][] = [];
  try {
    for (const ts of times) {
      const fr: string[] = [];
      for (let i = 0; i < ts.length; i += 6) {
        const thumbs = await player.generateThumbnailsAsync(ts.slice(i, i + 6), { maxWidth: 640, maxHeight: 640 }).catch(() => []);
        for (const t of thumbs) {
          try {
            const crop = cropRect(t.width, t.height, aspect);
            let ctx = M.ImageManipulator.manipulate(t);
            if (crop) ctx = ctx.crop(crop);
            const img = await ctx.resize({ width: PROBE.width }).renderAsync();
            fr.push((await img.saveAsync({ format: M.SaveFormat.JPEG, compress: PROBE.quality })).uri);
          } catch { fr.push(""); } finally { try { t.release(); } catch { /* freed anyway */ } }
        }
      }
      out.push(fr.length === ts.length ? fr : []);
    }
  } finally {
    try { player?.release(); } catch { /* already released */ }
  }
  return out;
}

/** removes the temporary frame files a burst made (data: addresses on the web have nothing to remove) */
export function dropFrames(frames: string[]) {
  for (const u of frames) {
    if (!u.startsWith("file:")) continue;
    try { new File(u).delete(); } catch { /* already gone */ }
  }
}

// expo-video-thumbnails: iOS gives the exact frame; Android the nearest key frame, so there only a picture every half second is asked
// for and a picture that came back the same size as the one before (the same key frame) is left out
async function keyFrames(uri: string, times: number[], q: number): Promise<string[]> {
  const ask = Platform.OS === "android" ? evenly(times.length, Math.min(times.length, 4)).map((i) => times[i]) : times;
  const out: string[] = [];
  let last = -1;
  for (const t of ask) {
    const r = await VideoThumbnails.getThumbnailAsync(uri, { time: Math.round(t * 1000), quality: q }).catch(() => null);
    if (!r) continue;
    let size = -1;
    try { size = new File(r.uri).size ?? -1; } catch { /* unknown size: kept */ }
    if (size >= 0 && size === last) continue;
    last = size;
    out.push(r.uri);
  }
  return out;
}

// ---------- the cover picture for the team server (S15P31E109-692) ----------
// One small JPEG of the record's cover (cover.ts holds the limits): at most COVER.width wide, re-encoded as JPEG whatever the picture was
// (a photo picked from the album can be PNG or WebP), at a lower quality while it is over the server's limit. null = no JPEG could be made.
export async function coverJpeg(uri: string): Promise<Uint8Array | null> {
  for (const q of COVER.qualities) {
    let bytes: Uint8Array | null = null;
    try { bytes = Platform.OS === "web" ? await webCover(uri, q) : await nativeCover(uri, q); } catch { bytes = null; }
    if (!bytes) return null;             // the picture could not be read or drawn: a lower quality will not help
    if (coverFits(bytes)) return bytes;
  }
  return null;
}

async function webCover(uri: string, q: number): Promise<Uint8Array | null> {
  const img = await new Promise<HTMLImageElement>((resolve, reject) => { const i = new window.Image(); i.onload = () => resolve(i); i.onerror = reject; i.src = uri; });
  const k = Math.min(1, COVER.width / Math.max(1, img.naturalWidth));
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(img.naturalWidth * k)); c.height = Math.max(1, Math.round(img.naturalHeight * k));
  c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
  const blob = await new Promise<Blob | null>((resolve) => c.toBlob(resolve, "image/jpeg", q));
  return blob ? new Uint8Array(await blob.arrayBuffer()) : null;
}

// S15P31E109-916: only the size is read here, so this stays react-native's Image.getSize (it reads the header); expo-image has no getSize, and
// Image.loadAsync would decode the whole picture into memory just to read its width
function pictureWidth(uri: string): Promise<number> {
  return new Promise((resolve) => Image.getSize(uri, (w) => resolve(w), () => resolve(0)));
}

async function nativeCover(uri: string, q: number): Promise<Uint8Array | null> {
  const M = manipulator();
  // an app build without the image manipulator cannot shrink the picture: it goes as it is when it already is a small JPEG
  if (!M) { const b = await new File(uri).bytes(); return coverFits(b) ? b : null; }
  const w = await pictureWidth(uri);
  let ctx = M.ImageManipulator.manipulate(uri);
  if (!w || w > COVER.width) ctx = ctx.resize({ width: COVER.width });   // never made bigger than it is
  const img = await ctx.renderAsync();
  const out = await img.saveAsync({ format: M.SaveFormat.JPEG, compress: q });
  try { return await new File(out.uri).bytes(); }
  finally { try { new File(out.uri).delete(); } catch { /* already gone */ } }
}

/** bytes of a frame from stepBursts (an estimate when the size cannot be read) */
export function frameBytes(u: string): number {
  if (u.startsWith("data:")) return Math.round((u.length - u.indexOf(",") - 1) * 0.75);
  try { return new File(u).size ?? 120_000; } catch { return 120_000; }
}
