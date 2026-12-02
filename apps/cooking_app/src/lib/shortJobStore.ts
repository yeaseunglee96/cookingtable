// The app's one short job (S15P31E109-885): making the phone short outside the share screen, and the phone notification when it ends while
// the app is in the background. The rules are in shortJob.ts (pure, unit tested); this file connects them to the server call, the screens and
// expo-notifications, the same way splitJobStore.ts does for the step split (-792).
import { useSyncExternalStore } from "react";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { AppState, Platform } from "react-native";
import { toast } from "../components/ui";
import { reportError } from "./appsvc";
import * as Pub from "./publish";
import { createShortJobs, endNotice, failureText, jobFor, keepShortJobs, runShort, type ShortJob } from "./shortJob";
import { voiceNotice } from "./shortvoice";
import { askSplitNotice } from "./splitJobStore";
import type { Tone } from "./stylecore";
import type { Rec } from "./types";

export const shortJobs = createShortJobs<Pub.ServerShort>();

// S15P31E109-906: the job is also kept on the phone and put back when the app is opened again (shortJob.keepShortJobs says what comes back: a
// finished short as it was, one that was still being made as a stopped short to make again). The home card reads the store like before, so it
// shows the put-back job as soon as the storage has answered. Started here, when the home screen first loads this file.
const isServerShort = (m: unknown): m is Pub.ServerShort => !!m && typeof m === "object"
  && typeof (m as { media_id?: unknown }).media_id === "string" && typeof (m as { url?: unknown }).url === "string";
export const keptShort = keepShortJobs(shortJobs, AsyncStorage, isServerShort);

export function useShortJob() {
  return useSyncExternalStore(shortJobs.subscribe, shortJobs.get, shortJobs.get);
}

type Notifications = typeof import("expo-notifications");
function native(): Notifications | null {
  if (Platform.OS === "web") return null;
  try { return require("expo-notifications") as Notifications; } catch { return null; }
}

/** a local notice on this phone (no server, no push setup needed); only when the app is not on screen and the person allowed notices.
 *  A refusal is respected: nothing is shown and nothing is asked again here (the home card still shows the end). */
async function noticeShortEnd(job: ShortJob<Pub.ServerShort>, title: string, body: string): Promise<void> {
  const n = native();
  if (!n || AppState.currentState === "active") return;
  try {
    if (!(await n.getPermissionsAsync()).granted) return;
    if (AppState.currentState === "active") return;   // the person came back while this was being asked
    await n.scheduleNotificationAsync({ content: { title, body, data: { kind: "short", jobId: job.id, recordId: job.recId } }, trigger: null });
  } catch { /* the home card still shows it */ }
}

/** said once, by whoever ended the job: a phone notice when the app is in the background; with the app on screen a toast, unless the share
 *  screen of this record and style is open (it shows the end itself, with the voice words as before) */
function tellEnd(job: ShortJob<Pub.ServerShort>) {
  const end = job.end, line = endNotice(job);
  if (!end || !line) return;
  if (AppState.currentState !== "active") { void noticeShortEnd(job, line.title, line.body); return; }
  if (shortJobs.watched(job.recId, job.tone)) {
    if (end.kind === "done" && end.note) toast(end.note);
    else if (end.kind === "failed") toast(end.message, { tone: "error" });
    return;
  }
  toast(line.title, { sub: line.body, tone: end.kind === "failed" ? "error" : "ok" });
}

/** what pressing 숏폼 만들기 did: "started" = a new short is being made; "running" = this record's short in this style already is (a second
 *  press, or the screen came back); "busy" = another short is still being made, one at a time */
export type StartShort = "started" | "running" | "busy";

export function startShort(rec: Rec, tone: Tone, voice: string): StartShort {
  const id = `s${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  // start() only refuses while a short is being made: it is this one (same record and style) or another
  if (!shortJobs.start({ id, recId: rec.id, dish: rec.dish, tone, voice, startedAt: Date.now() })) return jobFor(shortJobs.get(), rec.id, tone) ? "running" : "busy";
  // the same one-time system question the split asks when the person waits elsewhere; a refusal only means no phone notice
  void askSplitNotice();
  void runShort(shortJobs, id, (progress) => Pub.renderShort(rec, tone, { voice: voice || undefined, onProgress: progress }), {
    failed: (e) => {
      const status = (e as { status?: number } | null)?.status;
      // S15P31E109-537: a short that could not be made is reported with its record (not as a nameless report)
      reportError("short.render", String((e as Error)?.message ?? e), { feature: "short", recordId: rec.id, status });
      return failureText(status);
    },
    note: (made) => voiceNotice(!!voice, made.voice_status, made.voice, made.voice_name, voice, made.voice_notice) ?? "",
  }).then((ended) => { if (ended) tellEnd(ended); }).catch(() => { /* telling the end is best effort: the home card shows it */ });
  return "started";
}
