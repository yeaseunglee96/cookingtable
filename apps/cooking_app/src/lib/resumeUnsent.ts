// S15P31E109-881: sends again an upload the app was closed in the middle of, as the same split job the 분석 screen starts
// (so the home card, the keep-alive notice and the server card that follows all work as before).
// S15P31E109-869: and gives one up (그만두기, or a new video sent instead): the copy kept on the phone, the record saved on the server before
// the upload, the server's unfinished pieces and the phone's marks all go, so nothing of it is left behind. The gallery video stays.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { reportError } from "./appsvc";
import { sendWholeOriginal } from "./sendOriginal";
import { splitJobs } from "./splitJobStore";
import * as Store from "./store";
import { abandonRecipeUpload } from "./upload";
import { forgetUnsent, noteUnsentFailure, sameBytes, type Unsent } from "./unsentcore";
import { fileSource } from "./chunksource";
import { failView } from "./uploadfail";

export type ResumeStart = "started" | "busy" | "no_video";

export async function resumeUnsent(u: Unsent): Promise<ResumeStart> {
  const uri = await Store.videoUri(u.id).catch(() => null);
  if (!uri) { await forgetUnsent(AsyncStorage, u.id).catch(() => {}); return "no_video"; }
  // -869: the 분석 screen opens for it like any send (resumed: the screen says it goes on from where it stopped)
  const params: Record<string, string> = { dish: u.name, resumed: "1" };
  const started = splitJobs.start({ id: u.id, uri, dish: u.name, lengthS: u.duration, mode: "auto", startedAt: Date.now(), params });
  if (!started) return "busy";
  const wanted = () => splitJobs.wanted(u.id);
  splitJobs.step(u.id, 1);
  void (async () => {
    try {
      const sent = await sendWholeOriginal({ id: u.id, uri, name: u.name, duration: u.duration, mime: u.mime, bytes: u.bytes, kept: true, wanted,
        pickedUri: u.pickedUri, detail: (text) => splitJobs.detail(u.id, text) });
      if (sent.kind === "stopped") return;
      if (sent.kind === "unread") { splitJobs.finish(u.id, { kind: "unread", why: sent.why }); return; }
      splitJobs.finish(u.id, { kind: "sent", recordId: u.id });
    } catch (e) {
      reportError("resume-unsent", String((e as Error)?.message ?? e));
      // -869 (phone QA 11-17): the reason goes with the end, like the 분석 screen's own run. Without it the failure screen said only "단계를 나누지
      // 못했어요 · 멈춘 곳부터 이어서 올려요", also for a fingerprint mismatch that has to start over (uploadfail.ts INTEGRITY).
      const reason = failView(e, { bytes: u.bytes });
      await noteUnsentFailure(AsyncStorage, u.id, { kind: reason.kind, title: reason.title, retry: reason.retry, fresh: reason.fresh }).catch(() => {});   // -914
      splitJobs.finish(u.id, { kind: "failed", at: 1, reason });
    }
  })();
  return "started";
}

/** -869: `deleteRecord` is the app's own (state.tsx): it removes the kept copy and tells the server to drop the empty record */
export async function abandonUnsent(u: Pick<Unsent, "id">, deleteRecord: (id: string) => Promise<void>): Promise<void> {
  await abandonRecipeUpload(u.id).catch((e) => reportError("abandon-unsent", String((e as Error)?.message ?? e)));
  await deleteRecord(u.id).catch(() => Store.deleteVideo(u.id).catch(() => {}));
  await forgetUnsent(AsyncStorage, u.id).catch(() => {});
}

/** -869: the kept copy and a newly picked file are the same video: same size, and the same first and last 1 MB (a few ms; the whole-file hash takes seconds) */
export async function sameVideoFile(keptUri: string, pickedUri: string): Promise<boolean> {
  try {
    const [a, b] = await Promise.all([fileSource(keptUri), fileSource(pickedUri)]);
    if (!(a.size > 0) || a.size !== b.size) return false;
    const n = Math.min(1 << 20, a.size), at = [0, a.size - n];
    const read = (s: typeof a) => Promise.all(at.map((o) => s.read(o, n)));
    return sameBytes(await read(a), await read(b));
  } catch { return false; }
}
