// S15P31E109-804: sending the whole original video for the server's automatic split, shared by the 분석 screen (analyze.tsx) and
// the web 보내기 screen for iPhone participants (send.tsx). Before -804 this lived inside analyze.tsx; both screens now run the same
// steps, so a record saved, the upload and the 27B request cannot drift apart between the phone app and the web.
//   1. a login and the server's "can read a video this long" answer
//   2. the video kept on this device (Store.putVideo: the app's documents folder, IndexedDB on the web), so the result can be reviewed here
//   3. the record saved on the server (PUT /records/{id}), then sendRecipeAnalysis: resumable upload of the original and the 27B request
// Running it again with the same id continues the upload where it stopped (sendRecipeAnalysis keeps the upload session per record id).
import * as Auth from "./auth";
import { recipeStepsAvailable } from "./analysisTransport";
import { consentCall } from "./consentHttp";
import { localDay } from "./domain";
import { tokenSubject } from "./ratingcore";
import * as Store from "./store";
import type { Rec } from "./types";
import { sendRecipeAnalysis } from "./upload";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { forgetUnsent, noteSentPct, rememberUnsent } from "./unsentcore";
import { parseDetail } from "./bgnotice";
import { Platform } from "react-native";
import type { StartStep } from "./starttrace";

export type SendOriginalEnd = { kind: "sent" } | { kind: "unread"; why: "login" | "off" } | { kind: "stopped" };
/** S15P31E109-968: the steps of the start that happen here, for the start clock (starttrace.ts) of the screen that asked */
export type SendMark = Extract<StartStep, "caps" | "kept" | "put" | "session">;

export async function sendWholeOriginal(o: {
  id: string; uri: string; name: string; duration: number; mime?: string; bytes?: number;
  wanted: () => boolean; detail: (text: string) => void;
  /** -881: the video is already the copy kept under this id (sending again after the app was closed) */
  kept?: boolean;
  /** -869: where the video was picked from, so picking the same video again continues this send */
  pickedUri?: string;
  /** S15P31E109-968: told when the server's capabilities answered, the video is kept, the record is saved and the upload's session exists (each once) */
  mark?: (step: SendMark) => void;
}): Promise<SendOriginalEnd> {
  const token = await Auth.accessToken();
  const owner = tokenSubject(token);
  if (!token || !owner) return { kind: "unread", why: "login" };
  if (!await recipeStepsAvailable(owner, o.duration)) return { kind: "unread", why: "off" };
  o.mark?.("caps");
  if (!o.wanted()) return { kind: "stopped" };
  o.detail("영상을 앱에 보관하는 중…");   // S15P31E109-882: a long video takes a few seconds to copy, and the line used to stay empty until the upload began
  const rec: Rec = { id: o.id, dish: o.name, date: localDay(), duration: o.duration,
    steps: [], train: false, mark: false, mime: o.mime || "video/mp4", bytes: Number(o.bytes) || undefined,
    made: new Date().toISOString() };
  if (!o.kept) await Store.putVideo(o.id, o.uri);
  o.mark?.("kept");
  // -881: remembered until the upload and the request are done, so closing the app in the middle does not lose it (home offers it again)
  // -869: the phone app only (the web 보내기 screen has its own 이어서 보내기), and one per account: the screens ask about a stopped one first
  const remember = Platform.OS !== "web";
  if (remember) await rememberUnsent(AsyncStorage, { id: o.id, owner, name: o.name, duration: o.duration, mime: o.mime, bytes: Number(o.bytes) || undefined,
    savedAt: new Date().toISOString(), pickedUri: o.pickedUri ?? (o.kept ? undefined : o.uri) }).catch(() => []);
  const saved = await consentCall(token, `/records/${o.id}`, { method: "PUT", body: JSON.stringify({
    dish: rec.dish, recorded_on: rec.date, duration_s: o.duration, share_mark: false, request_id: null,
  }) }) as { record_id?: string };
  if (!saved.record_id) throw new Error("요리 기록을 서버에 저장하지 못했어요");
  o.mark?.("put");
  // sendRecipeAnalysis says "원본 확인 중… n%", "원본 영상 올리는 중… n%" and then "27B 분석 요청 중…"
  // S15P31E109-968: the first "올리는 중" line comes right after the upload's session is made (or kept from an earlier try), and the first "요청 중" line when the video
  // was already up: either way the session is there, the last step of the start
  let session = false;
  await sendRecipeAnalysis(rec, o.uri, (text) => {
    const up = parseDetail(text);
    if (!session && (up.phase === "upload" || up.phase === "request")) { session = true; o.mark?.("session"); }
    if (remember && up.phase === "upload" && up.percent !== null) void noteSentPct(AsyncStorage, o.id, up.percent).catch(() => {});
    if (o.wanted()) o.detail(text.replace("27B ", ""));
  });
  await forgetUnsent(AsyncStorage, o.id).catch(() => {});
  if (!o.wanted()) return { kind: "stopped" };
  return { kind: "sent" };
}
