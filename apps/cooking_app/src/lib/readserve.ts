// 판독 단계를 서버에서 (S15P31E109-457). When the server's step reading is on (Claude Sonnet; off until the team sets a
// cost limit), the app sends one frame every 3 seconds and turns the answer into steps with readsteps.ts.
// -467: three outcomes instead of "steps or the plain split". The plain split put made-up cooking steps on any video,
// a game recording included. Now: steps that were read; "not cooking" when the reading found almost no hands on food
// (the analyze screen stops there); or "unread" with the reason, and the person splits it by hand.
import { Platform } from "react-native";
import { call, guestCall } from "./appsvc";
import { tokenSubject } from "./ratingcore";
import { accessToken } from "./auth";
import * as Media from "./media";
import { judgeReading, readEvery, unreadFromProvider, type ReadOutcome, type Reading, type RecipeStep } from "./readsteps";
import { READ_LIMIT_S, within } from "./waitcore";
export { UNREAD_TEXT, type ReadOutcome } from "./readsteps";

// per_day: this person's daily readings; member_per_day (guests only): what a login gives (-554)
export type ReadStatus = { available: boolean; left_today: number; model: string; per_day?: number; member_per_day?: number };
export const readStatus = (): Promise<ReadStatus | null> => call("/read/status").catch(() => null);
export const guestStatus = (): Promise<ReadStatus | null> => guestCall("/read/guest/status").catch(() => null);
/** whether this phone reads as a member (logged in) or a guest, and today's numbers */
export async function readAccess(): Promise<{ guest: boolean; st: ReadStatus | null }> {
  const token = await accessToken().catch(() => null);
  if (token) {
    const st = await readStatus();
    if (st) return { guest: false, st };
  }
  return { guest: true, st: await guestStatus() };
}

// -527 (!419): read_id on every answer, failed ones too; model = the model that actually answered (null if none), requested_model = the setting
// -769: provider_error is there only when the AI service itself refused (billing, key, 429, 529, outage); the answer is still 200 with ok:false
type ServerRead = { ok: boolean; reason: string; readings: Reading[]; recipe?: RecipeStep[]; ko?: string[]; model: string | null; effort: string; read_id?: string; requested_model?: string;
  provider_error?: { provider?: string; kind?: string; code?: string; message?: string } };

function dataUrlBlob(u: string): Blob {
  const [head, data] = u.split(",", 2);
  const bin = atob(data), bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type: /data:([^;,]+)/.exec(head)?.[1] || "image/jpeg" });
}

/** steps read from the video, "not cooking", or why it could not be read */
export async function readSteps(uri: string, duration: number, recordId: string,
                                onProgress?: (text: string) => void): Promise<ReadOutcome> {
  // -554: logged in → the member reading; not logged in → the guest reading (fewer a day), never "log in first"
  const { guest, st } = await readAccess();
  if (!st) return { kind: "unread", why: guest ? "login" : "failed" };
  const counts = { perDay: st.per_day, memberPerDay: guest ? st.member_per_day : st.per_day };
  if (!st.available) return { kind: "unread", why: guest ? "login" : "off" };
  if (st.left_today <= 0) return { kind: "unread", why: guest ? "guest_limit" : "limit", ...counts };
  const n = Math.floor(duration);
  // -468: a long video is read with a wider gap (6, 9, 12 s) so it still fits the server's frame limit (320 at 12 s since -779)
  const every = readEvery(n);
  if (!every) return { kind: "unread", why: "long" };
  const times = Array.from({ length: Math.ceil(n / every) }, (_, i) => i * every).filter((t) => t < n);
  onProgress?.(`영상 장면 ${times.length}개를 고르는 중…`);
  // full-size phone frames at quality 0.6 came to ~0.5 MB each and 83 of them went past the 45 MB upload limit (413);
  // the server shrinks every frame to 448 wide anyway, so a low JPEG quality loses nothing it uses
  const frames = await Media.thumbs(uri, times, undefined, 0.15);
  const form = new FormData();
  form.append("seconds", String(n));
  // S15P31E109-938: no dish name. A person may type any name on purpose; the steps come from the video alone
  form.append("record_id", recordId);
  form.append("every", String(every));
  let sent = 0;
  frames.forEach((f, i) => {
    if (!f) return;
    form.append("t", String(times[i]));
    if (Platform.OS === "web") form.append("image", dataUrlBlob(f), `t${times[i]}.jpg`);
    else form.append("image", { uri: f, name: `t${times[i]}.jpg`, type: "image/jpeg" } as unknown as Blob);
    sent++;
  });
  if (sent < times.length / 2) return { kind: "unread", why: "failed" };
  onProgress?.("장면을 읽고 단계를 나누는 중… (1분쯤 걸려요)");
  const readingToken = guest ? null : await accessToken();
  let r: ServerRead;
  try {
    // 계정 전환 보호와 기존 판독 응답 대기 상한을 함께 유지한다.
    const asked = guest ? guestCall("/read/guest/steps", { method: "POST", body: form }) : call("/read/steps", { method: "POST", body: form }, undefined, { expectedToken: readingToken });
    r = await within(asked, READ_LIMIT_S * 1000);
  } catch (e) {
    // 429: a daily cap ran out after the status check (guest_daily_limit, user_daily_limit, service_daily_limit)
    const x = e as { status?: number; code?: string; message?: string };
    if (x?.status === 429 || /429/.test(String(x?.message ?? e))) return { kind: "unread", why: x?.code === "guest_daily_limit" ? "guest_limit" : "limit", ...counts };
    return { kind: "unread", why: "failed" };
  }
  // -769: the AI service said no (credit gone, key, 429, 529): say that, not "could not read the video"
  const blocked = r && !r.ok ? unreadFromProvider(r.provider_error?.code) : null;
  if (blocked) return { kind: "unread", why: blocked, ...counts };
  const out = judgeReading(r?.readings ?? [], sent, r?.recipe, n, r?.ko, every);
  // only steps carry the reading on: a failed reading cannot take a draft (422), the person splits by hand without it
  return out.kind === "steps" && r?.read_id ? { ...out, readId: r.read_id, ownerSubject: tokenSubject(readingToken), model: r.model ?? null } : out;
}
