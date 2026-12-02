// 숏폼 만들기를 화면 밖에서도 이어 가기 (S15P31E109-885). The phone's short was made by the share screen itself: the screen held the
// progress line and the finished short in its own state, so going back dropped both — the person could not see how far it was, nor tell
// whether it ended or failed. The run now lives here, outside any screen (the same idea as splitJob.ts, -792): the share screen, the home
// card and the phone notice all read this one store. One short at a time. Kept free of React Native so the test can run it.
//
// What still stops it: the app being closed (swiped away) or killed by the phone. The phone may also pause a backgrounded app; the upload
// and the server's work then go on, or end in a failure the home card shows, once the app is opened again. The screens say so instead of
// promising more.
//
// S15P31E109-906 (team QA 11/17: "숏폼 만들기가 앱을 완전히 종료한 뒤 다시 켜면 홈에서 사라진다"): the job is now kept on the phone too (keepShortJobs,
// below) and put back at the next start. A short that had ended (done or failed) comes back as it was. One that was still being made cannot
// come back as running: the phone's own work (taking the scenes, sending them) died with the app, and the server answers the one request that
// renders the short in that same request, so there is nothing to ask the server about afterwards. It comes back as a stopped short with a way
// to make it again (`interrupted`), so the person sees that it happened instead of an empty home.

export type ShortEnd<R> =
  | { kind: "done"; made: R; /** the server's words for a voice that is missing or only partly there ("" = nothing to say) */ note: string }
  | { kind: "failed"; message: string; /** the app was closed while it was being made (put back from the phone's storage, see takeKept) */ interrupted?: boolean };

export type ShortJob<R = unknown> = {
  id: string;
  /** the record this short is made from */
  recId: string;
  dish: string;
  /** the style (design) it is made in; a short made in another style is another short */
  tone: string;
  /** the voice that was asked for ("" = no voice) */
  voice: string;
  startedAt: number;
  /** null while it runs */
  endedAt: number | null;
  /** the line of the part it is on ("올리는 중… 37%"); "" before the first one */
  detail: string;
  /** null while it runs */
  end: ShortEnd<R> | null;
  /** the person has looked at the end (the share screen showed it); the home card is no longer needed */
  seen: boolean;
};

export type ShortJobs<R = unknown> = {
  get: () => ShortJob<R> | null;
  subscribe: (l: () => void) => () => void;
  /** false when another short is still being made */
  start: (j: Pick<ShortJob<R>, "id" | "recId" | "dish" | "tone" | "voice" | "startedAt">) => boolean;
  running: () => boolean;
  /** true while this run is still wanted (not ended, not cleared, not replaced) */
  wanted: (id: string) => boolean;
  /** the progress line; false when the run is no longer wanted */
  detail: (id: string, text: string) => boolean;
  /** the end of the run: the ended job the first time (to tell the person once), null when the run is no longer wanted or already ended */
  finish: (id: string, end: ShortEnd<R>, at?: number) => ShortJob<R> | null;
  /** the person has looked at the end */
  seen: (id: string) => void;
  /** the finished (or failed) short is done with, or a running one is dropped (its answer is then thrown away) */
  clear: (id?: string) => void;
  /** a screen shows this record's short in this style; its end then needs no toast */
  watch: (recId: string, tone: string) => () => void;
  watched: (recId: string, tone: string) => boolean;
  /** puts back a job that was kept from before the app was closed; only into an empty store (a short started meanwhile wins). false = not taken */
  restore: (j: ShortJob<R>) => boolean;
};

export function createShortJobs<R = unknown>(): ShortJobs<R> {
  let job: ShortJob<R> | null = null;
  const listeners = new Set<() => void>();
  const watchers = new Map<string, number>();
  const emit = () => listeners.forEach((l) => l());
  const wanted = (id: string) => !!job && job.id === id && !job.end;
  const key = (recId: string, tone: string) => `${recId}\u0000${tone}`;
  return {
    get: () => job,
    subscribe(l) { listeners.add(l); return () => { listeners.delete(l); }; },
    start(j) {
      if (job && !job.end) return false;
      job = { ...j, endedAt: null, detail: "", end: null, seen: false };
      emit();
      return true;
    },
    running: () => !!job && !job.end,
    wanted,
    detail(id, text) {
      if (!wanted(id)) return false;
      // the upload reports many times a second; only a changed line is news
      if (job!.detail !== text) { job = { ...job!, detail: text }; emit(); }
      return true;
    },
    finish(id, end, at = Date.now()) {
      if (!wanted(id)) return null;
      job = { ...job!, end, endedAt: at, detail: "" };
      emit();
      return job;
    },
    seen(id) {
      if (!job || job.id !== id || !job.end || job.seen) return;
      job = { ...job, seen: true };
      emit();
    },
    clear(id) {
      if (!job || (id && job.id !== id)) return;
      job = null;
      emit();
    },
    watch(recId, tone) {
      const k = key(recId, tone);
      watchers.set(k, (watchers.get(k) ?? 0) + 1);
      let off = false;
      return () => {
        if (off) return;
        off = true;
        const n = (watchers.get(k) ?? 1) - 1;
        if (n > 0) watchers.set(k, n); else watchers.delete(k);
      };
    },
    watched: (recId, tone) => (watchers.get(key(recId, tone)) ?? 0) > 0,
    restore(j) {
      if (job) return false;
      job = j;
      emit();
      return true;
    },
  };
}

/** the run itself, outside any screen. `render` does the work and reports its progress lines; the end lands in the store whichever screen is
 *  (or is not) open. Returns the job as it ended when this call ended it (so the person is told once), null when the run was dropped
 *  meanwhile (cleared or replaced). Never throws: a failure of the work, or of the helpers, is an end like any other. */
export async function runShort<R>(
  jobs: ShortJobs<R>,
  id: string,
  render: (progress: (line: string) => void) => Promise<R>,
  opts: { failed?: (error: unknown) => string; note?: (made: R) => string; now?: () => number } = {},
): Promise<ShortJob<R> | null> {
  const now = opts.now ?? Date.now;
  let made: R;
  try {
    made = await render((line) => { jobs.detail(id, line); });
  } catch (e) {
    let message = failureText();
    try { message = opts.failed ? opts.failed(e) : failureText((e as { status?: number } | null)?.status); } catch { /* the plain words stay */ }
    return jobs.finish(id, { kind: "failed", message }, now());
  }
  let note = "";
  try { note = opts.note?.(made) ?? ""; } catch { /* a missing note does not undo a finished short */ }
  return jobs.finish(id, { kind: "done", made, note }, now());
}

/** what the person is told when making the short failed: the status the server answered with (none = no answer, or the phone's own trouble) */
export function failureText(status?: number): string {
  switch (status) {
    case 503: return "지금 숏폼을 만드는 사람이 많아요. 잠시 뒤 다시 해 주세요";
    case 422: return "영상이나 단계 사진이 없어서 숏폼을 만들 수 없어요";
    case 413: return "영상 장면이 너무 커서 보내지 못했어요. 다시 해 주세요";
    default: return "숏폼을 만들지 못했어요. 잠시 뒤 다시 해 주세요";
  }
}

export type ShortPhase = "prepare" | "pick" | "upload" | "render";
/** which part of the work a progress line of publish.renderShort is about:
 *  "영상에서 장면을 고르는 중… 3/8단계" (pick), "올리는 중… 37%" (upload), "서버에서 숏폼을 만드는 중… (20~40초)" (render) */
export function shortPhase(detail: string): ShortPhase {
  if (/서버/.test(detail)) return "render";
  if (/올리/.test(detail)) return "upload";
  if (/장면/.test(detail)) return "pick";
  return "prepare";
}

/** How far the short is, 0..1, for the bar on the home card (S15P31E109-906: it is a plain bar that fills from left to right; the picture beside it
 *  only loops). The parts come one after the other and the bar only goes forward: getting ready 3%, looking for moving scenes 6%, taking the
 *  scenes 10-50% (by step), sending them 50-88% (by the percent in the line), the server drawing the short 92% (it reports no number; the
 *  elapsed time under the title says it is going on). A line this does not know leaves the bar at the start. */
export function shortProgress(detail: string): number {
  switch (shortPhase(detail)) {
    case "render": return 0.92;
    case "upload": {
      const p = /(\d{1,3})\s*%/.exec(detail);
      return 0.5 + (0.38 * Math.min(99, p ? Number(p[1]) : 0)) / 100;
    }
    case "pick": {
      const n = /(\d+)\s*\/\s*(\d+)/.exec(detail);
      return n && Number(n[2]) > 0 ? 0.1 + 0.4 * Math.min(1, Number(n[1]) / Number(n[2])) : 0.06;
    }
    default: return 0.03;
  }
}

/** the job when it is the one of this record in this style, else null */
export function jobFor<R>(j: ShortJob<R> | null, recId: string, tone: string): ShortJob<R> | null {
  return j && j.recId === recId && j.tone === tone ? j : null;
}

/** how long an ended short stays on the home card when nobody opens it (the server keeps the file for 7 days) */
export const SHOW_END_MS = 6 * 60 * 60 * 1000;
/** the home card: a running short always; an ended one until the person has looked at it, or it is old */
export function cardShown(j: Pick<ShortJob, "end" | "seen" | "endedAt">, now: number): boolean {
  if (!j.end) return true;
  return !j.seen && j.endedAt !== null && now - j.endedAt <= SHOW_END_MS;
}

/** the two lines of the home card */
export function shortLine(j: Pick<ShortJob, "dish" | "end" | "detail">): { title: string; sub: string } {
  const dish = j.dish || "오늘의 요리";
  if (!j.end) return { title: `${dish} 숏폼을 만들고 있어요`, sub: j.detail || "준비하는 중…" };
  if (j.end.kind === "done") return { title: `${dish} 숏폼이 완성됐어요`, sub: "눌러서 확인하고 저장해 주세요" };
  // S15P31E109-906: put back from the phone's storage after the app was closed in the middle of it
  if (j.end.interrupted) return { title: `${dish} 숏폼 만들기가 멈췄어요`, sub: "앱이 닫혀서 멈췄어요. 눌러서 다시 만들어 주세요" };
  return { title: `${dish} 숏폼을 만들지 못했어요`, sub: "눌러서 이유를 확인하고 다시 만들어 주세요" };
}

/** the one line that tells the end: the phone notice when the app is in the background, a toast when it is on screen somewhere else */
export function endNotice(j: Pick<ShortJob, "dish" | "end">): { title: string; body: string } | null {
  if (!j.end) return null;
  const dish = j.dish || "오늘의 요리";
  return j.end.kind === "done"
    ? { title: `${dish} 숏폼이 완성됐어요`, body: "홈 위쪽 카드에서 확인하고 저장할 수 있어요" }
    : { title: `${dish} 숏폼을 만들지 못했어요`, body: "홈 위쪽 카드에서 이유를 확인하고 다시 만들 수 있어요" };
}

/** a minute-and-second line for the time since the short was started */
export function shortElapsed(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  return s < 60 ? `${s}초 지났어요` : `${Math.floor(s / 60)}분 ${String(s % 60).padStart(2, "0")}초 지났어요`;
}

// ---------- kept on the phone (S15P31E109-906) ----------
export type KV = {
  getItem(k: string): Promise<string | null>;
  setItem(k: string, v: string): Promise<unknown>;
  removeItem(k: string): Promise<unknown>;
};
export const SHORT_JOB_KEY = "recipick-short-job-v1";
/** how long a finished short is put back after the app was closed (the server keeps the file for 7 days; this leaves a few days of margin) */
export const KEEP_MADE_MS = 3 * 24 * 60 * 60 * 1000;
/** what the person is told when the app was closed while the short was being made */
export const INTERRUPTED_TEXT = "앱이 닫혀서 숏폼 만들기가 멈췄어요. 다시 만들어 주세요";

/** the text to keep for this job (null = nothing to keep). The progress line is left out, so a new line is not a new write */
export function keptText<R>(job: ShortJob<R> | null): string | null {
  return job ? JSON.stringify({ v: 1, job: { ...job, detail: "" } }) : null;
}

const isObj = (x: unknown): x is Record<string, unknown> => !!x && typeof x === "object" && !Array.isArray(x);
const isNum = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
const isStr = (x: unknown): x is string => typeof x === "string";

// the stored text is not trusted: every field is checked, and a job that does not look right is no job
function readJob<R>(x: unknown, isMade: (m: unknown) => m is R): ShortJob<R> | null {
  if (!isObj(x)) return null;
  const { id, recId, dish, tone, voice, startedAt, endedAt, detail, end, seen } = x;
  if (!isStr(id) || !id || !isStr(recId) || !recId || !isStr(dish) || !isStr(tone) || !isStr(voice) || !isNum(startedAt) || typeof seen !== "boolean") return null;
  if (endedAt !== null && !isNum(endedAt)) return null;
  let out: ShortEnd<R> | null = null;
  if (end !== null) {
    if (!isObj(end) || endedAt === null) return null;   // an ended short has the time it ended
    if (end.kind === "done") {
      const made = end.made, note = end.note;
      if (!isMade(made) || !isStr(note)) return null;
      out = { kind: "done", made, note };
    } else if (end.kind === "failed") {
      const message = end.message;
      if (!isStr(message)) return null;
      out = { kind: "failed", message, ...(end.interrupted === true ? { interrupted: true } : {}) };
    } else return null;
  }
  return { id, recId, dish, tone, voice, startedAt, endedAt, detail: isStr(detail) ? detail : "", end: out, seen };
}

/** The kept job as it is at this start, or null when there is nothing to put back. An ended short comes back as it was (a failed one only while
 *  its card would still show, a finished one for a few days: the person may open it to save or share it). A short that was still being made
 *  has no run any more: it comes back as a stopped one that can be made again. */
export function takeKept<R>(raw: string | null, o: { now: number; isMade: (m: unknown) => m is R }): ShortJob<R> | null {
  if (!raw) return null;
  let v: unknown;
  try { v = JSON.parse(raw); } catch { return null; }
  if (!isObj(v) || v.v !== 1) return null;
  const job = readJob(v.job, o.isMade);
  if (!job) return null;
  if (!job.end) {
    if (o.now - job.startedAt > SHOW_END_MS) return null;
    return { ...job, endedAt: o.now, detail: "", seen: false, end: { kind: "failed", message: INTERRUPTED_TEXT, interrupted: true } };
  }
  const age = o.now - (job.endedAt ?? job.startedAt);
  return age <= (job.end.kind === "done" ? KEEP_MADE_MS : SHOW_END_MS) ? job : null;
}

/**
 * Keeps `jobs` on the phone: every change of the job (not of its progress line) is written to `kv`, and the job kept from before is put back into
 * the empty store once, at start (a short started before the answer came wins). Nothing is written or erased before the kept job has been read,
 * writes go one after the other so the last state is the one that stays, and a storage that fails changes nothing for the person (the job just is
 * not kept). `restored` is the job that was put back (null = none); `settled` resolves when every write so far is done (for the tests).
 */
export function keepShortJobs<R>(jobs: ShortJobs<R>, kv: KV, isMade: (m: unknown) => m is R, now: () => number = Date.now): { restored: Promise<ShortJob<R> | null>; settled: () => Promise<void> } {
  let ready = false;
  let last: string | null = null;
  let chain: Promise<unknown> = Promise.resolve();
  const sync = () => {
    if (!ready) return;
    const text = keptText(jobs.get());
    if (text === last) return;
    last = text;
    chain = chain.then(() => (text === null ? kv.removeItem(SHORT_JOB_KEY) : kv.setItem(SHORT_JOB_KEY, text))).catch(() => {});
  };
  jobs.subscribe(sync);
  const restored = (async (): Promise<ShortJob<R> | null> => {
    let raw: string | null = null;
    try { raw = await kv.getItem(SHORT_JOB_KEY); } catch { /* nothing kept: the store starts empty */ }
    last = raw;
    let job: ShortJob<R> | null = null;
    try { job = takeKept(raw, { now: now(), isMade }); } catch { /* a job that cannot be read is no job */ }
    const taken = job && jobs.restore(job) ? job : null;
    ready = true;
    sync();   // the short started before the answer came, or the one put back (a running one has become a stopped one), is kept now
    return taken;
  })();
  return { restored, settled: async () => { await restored; await chain; } };
}
