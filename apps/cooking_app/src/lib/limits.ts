// What the team request-service accepts. Pure, so it is unit tested.
// Keep the offline default aligned with request-service resumable upload (-556/-779).
// Without resumable_upload the server only takes the old single file (32 MiB, 60 s); applyCaps reads which one it offers.
export const LIMITS = { bytes: 4 * 1024 * 1024 * 1024, seconds: 3600, width: 3840, height: 3840,
  types: ["video/mp4", "video/quicktime", "video/3gpp", "video/x-m4v"] };

type Caps = { resumable_upload?: { max_total_bytes?: number; max_duration_s?: number }; media_limits?: { max_duration_s?: number } };

// sets LIMITS from /v1/capabilities and says whether numbered-piece upload is offered
export function applyCaps(cap: unknown): boolean {
  const c = (cap ?? {}) as Caps;
  const r = c.resumable_upload;
  if (r && typeof r === "object") {
    if (r.max_total_bytes) LIMITS.bytes = r.max_total_bytes;
    if (r.max_duration_s) LIMITS.seconds = r.max_duration_s;
    return true;
  }
  const b = byteLimit(cap);
  if (b) LIMITS.bytes = b;
  if (c.media_limits?.max_duration_s) LIMITS.seconds = c.media_limits.max_duration_s;
  return false;
}

export const span = (s: number) => (s >= 120 ? `${Math.ceil((s / 60) * 10) / 10}분` : `${Math.ceil(s)}초`);

/** S15P31E109-882: a size a person can read ("4GB", "1.5GB", "400MB"). The limit used to be said as "4096MB 이하만 받아요". */
export function fmtBytes(b: number): string {
  if (!(b > 0)) return "0MB";
  if (b >= 1073741824) {
    const g = Math.round((b / 1073741824) * 10) / 10;
    return `${Number.isInteger(g) ? g : g.toFixed(1)}GB`;
  }
  if (b < 1048576) return `${Math.max(1, Math.round(b / 1024))}KB`;
  return `${Math.round(b / 1048576)}MB`;
}

// the smallest "max…bytes" number the server advertises for inputs, if any
export function byteLimit(cap: unknown): number | null {
  let best: number | null = null;
  (function walk(o: unknown, path: string) {
    if (!o || typeof o !== "object") return;
    for (const [k, v] of Object.entries(o)) {
      const p = `${path}.${k}`.toLowerCase();
      if (typeof v === "number" && /max/.test(p) && /byte/.test(p) && /input|upload|file/.test(p) && !/artifact/.test(p)) best = best ? Math.min(best, v) : v;
      else walk(v, p);
    }
  })(cap, "");
  return best;
}

/** what is wrong with a recording for the current API: the kind and the numbers, so a screen can say the limit in its own words */
export type LimitIssue =
  | { kind: "type"; type: string }
  | { kind: "size"; limit: number; actual: number }
  /** `analysis`: the automatic step split reads only this long a video (the server's verified length), not the upload limit */
  | { kind: "length"; limit: number; actual: number; analysis?: boolean };

export function limitIssues(v: { mime: string; bytes: number; duration: number }): LimitIssue[] {
  const out: LimitIssue[] = [];
  const type = v.mime.split(";")[0].trim().toLowerCase();
  if (!LIMITS.types.includes(type)) out.push({ kind: "type", type });
  if (v.bytes > LIMITS.bytes) out.push({ kind: "size", limit: LIMITS.bytes, actual: v.bytes });
  if (LIMITS.seconds && v.duration > LIMITS.seconds + 0.5) out.push({ kind: "length", limit: LIMITS.seconds, actual: v.duration });
  return out;
}

export function issueText(i: LimitIssue): string {
  switch (i.kind) {
    case "type": return `MP4·MOV·3GP·M4V 영상만 받아요(이 영상은 ${i.type.replace("video/", "").toUpperCase() || "알 수 없음"})`;
    case "size": return `${fmtBytes(i.limit)} 이하만 받아요(이 영상 ${fmtBytes(i.actual)})`;
    case "length": return `${i.analysis ? "자동 단계 나누기는 " : ""}${span(i.limit)} 이하만 받아요(이 영상 ${span(i.actual)})`;
  }
}

/** the whole policy in one line, for a message that says why a video was refused ("영상은 4GB 이하, 60분 이하만 올릴 수 있어요") */
export function limitLine(): string {
  return `영상은 ${fmtBytes(LIMITS.bytes)} 이하${LIMITS.seconds ? `, ${span(LIMITS.seconds)} 이하` : ""}만 올릴 수 있어요`;
}

// reasons this recording cannot go to the current API (empty = ok)
export function problems(v: { mime: string; bytes: number; duration: number }) {
  return limitIssues(v).map(issueText);
}
