// Resumable upload in numbered 16 MiB pieces (pure core, unit tested), the protocol 장효준 confirmed on 2026-10-28:
// the server lists which piece numbers it already has, and the app sends only the missing ones, then finalizes.
// Each piece carries its own sha256; the whole file's sha256 is sent when the session is created.
// The wire format lives behind ChunkTransport (chunkhttp.ts), so header names can change without touching this loop.
import { Sha256 } from "./sha256";

export const CHUNK = 16 * 1024 * 1024;

export type Source = {
  size: number;
  read: (offset: number, length: number) => Promise<Uint8Array>;
  /** S15P31E109-882: the whole file's SHA-256 (lowercase hex) made by the phone's own code, off the JS thread (expo-file-system `File.digest`).
   *  Absent on the web and in tests; when it is missing or fails, the file is read and hashed in JS (in small slices, see `feed`). */
  digest?: () => Promise<string>;
  /** the same for one piece (nativehash.ts on a phone). Answering with something that is not a sha256, or throwing, drops it for the rest of the upload:
   *  the JS hash takes over. */
  partHash?: (bytes: Uint8Array) => Promise<string>;
};

export type ChunkTransport = {
  create: (size: number, sha256: string) => Promise<{ id: string; chunk: number; parts: number[] }>;
  status: (id: string) => Promise<number[]>;                                         // piece numbers the server has kept
  put: (id: string, index: number, bytes: Uint8Array, sha256: string) => Promise<void>;
  finalize: (id: string) => Promise<unknown>;
};

/** `bytesPerSec` and `etaS` are measured over this run only (what an earlier run left on the server is not counted), absent until a piece has gone up */
export type Progress = { sent: number; size: number; retries: number; bytesPerSec?: number; etaS?: number };

type Opts = {
  chunk?: number; maxRetries?: number; wait?: (ms: number) => Promise<void>; onProgress?: (p: Progress) => void;
  resumeId?: string | null; onSession?: (id: string) => void; onHashing?: (done: number, size: number) => void;
  /** when the JS hash gives the screen a turn (default: makePacer(), a 0 ms timer once 40 ms of hashing have gone by) */
  pace?: Pacer;
  now?: () => number;
};

/** S15P31E109-882: 16 MiB hashed in one go held the JS thread for seconds (Hermes does roughly 5 MB/s), so taps and redraws waited. The hash is fed in slices of this
 *  size and the screen gets a turn whenever BUDGET_MS of hashing have gone by, so a pause stays around that long. A fast engine (a browser) rarely needs the turn. */
export const SLICE = 128 * 1024;
export const BUDGET_MS = 40;
export const nextTurn = () => new Promise<void>((r) => setTimeout(r, 0));
const SHA = /^[0-9a-f]{64}$/;

export type Pacer = { due: () => boolean; give: () => Promise<void> };
export function makePacer(turn: () => Promise<void> = nextTurn, now: () => number = Date.now, budgetMs = BUDGET_MS): Pacer {
  let since = now();
  return { due: () => now() - since >= budgetMs, give: async () => { await turn(); since = now(); } };
}

// feeds `bytes` to the hash slice by slice; `after(fed)` hears how far it is, `pace` says when the screen gets its turn
async function feed(h: Sha256, bytes: Uint8Array, pace: Pacer, after?: (fed: number) => void) {
  for (let o = 0; o < bytes.length; o += SLICE) {
    const end = Math.min(o + SLICE, bytes.length);
    h.update(bytes.subarray(o, end));
    after?.(end);
    if (end < bytes.length && pace.due()) await pace.give();
  }
}

/** sha256 of one piece in JS without holding the thread for long (the fallback when no native hash is given) */
export async function sha256Sliced(bytes: Uint8Array, pace: Pacer = makePacer()): Promise<string> {
  const h = new Sha256();
  await feed(h, bytes, pace);
  return h.hex();
}

// the whole-file hash. The phone's own digest goes first (the file is not read through JS at all); otherwise the file is read piece by piece, so it never
// sits in memory whole, and each piece is fed in slices. `onHashing(0, size)` is said first (nothing is known about the pace yet), then how far it is.
export async function hashSource(src: Source, chunk = CHUNK, onHashing?: (done: number, size: number) => void, pace: Pacer = makePacer()) {
  if (src.size > 0) onHashing?.(0, src.size);
  if (src.digest) {
    try {
      const hex = String(await src.digest()).toLowerCase();
      if (SHA.test(hex)) { if (src.size > 0) onHashing?.(src.size, src.size); return hex; }
    } catch { /* read it through JS below */ }
  }
  const h = new Sha256();
  let shown = 0;
  for (let o = 0; o < src.size; o += chunk) {
    const bytes = await src.read(o, Math.min(chunk, src.size - o));
    await feed(h, bytes, pace, (fed) => {
      // told whenever the whole number changes: a 400 MB file used to say nothing until its first 16 MiB were done
      const pct = Math.floor(((o + fed) / src.size) * 100);
      if (pct !== shown) { shown = pct; onHashing?.(o + fed, src.size); }
    });
  }
  return h.hex();
}

// uploads every missing piece; on a failure it waits (1 s, 2 s, 4 s ...) and asks the server which pieces it has.
// resumeId continues an earlier session (e.g. after the app was closed) without hashing the file again.
export async function uploadResumable(src: Source, t: ChunkTransport, o: Opts = {}) {
  const maxRetries = o.maxRetries ?? 6;
  const wait = o.wait ?? ((ms) => new Promise<void>((r) => setTimeout(r, ms)));
  const now = o.now ?? Date.now;
  const pace = o.pace ?? makePacer(nextTurn, now);
  let hashPart = src.partHash ?? ((b: Uint8Array) => sha256Sliced(b, pace));
  const hexOfPart = async (b: Uint8Array) => {
    try { const hex = String(await hashPart(b)).toLowerCase(); if (SHA.test(hex)) return hex; } catch { /* JS below */ }
    hashPart = (x) => sha256Sliced(x, pace);
    return hashPart(b);
  };
  let id: string, chunk = o.chunk ?? CHUNK, have: Set<number>;
  if (o.resumeId) { id = o.resumeId; have = new Set(await t.status(id)); }
  else {
    const s = await t.create(src.size, await hashSource(src, chunk, o.onHashing, pace));
    id = s.id; have = new Set(s.parts);
    if (s.chunk > 0) chunk = Math.min(chunk, s.chunk);                   // the server decides the piece size
  }
  o.onSession?.(id);
  const count = Math.ceil(src.size / chunk);
  const bytesOf = (i: number) => Math.min(chunk, src.size - i * chunk);
  const sent = () => [...have].reduce((n, i) => n + (i < count ? bytesOf(i) : 0), 0);
  const first = sent(), began = now();
  let retries = 0, failsInRow = 0;
  // S15P31E109-882: the speed since this run began and what it says about the time left (the screens show "38.0/102.8MB · 약 1분 남음")
  const report = () => {
    const n = sent(), secs = (now() - began) / 1000, rate = secs > 0 && n > first ? (n - first) / secs : 0;
    o.onProgress?.({ sent: n, size: src.size, retries, ...(rate > 0 ? { bytesPerSec: rate, etaS: Math.max(0, (src.size - n) / rate) } : {}) });
  };
  report();                                                              // the start: 0%, or what an earlier run already put on the server
  for (;;) {
    const next = Array.from({ length: count }, (_, i) => i).find((i) => !have.has(i));
    if (next === undefined) break;
    try {
      const bytes = await src.read(next * chunk, bytesOf(next));
      await t.put(id, next, bytes, await hexOfPart(bytes));
      have.add(next);
      failsInRow = 0;
    } catch (e) {
      if (++failsInRow > maxRetries) throw e;
      retries++;
      await wait(1000 * 2 ** (failsInRow - 1));
      have = new Set(await t.status(id).catch(() => [...have]));       // the server may have kept the piece after all
    }
    report();
  }
  return { id, retries, result: await t.finalize(id) };
}
