// S15P31E109-938 (QA 4회차 11/17: "10분이 넘는 영상은 너무 오래 걸리고 올라가지 않는다"). One upload piece (16 MiB) sent with a limit on standing still,
// not on the whole time.
//
// Why: each piece had one fixed limit of 3 minutes (S15P31E109-882). On a slow connection a 16 MiB piece needs longer than that (3 minutes is about 93 KB/s),
// so it was cut off near its end and began again from its first byte, over and over; the server's records of 11/17 show pieces of one video arriving 2-3 minutes
// apart, right at that edge. A long video has many pieces, so it was the one that never got through. Now the piece may take as long as it keeps moving: the
// phone reports every few hundred milliseconds how many bytes have gone out (XMLHttpRequest upload progress), and the piece is given up only when nothing has
// moved for STALL_MS, or when it never started moving within FIRST_MS (the old 3 minutes, also for a phone that does not report progress at all), or after MAX_MS.
// The server side gives up on a body that stops for 120 s (nginx client_body_timeout), so STALL_MS stays below that.
//
// The clock is bgwait's, so it also counts while the screen is off. Pure apart from the XMLHttpRequest it is given, so it is unit tested (tests/pieceput.test.ts).
import { bgWait, type Wait } from "./bgwait";

export const STALL_MS = 90_000;
export const FIRST_MS = 3 * 60_000;
export const MAX_MS = 30 * 60_000;
/** how often the watch looks at the last movement */
export const LOOK_MS = 5_000;

/** what httpTransport reads from an answer (chunkhttp.json): ok, status and the body as JSON */
export type PieceAnswer = { ok: boolean; status: number; json: () => Promise<any> };

type Xhr = {
  open(method: string, url: string): void; setRequestHeader(k: string, v: string): void; send(body: unknown): void; abort(): void;
  status: number; responseText: string;
  onload: (() => void) | null; onerror: (() => void) | null; ontimeout: (() => void) | null; onabort: (() => void) | null;
  upload?: { onprogress: ((e: { loaded?: number }) => void) | null } | null;
};
export type XhrMaker = () => Xhr;

export type PieceOpts = { stallMs?: number; firstMs?: number; maxMs?: number; lookMs?: number; wait?: Wait; now?: () => number };

/** the XMLHttpRequest of this runtime, or null (Node in tests has none; the caller then uses fetch as before) */
export function runtimeXhr(): XhrMaker | null {
  const X = (globalThis as { XMLHttpRequest?: new () => Xhr }).XMLHttpRequest;
  return typeof X === "function" ? () => new X() : null;
}

/** PUT `body` to `url`; rejects with a plain Error when the connection fails or stands still (chunkcore then waits and asks the server what it has) */
export function putPiece(make: XhrMaker, url: string, headers: Record<string, string>, body: Uint8Array, o: PieceOpts = {}): Promise<PieceAnswer> {
  const stallMs = o.stallMs ?? STALL_MS, firstMs = o.firstMs ?? FIRST_MS, maxMs = o.maxMs ?? MAX_MS, lookMs = o.lookMs ?? LOOK_MS;
  const wait = o.wait ?? bgWait, now = o.now ?? Date.now;
  return new Promise<PieceAnswer>((resolve, reject) => {
    const xhr = make();
    const began = now();
    let moved: number | null = null, sentBytes = -1, done = false;
    const end = (f: () => void) => { if (done) return; done = true; f(); };
    const fail = (why: string) => end(() => reject(new Error(why)));
    xhr.onload = () => end(() => {
      const status = xhr.status, text = xhr.responseText;
      resolve({ ok: status >= 200 && status < 300, status, json: async () => JSON.parse(text || "null") });
    });
    xhr.onerror = () => fail("서버에 연결할 수 없어요");
    xhr.ontimeout = () => fail("연결 시간이 지났어요");
    xhr.onabort = () => fail("연결이 끊겼어요");
    if (xhr.upload) xhr.upload.onprogress = (e) => {
      const n = Number(e?.loaded);
      // a report with the same count is not movement
      if (Number.isFinite(n) && n === sentBytes) return;
      sentBytes = Number.isFinite(n) ? n : sentBytes;
      moved = now();
    };
    try {
      xhr.open("PUT", url);
      for (const [k, v] of Object.entries(headers)) xhr.setRequestHeader(k, v);
      xhr.send(body);
    } catch (e) { end(() => reject(e)); return; }
    // the watch: one look every LOOK_MS until the answer comes
    void (async () => {
      while (!done) {
        await wait(lookMs).catch(() => {});
        if (done) return;
        const t = now();
        const why = t - began >= maxMs ? "too_long" : moved === null ? (t - began >= firstMs ? "no_start" : null) : t - moved >= stallMs ? "stalled" : null;
        if (!why) continue;
        end(() => reject(Object.assign(new Error("연결이 멈춰서 이 조각을 다시 보낼게요"), { stalled: why })));
        try { xhr.abort(); } catch { /* already over */ }
        return;
      }
    })();
  });
}
