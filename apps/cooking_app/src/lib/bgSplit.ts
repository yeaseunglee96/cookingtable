// 백그라운드에서도 이어 가기 (S15P31E109-795). The split job (splitJobStore, -792) already runs outside any screen, but the phone itself
// paused it as soon as the app left the screen: React Native stops JS timers in the background, and the phone may suspend the app.
// This follows the one split job and, while the original video goes up and the server splits it, keeps the app alive:
//  - Android: a foreground service (modules/split-keepalive) with one ongoing notification — expected finish time, stage n/4, a bar.
//    After the upload it asks the server every POLL_MS (at most FOLLOW_SERVER_MS) and leaves one final notice when the server is done.
//  - iOS: only the short background time iOS allows; no progress notification and no server polling in the background.
//    The upload goes on (from the pieces the server has) when the app is opened again. 792's end notice stays as it was there.
// What it never claims: that anything goes on after the app is swiped away or killed. The service then says what stopped and ends.
// A refused notification permission only hides the notice (Android still runs the service); 동작 줄이기 turns off the moving bar and clock.
import { AccessibilityInfo, AppRegistry, AppState, Platform } from "react-native";
import KeepAlive from "../../modules/split-keepalive";
import { accessToken } from "./auth";
import { analysisPointers, requestApi } from "./analysisTransport";
import { pointersFor, reconcilePointer, viewStatus } from "./durableAnalysis";
import { tokenSubject } from "./ratingcore";
import {
  FOLLOW_SERVER_MS, followEndedFinal, parseDetail, POLL_MS, REDRAW_MS, serverFinal, serverNotice, uploadFinal, uploadNotice,
  type FinalNotice, type KeepAliveNotice,
} from "./bgnotice";
import { setSplitNoticeOwner, splitJobs } from "./splitJobStore";
import { analysisWait } from "./appsvc";
import { phaseRow } from "./splitJob";
import { setBackgroundWait } from "./bgwait";

type Run = {
  id: string; dish: string; lengthS: number; params: Record<string, string>; startedAt: number; android: boolean;
  phase: "upload" | "server"; recordId: string; sentAt: number;
  uploadT0: number | null; uploadP0: number; analysingT0: number | null; analysingP0: number;
  lastDraw: number; lastBody: string;
  /** resolves the headless JS task, which lets the service stop */
  release: () => void;
};

let run: Run | null = null;
/** the last run that showed its own end on Android (noticeSplitEnd stays quiet for it) */
let ownedEnd: string | null = null;
/** a run the phone refused to start the service for (app already in the background); tried again when the app comes back */
let refused: string | null = null;
let taskWait: Promise<void> = Promise.resolve();
let reduceMotion = false;
let installed = false;

// The connected phone paused JS timers after Home despite an active headless task.
const sleep = (ms: number) => Platform.OS === "android" && KeepAlive?.waitForUpdate
  ? KeepAlive.waitForUpdate(ms)
  : new Promise<void>((r) => setTimeout(r, ms));

function draw(r: Run, n: KeepAliveNotice, force = false) {
  if (!r.android || run !== r) return;
  const now = Date.now();
  if (!force && n.body === r.lastBody && now - r.lastDraw < REDRAW_MS) return;
  r.lastDraw = now; r.lastBody = n.body;
  try { KeepAlive?.update(n); } catch { /* the app's own screens still show it */ }
}

function stop(r: Run, final: FinalNotice | null) {
  if (run !== r) return;
  run = null;
  if (r.android) ownedEnd = r.id;
  // on screen the app shows the end itself, as noticeSplitEnd does
  try { KeepAlive?.finish(final && AppState.currentState !== "active" ? final : null); } catch { /* nothing more to do */ }
  r.release();
}

function begin(j: NonNullable<ReturnType<typeof splitJobs.get>>) {
  if (!KeepAlive || refused === j.id) return;
  let release!: () => void;
  taskWait = new Promise<void>((res) => { release = res; });
  const now = Date.now();
  const r: Run = { id: j.id, dish: j.dish, lengthS: j.lengthS, params: j.params, startedAt: j.startedAt, android: Platform.OS === "android",
    phase: "upload", recordId: "", sentAt: 0, uploadT0: null, uploadP0: 0, analysingT0: null, analysingP0: 0, lastDraw: now, lastBody: "", release };
  const first = uploadNotice({ dish: r.dish, lengthS: r.lengthS, detail: j.detail, params: r.params, startedAt: r.startedAt, now, reduceMotion, uploadT0: null, uploadP0: 0 });
  let ok = false;
  try { ok = KeepAlive.start(first); } catch { ok = false; }
  if (!ok) { refused = j.id; release(); return; }
  r.lastBody = first.body;
  run = r;
  ownedEnd = null;
}

function onJob() {
  const j = splitJobs.get();
  const r = run;
  if (!r) {
    // only the automatic split sends the original; start once sendRecipeAnalysis is really sending (not for a quick "login needed" end)
    // S15P31E109-882: "영상을 앱에 보관하는 중…" (the copy kept for reviewing the result) counts too, so the service is up before the copy, not after it
    if (j && !j.end && !j.cancelled && j.mode === "auto" && (parseDetail(j.detail).phase !== "other" || /보관/.test(j.detail))) begin(j);
    return;
  }
  // after the upload the server owns the job; opening or clearing the home card does not stop following it
  if (r.phase === "server") return;
  if (!j || j.id !== r.id || j.cancelled) return stop(r, null);   // 멈추기: nothing more to say
  if (j.end) {
    if (j.end.kind !== "sent") return stop(r, uploadFinal(j));
    r.phase = "server"; r.recordId = j.end.recordId; r.sentAt = Date.now();
    if (r.android) void follow(r); else stop(r, null);
    return;
  }
  const now = Date.now();
  const d = parseDetail(j.detail);
  if (d.phase === "upload" && d.percent !== null && r.uploadT0 === null) { r.uploadT0 = now; r.uploadP0 = d.percent; }
  draw(r, uploadNotice({ dish: r.dish, lengthS: j.lengthS || r.lengthS, detail: j.detail, params: r.params, startedAt: r.startedAt, now, reduceMotion, uploadT0: r.uploadT0, uploadP0: r.uploadP0 }));
}

/** Android only: the same server status the status screen reads, until it ends or FOLLOW_SERVER_MS passes */
async function follow(r: Run) {
  while (run === r) {
    if (Date.now() - r.sentAt > FOLLOW_SERVER_MS) return stop(r, followEndedFinal(r.dish, r.recordId));
    try {
      const owner = tokenSubject(await accessToken());
      if (!owner) return stop(r, null);                            // logged out: this account's job is not shown any more
      const pointer = (await pointersFor(analysisPointers, owner)).find((p) => p.recordId === r.recordId);
      if (!pointer) return stop(r, null);
      const status = await reconcilePointer(analysisPointers, requestApi(owner), pointer, owner);
      if (run !== r) return;
      if (!status) return stop(r, null);
      const view = viewStatus(status, !!pointer.inputRef);
      const final = serverFinal(view.phase, r.dish, r.recordId);
      if (final) return stop(r, final);
      const now = Date.now();
      if (view.phase === "analysing" && r.analysingT0 === null) { r.analysingT0 = now; r.analysingP0 = view.percent ?? 0; }
      // S15P31E109-938: while it waits or is read, the app server counts the videos ahead and the recent reading times (no number of its own otherwise)
      const wait = phaseRow(view.phase) === 1 || phaseRow(view.phase) === 2 ? await analysisWait(r.recordId) : null;
      if (run !== r) return;
      const n = serverNotice({ dish: r.dish, lengthS: pointer.durationSeconds, recordId: r.recordId, phase: view.phase, percent: view.percent,
        etaS: status.progress?.eta_s ?? null, now: Date.now(), startedAt: r.startedAt, reduceMotion, analysingT0: r.analysingT0, analysingP0: r.analysingP0, wait });
      if (n) draw(r, n, true);
    } catch { /* no network for a moment: keep the last notice and ask again */ }
    await sleep(POLL_MS);
  }
}

/** once, at app start (_layout.tsx) */
export function startKeepAlive() {
  if (installed || Platform.OS === "web" || !KeepAlive) return;
  installed = true;
  // S15P31E109-938: the upload's own waits (a piece tried again, a piece that stands still) use the same Android clock as the polling below (bgwait.ts)
  const ka = KeepAlive;
  if (Platform.OS === "android" && ka.waitForUpdate) setBackgroundWait((ms) => ka.waitForUpdate!(ms));
  // the service's JS task: alive while a run is; the service stops when it resolves
  AppRegistry.registerHeadlessTask("SplitKeepAlive", () => () => taskWait);
  setSplitNoticeOwner(() => Platform.OS === "android" && !!splitJobs.get() && (run?.id ?? ownedEnd) === splitJobs.get()?.id);
  AccessibilityInfo.isReduceMotionEnabled().then((v) => { reduceMotion = v; }, () => {});
  AccessibilityInfo.addEventListener("reduceMotionChanged", (v) => { reduceMotion = v; });
  AppState.addEventListener("change", (state) => {
    if (state !== "active" || !refused) return;
    refused = null;
    onJob();
  });
  splitJobs.subscribe(onJob);
}
