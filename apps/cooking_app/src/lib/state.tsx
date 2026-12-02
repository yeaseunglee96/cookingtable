import { completeQuality, needsQuality } from "./qualityRequired";
import { flushRatings, savedQuality } from "./rating";
import { flushPendingReviews } from "./reviewqueue";
// App-wide state: saved records + the recording being reviewed (draft), persisted through store.ts.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AppState as RNAppState, Platform } from "react-native";
import { coverThumb, keyTime } from "./domain";
import { useRouter } from "expo-router";
import { splitJobs } from "./splitJobStore";
import { blocksNewVideo, INPUT_BUSY } from "./splitJob";
import { notify, toast } from "../components/ui";
import { useConfirmSheet, type ConfirmAsk } from "../components/ConfirmSheet";
import { afterReplaceAnswer, alreadySaved, needsReplaceAsk, type DraftState } from "./draftkeep";
import { draftsAfterDelete, startDraft } from "./draftkeep";   // S15P31E109-969: what a deleted record takes along, and what a kept draft is at start
import { autoReopen } from "./origin";
// S15P31E109-912: the team videos left the app for the server feed; cardByKey finds a feed card kept by lib/feedsvc.ts
import { keptCard, tellDeletesFirst } from "./explorelist";
import { afterRecordDeleted } from "./feedsvc";   // S15P31E109-974: a deleted record's card leaves 둘러보기 at once
import * as Store from "./store";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { keysToWipe } from "./logoutwipe";
import { forgetScore, meetServer, sameScore, type ServerScore } from "./scorecore";
import { detach, readyToSend, sortByAccount } from "./ownercore";
import * as Media from "./media";
import { deleteRecordOnServer, getCover, myStanding, putCover, putInfo, reportError, sendForQueue, serverRecords, svcConfig } from "./appsvc";
import { afterRun, coverFits, coverNeeded, runCovers, wantsServerCover } from "./cover";
import { afterInfoRun, afterRecordSent, infoNeeded, runInfos, unsentCount } from "./infosync";   // S15P31E109-972: the recipe info goes to the server too, and logging out counts what has not gone
import { restoredRec } from "./restorerec";
import { missingSteps, queueMissing } from "./stepcheck";
import { deadSteps, dropDead, forEachSliced, KEEP_DELAY_MS, keepRecord, mergePhotos, SCAN_SLICE, scan, type KeepIO, type Photos } from "./thumbkeep";
import { repickFrom, withRepicked, type Outcome } from "./repick";
import { missionKey, newMissions } from "./missions";
import { afterDelete, deleteSettled, markDeleted, reconcileDeletes, withoutDeleted } from "./deleted";
import { mergeEvaluationCampaign, clearOfflineNotes, clearStaleNotes, hasOfflineNote } from "./delivery";
import { afterStart, enqueue, flush, keepAsking, serverAnswered, settleRun, syncNote, syncStamp, type Run } from "./syncqueue";
import { newBadges } from "./rewards";
import { stampSpot } from "./capturespot";
import { spotOfRecord } from "./capturespotstore";
import type { Card, Rec } from "./types";

// a badge or a finished mission earned by saving a record
export type Reward = { title: string; points: number };

// S15P31E109-696: what making a record's photos again from a picked video came to (repick.ts), or "unsaved": the photos were made but the
// phone could not write them (the save has already told the person), so nothing more is said about them
export type RepickResult = Outcome | { kind: "unsaved" };

// replaceScreen: the screen that asked is a camera or a modal and keeps no place of its own, so opening the review replaces it · ask: other
// words for the sheet · onKeep: runs when the person keeps the steps, before their review opens (the cook screen drops its recording)
export type ReplaceOpts = { replaceScreen?: boolean; ask?: Partial<Omit<ConfirmAsk, "extra" | "extraTone">>; onKeep?: () => void | Promise<void> };   // this question has two answers (draftkeep.ts): no third button

type Ctx = {
  data: Store.Data; ready: boolean;
  draft: Rec | null; draftUri: string | null;
  // -511: a draft kept from before the app was closed comes back at start. S15P31E109-891: it no longer opens 결과 확인 by itself; home's
  // "단계 이어서 확인하기" card does, when the person asks
  deferredDraft: boolean; unavailableDraft: boolean; deferDraft: () => Promise<boolean>; resumeDraft: () => Promise<boolean>;
  // asks "새 영상을 시작할까요?" when steps are being checked (S15P31E109-760): true = go on and replace them. Keeping them opens their review screen
  // and answers false; closing the sheet without choosing answers false and moves nobody. See lib/draftkeep.ts.
  confirmReplaceDraft: (o?: ReplaceOpts) => Promise<boolean>;
  setDraft: (r: Rec | null, uri?: string | null) => void;
  saveRecord: (r: Rec, points: number) => Promise<Reward[]>;
  // S15P31E109-909: the reminder is at hour:minute; a reminder saved before has no minute, which means :00 (lib/remindcore.ts normalizeRemind)
  setRemind: (on: boolean, hour: number, minute?: number) => Promise<void>;
  // send a saved record to the team app service now, or queue it to retry later; returns a short status
  syncToService: (id: string) => Promise<string>;
  retryPending: () => Promise<void>;
  // brings records saved from another phone back into 기록장; returns how many were added
  restoreFromService: () => Promise<number>;
  updateRecord: (id: string, patch: Partial<Rec>) => Promise<boolean>;
  updateRecordIf: (id: string, matches: (record: Rec) => boolean, patch: Partial<Rec>) => Promise<boolean>;
  // S15P31E109-696: makes a saved record's missing step photos again from a video the person picked (it is only read, never kept with the record)
  repickPhotos: (id: string, video: { uri: string; ms: number }, onProgress?: (done: number, total: number) => void) => Promise<RepickResult>;
  deleteRecord: (id: string) => Promise<void>;
  setMarkDefault: (v: boolean) => Promise<void>;
  resetAll: () => Promise<void>;
  // S15P31E109-936: logging out empties this phone of the account (records of every account, videos, queues, caches); nothing is marked deleted
  wipeForLogout: () => Promise<void>;
  // S15P31E109-972: before logging out (which empties the phone): sends what still waits for the server (a record saved a moment ago, its recipe info), waiting at most
  // `maxMs`, and answers how many records still could not go. The logout question says this number.
  settleForLogout: (maxMs?: number) => Promise<number>;
  // -744: the account was deleted; its points, badges and missions leave this phone (the records stay)
  forgetScore: () => Promise<void>;
  // -757: the account was deleted; its records stay on this phone but belong to no account now (the next login takes them on)
  detachRecords: () => Promise<void>;
  cards: () => Card[];
  cardByKey: (key: string) => Card | undefined;
};
const AppState = createContext<Ctx | null>(null);

// -692: the phone side of keeping a record's pictures (thumbkeep.ts decides, this does the file work)
const keepIO = (): KeepIO => ({
  exists: Store.photoAlive,
  kept: Store.keptFolders(),
  keep: Store.keepPhoto,
  video: Store.videoUri,
  shots: (video, steps) => Media.stepShots(video, steps, keyTime),
});
// -692: how many records whose pictures are gone are made again from their video at one start (it reads the video; the rest follow at the next starts)
const REDO_PER_START = 20;
// S15P31E109-972: how long logging out waits for what is still on its way to the server (state.settleForLogout)
const SETTLE_MS = 8000;
// -692: the web keeps a downloaded cover inside the record, in the browser's small storage: only this many records hold one there
const WEB_COVERS = 8;

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [data, setData] = useState<Store.Data>({ records: [], points: 0, markDefault: true, badges: [], missions: [], remind: { on: false, hour: 18 }, pending: [], deleted: [], deleting: [] });
  const [ready, setReady] = useState(false);
  const [draft, setDraftState] = useState<Rec | null>(null);
  const [draftUri, setDraftUri] = useState<string | null>(null);
  const [deferredDraft, setDeferredDraft] = useState(false);
  const [unavailableDraft, setUnavailableDraft] = useState(false);
  const uriRef = useRef<string | null>(null);
  const currentDraft = useRef<Rec | null>(draft);
  const unavailableRef = useRef(unavailableDraft);
  const replacing = useRef(false);
  currentDraft.current = draft; unavailableRef.current = unavailableDraft;
  const [replaceSheet, , chooseReplace] = useConfirmSheet();
  const router = useRouter();
  const confirmReplaceDraft = useCallback(async (o: ReplaceOpts = {}) => {
    if (blocksNewVideo(splitJobs.get())) { toast(INPUT_BUSY); return false; }
    if (!ready || replacing.current) return false;
    const before = currentDraft.current;
    const unavailable = unavailableRef.current;
    const beforeUri = uriRef.current;
    // S15P31E109-883: a draft that is a copy of a record already in the record book has nothing unsaved to lose (draftkeep.alreadySaved), so no question
    const state: DraftState = { draft: before, unavailable, hasVideo: !!beforeUri, saved: alreadySaved(before, ref.current.records) };
    if (!needsReplaceAsk(state)) return true;
    replacing.current = true;
    try {
      const answer = await chooseReplace({ title: "새 영상을 시작할까요?", body: "지금 작성 중인 단계는 이 기기에서 지워져요. 이어서 확인하려면 기존 단계를 유지해 주세요.", confirm: "새 영상 시작", cancel: "기존 단계 유지", icon: "alert-circle-outline", tone: "brand", ...o.ask });
      const step = afterReplaceAnswer(answer, state);
      // 새 영상 시작: only when nothing changed meanwhile (the steps on screen are the ones the question was about)
      if (step === "go") return !blocksNewVideo(splitJobs.get()) && currentDraft.current === before && uriRef.current === beforeUri && unavailableRef.current === unavailable;
      // closed without choosing: nothing was replaced and nobody is moved
      if (step === "stay") return false;
      // 기존 단계 유지: the steps stay, and the person goes on with them — their review screen opens (it used to do nothing at all)
      await o.onKeep?.();
      const kept = currentDraft.current, uri = uriRef.current;
      if (step === "open-review" && kept && uri) {
        if (await Store.keepDraft({ rec: kept, uri, at: new Date().toISOString() })) {
          setDeferredDraft(false);
          if (o.replaceScreen) router.replace("/result"); else router.push("/result");
        } else toast("이어 볼 내용을 열지 못했어요. 다시 시도해 주세요.", { tone: "error" });
      } else toast("이전에 작성하던 단계는 그대로 남겨 두었어요", { sub: "영상 파일을 열 수 없어서 이어서 볼 수는 없어요." });
      return false;
    } finally { replacing.current = false; }
  }, [ready, chooseReplace, router]);
  // S15P31E109-969: a record that is deleted takes its draft along (draftkeep.draftsAfterDelete): the one on screen, the one kept on the phone, and the "kept draft
  // cannot be reopened" mark. A draft has the id of its record and its video is the record's, which the deletion removes: the draft that stayed could never be
  // reopened (home: "이전 영상을 열 수 없어 …", every next video: "새 영상을 시작할까요?"). Everything the plan says is done in one go, with nothing awaited in
  // between, so a draft started meanwhile is not taken for the old one.
  async function forgetDraftsOf(ids: readonly string[]): Promise<void> {
    const kept = await Store.keptDraft();
    const plan = draftsAfterDelete(ids, { draftId: currentDraft.current?.id, keptId: kept?.rec?.id, unavailable: unavailableRef.current });
    const wrote = plan.kept ? Store.keepDraft(null) : null;
    if (plan.screen) { currentDraft.current = null; uriRef.current = null; setDraftState(null); setDraftUri(null); setDeferredDraft(false); }
    if (plan.unavailable) { unavailableRef.current = false; setUnavailableDraft(false); }
    await wrote;
  }
  // the latest data, so several updates in a row build on each other before React re-renders
  const ref = useRef(data);
  // S15P31E109-715: asks the server again for what waited for a connection (see askAgain below); poked at start, on return to the front, ...
  const asking = useRef<ReturnType<typeof keepAsking> | null>(null);
  useEffect(() => { Store.load().then(async (loaded) => {
    // -562: the progress text of a send the last run of the app was in the middle of ("올리는 중… 37%") is not true any more
    // S15P31E109-715: and so are the "could not reach the server" lines (clearStaleNotes also takes those off)
    const d = { ...loaded, records: clearStaleNotes(loaded.records) };
    ref.current = d; setData(d);
    // -511: the draft that was being fixed when the app closed comes back, if its video is still here
    const k = await Store.keptDraft();
    // what the reopen decided (no data, only the kind of path), so a draft that does not come back can be traced.
    // S15P31E109-938 (QA 4회차: "draft.reopen steps=6" read as an app error at 11/17 10:51): it was sent at every start that had a kept draft, also when the
    // draft came back as it should (exists=true, steps>0), so the error list filled with lines that were no error. Only a draft that cannot come back is told now.
    const kind = k ? `scheme=${String(k.uri).split(":")[0]} exists=${Store.videoExists(k.uri)} steps=${k.rec?.steps?.length ?? 0}` : "";
    // S15P31E109-969: a kept draft that cannot come back AND whose record the person deleted is the leftover of a deletion that did not take the draft along
    // (before this fix): it is forgotten here, not told for ever as "이전 영상을 열 수 없어요" (draftkeep.startDraft)
    const start = startDraft(k, Store.videoExists, d.deleted);
    if (kind && start === "unavailable") reportError("draft.reopen", kind);
    if (start === "reopen" && k) { uriRef.current = k.uri; setDraftState({ ...k.rec, steps: dropDead(k.rec.steps, deadSteps(k.rec.steps, Store.photoAlive)) }); setDraftUri(k.uri); setDeferredDraft(!autoReopen(k)); }
    else if (start === "drop") await Store.keepDraft(null);
    else if (start === "unavailable") setUnavailableDraft(true); // keep the old draft even if its video cannot currently be reopened
    // S15P31E109-888: the pictures are looked at a moment after the first screen is up (KEEP_DELAY_MS), not in the same breath as the records are loaded
    // S15P31E109-972: the queue and the restore start together as before; once both are through, what the server still misses goes (afterStart): the fixed steps of a record that was
    // never queued or that the queue gave up on (S22: the app was closed right after saving, and nothing sent them again), then the recipe info
    setReady(true); void afterStart({ queue: retry, restore, steps: sendMissingSteps, infos: sendInfos }); setTimeout(() => { keepAll().catch(() => 0); }, KEEP_DELAY_MS); asking.current?.poke();
  }); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // one queue run at a time: saving and app start can both ask, and two runs would send the same steps twice (409)
  // S15P31E109-557: the answer lists the records this loop sent and the ones it gave up on, so a caller can tell "saved" from "given up"
  const running = useRef<Promise<Run> | null>(null);
  const again = useRef(false);
  function retry(): Promise<Run> {
    if (running.current) { again.current = true; return running.current; }
    const all: Run = { sent: [], dropped: [] };
    running.current = (async () => {
      do { again.current = false; const r = await retryOnce(); all.sent.push(...r.sent); all.dropped.push(...r.dropped); } while (again.current);
      return all;
    })().finally(() => { running.current = null; sendCovers(); sendInfos(); });   // 후속 자료는 기록 저장을 막지 않는다
    return running.current;
  }

  // ---------- 대표 사진 (S15P31E109-692) ----------
  // One small JPEG of each synced record's cover goes to the team server: once, and again when the person changes the cover. A phone that
  // restores the record gets a picture from it. It never blocks the save or the record's own send: it runs after them, one request at a time,
  // and anything that fails (offline, a busy server) is simply asked again at the next run of the queue (app start, after a save, after connecting).
  const covering = useRef<Promise<void> | null>(null);
  const coverAgain = useRef(false);
  function sendCovers(): Promise<void> {
    if (covering.current) { coverAgain.current = true; return covering.current; }
    covering.current = (async () => { do { coverAgain.current = false; await coversOnce(); } while (coverAgain.current); })()
      .catch(() => {}).finally(() => { covering.current = null; });
    return covering.current;
  }
  async function coversOnce() {
    if (!(await svcConfig()).enabled) return;
    // a cover whose file is gone waits for keepAll (which makes it again or takes it off) instead of failing here
    const todo = ref.current.records.filter((r) => coverNeeded(r) && Store.photoAlive(coverThumb(r)));
    if (!todo.length) return;
    const run = await runCovers(todo, async (r, picture) => {
      const jpeg = await Media.coverJpeg(picture);
      if (!jpeg) return "skip";
      await putCover(r.id, jpeg);
      return "sent";
    });
    if (Object.keys(run.sent).length || Object.keys(run.refused).length) await commit((d) => ({ ...d, records: d.records.map((r) => afterRun(r, run)) }));
  }

  // ---------- 레시피 정보 (S15P31E109-972) ----------
  // 재료·인분·난이도·한 줄 소개·팁 stayed on the phone, so logging out (which empties it) and in again brought the record back with an empty recipe card. They go to the
  // server on a call of their own (lib/infosync.ts), the same way as the cover: after the record's own send, one request at a time, never blocking a save, and what fails
  // (offline, a busy server) is asked again at the next run of the queue (app start, a save, connecting) or when the person changes the info (updateRecord). A server that does not
  // have the call yet (404/405) is not asked again until the app is started again; the info then simply stays on the phone as before.
  const informing = useRef<Promise<void> | null>(null);
  const informAgain = useRef(false);
  const infoOff = useRef(false);
  function sendInfos(): Promise<void> {
    if (informing.current) { informAgain.current = true; return informing.current; }
    informing.current = (async () => { do { informAgain.current = false; await infosOnce(); } while (informAgain.current); })()
      .catch(() => {}).finally(() => { informing.current = null; });
    return informing.current;
  }
  async function infosOnce() {
    if (infoOff.current || !(await svcConfig()).enabled) return;
    const todo = ref.current.records.filter(infoNeeded);
    if (!todo.length) return;
    const run = await runInfos(todo, (r, wire) => putInfo(r.id, wire));
    if (run.unsupported) infoOff.current = true;
    if (Object.keys(run.sent).length || Object.keys(run.refused).length) await commit((d) => ({ ...d, records: d.records.map((r) => afterInfoRun(r, run)) }));
  }

  // S15P31E109-972 (S22: a step renamed in the review came back with the AI's name after logging out and in): the queue forgets a record it gave up on and one that was never
  // queued, so a fixed step can stay on the phone alone while the server keeps the AI's reading. At every app start (afterStart, once the queue and the restore are through) and before the
  // phone is emptied (settleForLogout) the server is asked what it has for each record (GET /records answers the latest revision), and the steps it does not have are sent now, on top of
  // the revision this phone knew (lib/stepcheck.ts). A record of another account is not on this account's list, so it is never touched.
  // Answers the records that cannot be sent (fixed on another device meanwhile: sending would put the phone's steps over theirs).
  async function sendMissingSteps(): Promise<string[]> {
    const c = await svcConfig();
    if (!c.enabled || !c.registered) return [];
    const { records: onServer } = await serverRecords();
    const miss = missingSteps(ref.current.records, onServer);
    if (miss.send.length) {
      await commit((d) => queueMissing(d, miss.send));   // each record on top of the revision the server has now, in the queue once
      await retry().catch(() => {});
    }
    return miss.conflict;
  }

  // the covers the server has for records that have no picture on this phone (restored records, or ones whose pictures were lost), newest first,
  // one at a time in the background; nothing here blocks the restore, and a failure is asked again at the next one
  const pulling = useRef(false);
  const webRoom = () => WEB_COVERS - ref.current.records.filter((x) => x.coverSent && x.coverSent === x.coverPhoto && String(x.coverPhoto).startsWith("data:")).length;
  async function pullCovers(ids: string[]) {
    if (pulling.current) return;
    pulling.current = true;
    try {
      for (const id of ids) {
        if (Platform.OS === "web" && webRoom() <= 0) break;
        const r = ref.current.records.find((x) => x.id === id);
        if (!r || r.sample || !wantsServerCover(true, coverThumb(r), Store.photoAlive)) continue;
        let bytes: Uint8Array | null;
        try { bytes = await getCover(id); } catch { return; }
        if (!bytes || !coverFits(bytes)) continue;
        const uri = await Store.putCoverBytes(id, bytes).catch(() => null);
        if (!uri) continue;
        // the server's picture is the cover now (it wins over step photos like an album photo does), and it is not sent back
        await commit((d) => ({ ...d, records: d.records.map((x) => (x.id === id && wantsServerCover(true, coverThumb(x), Store.photoAlive) ? { ...x, coverPhoto: uri, coverSent: uri } : x)) }));
      }
    } finally { pulling.current = false; }
  }

  // ---------- pictures that stay (S15P31E109-692) ----------
  // Every saved record's pictures are copied out of the cache folder into the app's own folder; a picture that is gone is made again from the
  // record's video, or taken off the record (the placeholder shows, not an empty square). Newest records first (they are on the home screen),
  // one at a time, and each record is written as soon as it is done. Idempotent: a record whose pictures all stay is skipped, so it is cheap at
  // every start. Only on the phone: the web keeps its pictures inside the record.
  async function keepAll() {
    if (Platform.OS === "web") return;
    const io = keepIO();
    let redo = REDO_PER_START;
    // S15P31E109-888: a few records at a time, handing the thread back between them, so the screens keep drawing while the files are looked at
    await forEachSliced(ref.current.records.map((r) => r.id).reverse(), SCAN_SLICE, async (id) => {
      const base = ref.current.records.find((x) => x.id === id);
      if (!base || base.sample) return;
      const found = scan(base, io);
      if (!found.copy.length && !found.dead.length && !found.coverCopy && !found.coverDead) return;
      if (found.dead.length && redo-- <= 0) return;
      await keepOne(base, io);
    });
    sendCovers();   // pictures that were gone have been made again: the covers that waited for them can go now
  }
  // keeps one record's pictures and puts the result on the record as it is by then (thumbkeep.mergePhotos)
  async function keepOne(base: Rec, io: KeepIO): Promise<boolean> {
    const next: Photos | null = await keepRecord(base, io).catch(() => null);
    if (!next) return false;
    const cur = ref.current.records.find((x) => x.id === base.id);
    if (!cur || !mergePhotos(cur, base, next)) return false;
    await commit((d) => ({ ...d, records: d.records.map((x) => (x.id === base.id ? { ...x, ...mergePhotos(x, base, next) } : x)) }));
    return true;
  }

  // ---------- 영상에서 사진 다시 만들기 (S15P31E109-696) ----------
  // A saved record with steps that have no photo (restored on another phone, or the pictures were lost and its video is gone) gets them made
  // again from a video the person picked in the gallery. repick.ts decides: the video must be this record's (its length is within 2 s), only
  // the steps without a photo are made, and they are kept like a saved record's. The video is only read here: it is not copied into the record,
  // and the consent and the video upload are not touched. The cover goes to the server through the usual cover sync (sendCovers).
  async function repickPhotos(id: string, video: { uri: string; ms: number }, onProgress?: (done: number, total: number) => void): Promise<RepickResult> {
    const base = ref.current.records.find((x) => x.id === id);
    if (!base || base.sample) return { kind: "none" };
    const out = await repickFrom(base, video.uri, {
      ...keepIO(),
      // the file's own length first. The picker's number is only a fallback for a file that cannot be read, and only on the phone, where it is
      // milliseconds (on the web it is seconds, and the file can always be read): a number in the wrong unit would pass or refuse a video wrongly
      length: (v) => Media.duration(v, Platform.OS !== "web" && video.ms > 0 ? video.ms / 1000 : null),
      shots: (v, steps) => Media.stepShots(v, steps, keyTime, onProgress),
    }).catch((): Outcome => ({ kind: "none" }));
    if (out.kind !== "made") return out;
    // the record as it is NOW (it may have changed while the photos were made): thumbkeep.mergePhotos decides what still fits
    const ok = await commit((d) => ({ ...d, records: withRepicked(d.records, id, base, out.photos) }));
    sendCovers();   // the cover is one of the new photos and is marked as not sent: it goes now (without a server or a login: at the next run)
    return ok ? out : { kind: "unsaved" };
  }

  // S15P31E109-639: tells the server about the records deleted here one by one (`deleting`) until it has them, so no other phone of the
  // account brings them back or keeps them. One run at a time; a record deleted while it runs is told too (the list is read again every
  // round). Offline, not signed in, or a server without the call: it stops, and the ids stay for the next start (restore runs it first).
  const telling = useRef<Promise<void> | null>(null);
  function tellServer(): Promise<void> {
    if (telling.current) return telling.current;
    telling.current = (async () => {
      if (!ref.current.deleting.length || !(await svcConfig()).enabled) return;
      while (ref.current.deleting.length) {
        const id = ref.current.deleting[0];
        try { await deleteRecordOnServer(id); } catch (e) { if (!deleteSettled(e)) return; }
        await commit((d) => ({ ...d, deleting: d.deleting.filter((x) => x !== id) }));
      }
    })().finally(() => { telling.current = null; });
    return telling.current;
  }

  // S15P31E109-715: what waits for the server is asked again without a restart. A deletion made offline stays in `deleting` and used to be told
  // only at the next app start (Galaxy S22, 2026-11-12: the other phone kept the record until the app was closed and opened). Now it is told
  // when the app comes back to the front, when a browser goes online, right after a deletion and, while it still waits, after a growing pause
  // (a phone has no "the connection is back" event without a native module); keepAsking runs one ask at a time, tellServer one tell at a time.
  // The same trips take off the "could not reach the server" lines under the videos (delivery.ts) once the server answers. Answer: true when
  // nothing waits for the server any more. Only an untold deletion keeps asking; a line that is still there waits for the next trip.
  async function askAgain(): Promise<boolean> {
    const c = await svcConfig();
    if (!c.enabled || !c.registered) return true;   // no account on the team server (never connected, or deleted): nothing to ask it
    if (ref.current.deleting.length) await tellServer().catch(() => {});
    if (hasOfflineNote(ref.current.records) && (await serverReachable())) await commit((d) => ({ ...d, records: clearOfflineNotes(d.records) }));
    await flushRatings(id => ref.current.records.find(r => r.id === id)).catch(() => 0);
    await flushPendingReviews(id => ref.current.records.find(r => r.id === id), { log: reportError }).catch(() => 0);   // -852: 서버가 거절했던 확인 완료, -857: 후속 답변·간격·거절 기록
    return !ref.current.deleting.length;
  }
  // true when the team server answers, even with a refusal; false when it cannot be reached (no connection, or no login token to ask with)
  async function serverReachable(): Promise<boolean> {
    try { await myStanding(); return true; } catch (e) { return serverAnswered(e); }
  }
  useEffect(() => {
    const a = keepAsking(askAgain);
    asking.current = a;
    const front = RNAppState.addEventListener("change", (s) => { if (s === "active") void a.poke(); });
    const online = () => { void a.poke(); };
    const web = Platform.OS === "web" && typeof window !== "undefined";
    if (web) window.addEventListener("online", online);
    return () => { front.remove(); if (web) window.removeEventListener("online", online); a.stop(); asking.current = null; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  // S15P31E109-974: 둘러보기 asks for its list only after the deletions made here have reached the server (or a few seconds have passed, explorelist.ts
  // waitForDeletes), or the server's answer could still list the record that was just deleted. Nothing to tell: no wait.
  useEffect(() => {
    tellDeletesFirst(() => (ref.current.deleting.length ? tellServer().catch(() => {}) : null));
    return () => tellDeletesFirst(null);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // 기록 되살리기 (S15P31E109-351): records the server has but this phone does not, as recipe-only records (no video here).
  // Records already on this phone win; points never go down.
  // S15P31E109-639: what the server knows was deleted is honored. The deletions this phone could not tell it yet go first, and a record
  // deleted on another phone leaves this phone too, with its video (a record that is only a recipe has none).
  async function restore(): Promise<number> {
    const c = await svcConfig();
    if (!c.enabled || !c.registered) return 0;
    await tellServer().catch(() => {});
    const [{ records, deleted: serverGone }, standing] = await Promise.all([serverRecords(), myStanding().catch((): ServerScore => ({ points: 0, badges: [] }))]);
    // S15P31E109-757 (QA C-10) · -765 (C-13): first the phone's records are sorted for the account that is logged in (ownercore). The
    // records of another account (sent before, not on this account's server list) are put away with their waiting sends: not shown,
    // never sent, back when their account logs in again. Records this account deleted on another phone count as its own, so that
    // the deletion below still takes them off. A server that does not say who it is leaves everything as before.
    const me = standing.user;
    const mineOnServer = new Set([...records.map((r) => r.client_id), ...(serverGone ?? [])]);
    const sortFor = (d: Store.Data) => {
      if (!me) return { data: d, switched: false, changed: false };
      const s = sortByAccount(d.records, d.pending, d.others, me, mineOnServer);
      return { data: { ...d, records: s.records, pending: s.pending, others: s.others, sortedFor: me }, switched: s.switched, changed: s.changed || d.sortedFor !== me };
    };
    const sorted = sortFor(ref.current);
    const now = sorted.data;
    for (const id of reconcileDeletes(now, serverGone).removed) { await Store.deleteVideo(id).catch(() => {}); Store.deleteThumbs(id); }
    // -744: whose score this is decides how the phone and the server meet (another account takes its own score; see scorecore)
    // -765: so does a phone that held another account's records, also when it never knew whose its score was
    const score = meetServer(now, standing, sorted.switched);
    const have = new Set(now.records.map((r) => r.id));
    // -510 (phone check): a server record with no steps (an early upload, 0단계 · 0:00) came back as an empty row that
    // opened an empty card; it is not a recipe, so it is not restored, and a copy restored before is dropped
    const junk = now.records.filter((r) => r.restored && !r.steps.length).map((r) => r.id);
    // S15P31E109-557: a record deleted on this phone stays deleted here (it would come back from a server that does not know it was
    // deleted). S15P31E109-639: so does one the server says was deleted on any phone (the server leaves it out of the list itself)
    // S15P31E109-972: the mapping is lib/restorerec.ts (the steps are the server's latest revision, and the recipe info it kept comes back with them)
    const add: Rec[] = withoutDeleted(records, markDeleted(now.deleted, serverGone ?? [])).filter((r) => !have.has(r.client_id) && r.steps.length > 0).map((r) => restoredRec(r, me));
    // 서버의 평가 매핑은 기존 로컬 기록에도 보존하고 구버전의 누락 응답으로 지우지 않는다.
    const evaluationById = new Map(records.filter(r => !!r.evaluation_campaign_id).map(r => [r.client_id, r.evaluation_campaign_id!]));
    const evaluationChanged = now.records.some(r => evaluationById.has(r.id) && r.evaluationCampaignId !== evaluationById.get(r.id));
    const withCover = records.filter((r) => r.has_cover).map((r) => r.client_id).reverse();
    const deletes = reconcileDeletes(now, serverGone);   // the same object when the server's list changes nothing here
    if (!add.length && !junk.length && !evaluationChanged && !sorted.changed && deletes.data === now && sameScore(score, ref.current)) { pullCovers(withCover).catch(() => {}); return 0; }
    await commit((d) => {
      const again = sortFor(d);   // the latest data: a save or a send may have landed while the server was asked
      const next = reconcileDeletes(again.data, serverGone).data;
      const s = meetServer(next, standing, again.switched);   // -744 · -765
      return { ...next, records: [...add, ...next.records.filter((r) => !junk.includes(r.id)).map(r => mergeEvaluationCampaign(r,evaluationById.get(r.id)))].sort((a, b) => a.date.localeCompare(b.date)),
        points: s.points, badges: s.badges, badgeAt: s.badgeAt ?? next.badgeAt, missions: s.missions, pointsOf: s.pointsOf };
    });
    if (sorted.switched) toast("다른 계정의 기록은 이 휴대폰에 따로 두었어요", { sub: "그 계정으로 다시 로그인하면 보여요" });
    pullCovers(withCover).catch(() => {});
    return add.length;
  }

  // sends every queued record once; successes store the server's step revision. Answers which records were sent and which given up.
  async function retryOnce(): Promise<Run> {
    if (!ref.current.pending.length || !(await svcConfig()).enabled) return { sent: [], dropped: [] };
    // S15P31E109-757 (QA C-10): just after another account logged in, the queue may still hold the last account's records (settings asks
    // for the queue before 되살리기, and a rename sends at once). Nothing goes until the phone has sorted its records for the account the
    // server says is logged in; sorting puts another account's records away with their waiting sends.
    let me: string | undefined;
    try { me = (await myStanding()).user; } catch { return { sent: [], dropped: [] }; }   // no answer: the sends would not get through either
    if (!readyToSend(ref.current.sortedFor, me)) {
      await restore().catch(() => 0);
      if (!readyToSend(ref.current.sortedFor, me) || !ref.current.pending.length) return { sent: [], dropped: [] };
    }
    // the records this run sends; one queued while it is sending is not in it and must survive the commit below (S15P31E109-557)
    const started = ref.current.pending;
    const revs: Record<string, number> = {};
    // S15P31E109-639: what each record looked like when its send began, and the records the server says were deleted on another phone
    const stamps: Record<string, string> = {};
    const gone: string[] = [];
    const r = await flush(started, async (id) => {
      const rec = ref.current.records.find((x) => x.id === id)!;
      stamps[id] = syncStamp(rec);
      // S15P31E109-972: a send the server refuses (409: steps changed on another device; 4xx: it will not take these steps) was dropped or retried without a trace, so a person's
      // fixed steps could stay off the server and nobody could tell why. Now the refusal is told (status and code only, the record id: no names), like review.resend is.
      let out: Awaited<ReturnType<typeof sendForQueue>>;
      try { out = await sendForQueue(rec); }
      catch (e) {
        const { status, code } = e as { status?: number; code?: string };
        if (typeof status === "number" && status >= 400 && status < 500) reportError("sync.refused", `status=${status} code=${code ?? "-"} tries=${started.find((p) => p.id === id)?.tries ?? 0}`, { recordId: id, status });
        throw e;
      }
      if (out.outcome === "conflict") reportError("sync.conflict", "steps changed on another device", { recordId: id, status: 409 });
      if (out.stepRev) revs[id] = out.stepRev;
      if (out.outcome === "gone") gone.push(id);
      return out.outcome;
    }, (id) => ref.current.records.some((x) => x.id === id));
    // a record deleted on another phone leaves this phone too, with its video
    for (const id of gone) { await Store.deleteVideo(id).catch(() => {}); Store.deleteThumbs(id); }
    let changed: string[] = [];
    await commit((d) => {
      // -692: a record sent again may try its cover again (coverBad: a picture the server refused, maybe because it did not have the record yet)
      // S15P31E109-972: and its recipe info (infoBad: a text the server refused, e.g. 404 record_not_found: the record was not on the server)
      const records = d.records.filter((x) => !gone.includes(x.id)).map((x) => (revs[x.id] ? { ...afterRecordSent(x), stepRev: revs[x.id], coverBad: undefined } : x));
      // a record that changed while it was being sent (a new dish name, a consent switched off) goes back in the queue instead of
      // leaving it as sent: the send in flight put the old values on the server, and asking again while it was queued did nothing
      const settled = settleRun(d.pending, started, r, stamps, (id) => { const x = records.find((y) => y.id === id); return x && syncStamp(x); });
      changed = settled.changed;
      return { ...d, records, pending: settled.queue.filter((p) => !gone.includes(p.id)), deleted: gone.length ? markDeleted(d.deleted, gone) : d.deleted };
    });
    await flushRatings(id => ref.current.records.find(r => r.id === id)).catch(() => 0);
    // -852: 기다리는 확인 완료도 보내되, 후속 자료라 "서버에도 저장했어요"(syncToService)가 이것을 기다리지 않게 한다
    void flushPendingReviews(id => ref.current.records.find(r => r.id === id), { log: reportError }).catch(() => 0);
    if (changed.length) again.current = true;   // send them now: the loop in retry() goes round once more
    return { sent: r.sent, dropped: r.dropped };
  }

  const commit = useCallback(async (f: (d: Store.Data) => Store.Data) => {
    const next = f(ref.current);
    ref.current = next;
    setData(next);
    // -511: a failed write is told, never shown as saved (it stays in memory for this session)
    if (!(await Store.save(next))) { notify("저장하지 못했어요", "휴대폰 저장 공간이 부족할 수 있어요. 공간을 비우고 다시 시도해 주세요."); return false; }
    return true;
  }, []);

  const value = useMemo<Ctx>(() => {
    const cards = () => [
      ...data.records.slice().reverse().map((r): Card => ({ key: r.id, recId: r.id, dish: r.dish, by: "나", duration: r.duration, steps: r.steps, cover: coverThumb(r) })),
    ];
    return {
      data, ready, draft, draftUri, deferredDraft, unavailableDraft, confirmReplaceDraft,
      deferDraft: async () => {
        if (!draft || draft.sample) return true;
        if (!draftUri) return false;
        const ok = await Store.keepDraft({ rec: draft, uri: draftUri, at: new Date().toISOString(), deferred: true });
        if (ok) setDeferredDraft(true);
        return ok;
      },
      resumeDraft: async () => {
        if (!draft || !draftUri) return false;
        const ok = await Store.keepDraft({ rec: draft, uri: draftUri, at: new Date().toISOString() });
        if (ok) setDeferredDraft(false);
        return ok;
      },
      setDraft: (r, uri) => {
        setDeferredDraft(false);
        setUnavailableDraft(false);
        currentDraft.current = r; setDraftState(r);
        if (uri !== undefined) { setDraftUri(uri); uriRef.current = uri; }
        // -511: every change is kept on the phone right away; a cleared draft is forgotten
        const u = uriRef.current;
        Store.keepDraft(r && u && !r.sample ? { rec: r, uri: u, at: new Date().toISOString() } : null);
      },
      // saving may earn badges; their points are added here once and the new ones are returned for a message
      saveRecord: async (draftRec, points) => {
        // 화면을 우회해 호출해도 미평가 AI 기록은 저장·요리 점수 적립 전에 멈춘다.
        if (needsQuality(draftRec) && !completeQuality(await savedQuality(draftRec))) throw new Error("두 품질 평가를 먼저 저장해 주세요.");
        // -692: the record's pictures are copied out of the cache folder before it is written (best effort: a failure keeps the old addresses
        // and keepAll tries again at the next start). The video was stored just before, so a picture the cache already lost is made again from it.
        const kept = draftRec.sample ? null : await keepRecord(draftRec, keepIO()).catch(() => null);
        // S15P31E109-873: where the phone stood when the video was filmed (kept by record id since its split began; best effort, this phone only)
        const spot = draftRec.spot ? undefined : await spotOfRecord(draftRec.id);
        const r: Rec = stampSpot(kept ? { ...draftRec, ...kept } : draftRec, spot);
        let earned: Reward[] = [];
        const ok = await commit((d) => {
          const records = [...d.records.filter((x) => x.id !== r.id), r];
          const badges = newBadges(records, d.badges), missions = newMissions(records, d.missions);
          earned = [...badges.map((b) => ({ title: b.title, points: b.points })), ...missions.map((m) => ({ title: `미션 · ${m.title}`, points: m.points }))];
          return {
            ...d, records, points: d.points + points + earned.reduce((n, b) => n + b.points, 0),
            badges: [...d.badges, ...badges.map((b) => b.id)], badgeAt: { ...d.badgeAt, ...Object.fromEntries(badges.map((b) => [b.id, r.date])) }, missions: [...d.missions, ...missions.map((m) => missionKey(m))],
          };
        });
        if (!ok) throw new Error("record not saved"); // -511: the card does not say "저장했어요"
        return earned;
      },
      setRemind: (on, hour, minute = 0) => commit((d) => ({ ...d, remind: { on, hour, minute } })).then(() => {}),
      syncToService: async (id) => {
        if (!(await svcConfig()).enabled) return "";
        await commit((d) => ({ ...d, pending: enqueue(d.pending, id) }));
        const run = await retry();
        // S15P31E109-557: "서버에도 저장했어요" only when it was sent; a record the run gave up on (409, too many tries) is not saved
        return syncNote(id, run, ref.current.pending.some((p) => p.id === id));
      },
      retryPending: () => retry().then(() => {}),
      restoreFromService: () => restore().catch(() => 0),
      updateRecord: (id, patch) => commit((d) => ({ ...d, records: d.records.map((r) => (r.id === id ? { ...r, ...patch } : r)) })).then((ok) => {
        if ("cover" in patch || "coverPhoto" in patch) sendCovers();   // -692: a cover the person changed goes to the server (nothing happens when it is the same)
        if (ok && "info" in patch) sendInfos();   // S15P31E109-972: so does the recipe info (infoNeeded: nothing is asked of the server when it is the one it already has)
        // -950 (QA 11/19: the pasta post went up with 0 photos): a saved record checked again takes the draft's steps, whose photos sit in the
        // cache folder. They were copied to the record's own folder only at the next start (keepAll), and a nearly full phone empties the cache
        // before that. Now they are copied right away.
        if (ok && "steps" in patch && Platform.OS !== "web") {
          const base = ref.current.records.find((x) => x.id === id);
          if (base && !base.sample) void keepOne(base, keepIO()).catch(() => false);
        }
        return ok;
      }),
      updateRecordIf: (id, matches, patch) => {
        const current = ref.current.records.find(r => r.id === id);
        if (!current || !matches(current)) return Promise.resolve(false);
        return commit(d => ({ ...d, records: d.records.map(r => r.id === id ? { ...r, ...patch } : r) }));
      },
      repickPhotos,
      // S15P31E109-557: the id is remembered so 기록 되살리기 does not bring the record back from the server
      // S15P31E109-639: and the server is told (afterDelete puts the id in `deleting`), so no other phone of the account brings it back
      // or keeps it either. Not waited for: offline, the id stays and is told when the app comes back to the front, when the connection
      // is back, or at the next start (S15P31E109-715: asking again, not only at the next start)
      deleteRecord: async (id) => {
        await Store.deleteVideo(id); Store.deleteThumbs(id); await commit((d) => afterDelete(d, id));
        await forgetDraftsOf([id]);   // S15P31E109-969: the record's draft goes with it (screen, kept on the phone, "cannot be reopened" mark)
        if (asking.current) void asking.current.poke(); else tellServer().catch(() => {});
        // S15P31E109-974: 둘러보기 may list this record's card (my own video, kept in its list and in the offline copy): both are emptied, and the list
        // is asked for again once the server has the deletion. Not waited for, and it cannot fail the deletion.
        afterRecordDeleted();
      },
      setMarkDefault: (v) => commit((d) => ({ ...d, markDefault: v })).then((ok) => {}),
      // S15P31E109-972: logging out empties the phone, so what still waits for the server goes first: a record saved a moment ago (its fixed steps), its recipe info.
      // It waits at most `maxMs` (a bad connection must not hold the person), and answers how many records could not go, which is what the question tells.
      settleForLogout: async (maxMs = SETTLE_MS) => {
        let stuck: string[] = [];
        const work = (async () => {
          if (ref.current.pending.length) await retry().catch(() => {});
          stuck = await sendMissingSteps().catch(() => []);
          await sendInfos().catch(() => {});
        })();
        let timer: ReturnType<typeof setTimeout> | undefined;
        await Promise.race([work, new Promise<void>((resolve) => { timer = setTimeout(resolve, maxMs); })]);
        if (timer) clearTimeout(timer);
        return unsentCount(ref.current.records, ref.current.pending, stuck);
      },
      forgetScore: () => commit((d) => ({ ...d, ...forgetScore() })).then(() => {}),
      detachRecords: () => commit((d) => ({ ...d, records: detach(d.records), sortedFor: undefined })).then(() => {}),
      resetAll: async () => {
        // -757: the records of other accounts kept on this phone are this device's records too
        const ids = [...ref.current.records, ...Object.values(ref.current.others ?? {}).flatMap((b) => b.records)].map((r) => r.id);
        for (const id of ids) { await Store.deleteVideo(id); Store.deleteThumbs(id); }
        // "이 기기의 기록 모두 지우기" is for this device only (S15P31E109-639): the ids are skipped here (`deleted`) but not told to the
        // server, so the person's other phones keep their records. Deletions that are still waiting to be told stay.
        await commit((d) => ({ records: [], points: 0, markDefault: true, badges: [], missions: [], remind: ref.current.remind, pending: [], deleted: markDeleted(d.deleted, ids), deleting: d.deleting, sortedFor: d.sortedFor }));
        await forgetDraftsOf(ids);   // S15P31E109-969: the drafts of the records that are gone (a draft of a record that was never saved stays)
      },
      // S15P31E109-936 (장효준 결정 11/17): 로그아웃하면 이 휴대폰을 비운다. resetAll과 달리 지운 기록을 "삭제됨"으로 표시하지 않아서 같은 계정으로
      // 다시 로그인하면 서버의 기록이 돌아온다. 아직 서버에 알리지 못한 삭제(deleted·deleting)는 남겨 지운 기록이 되살아나지 않게 한다.
      wipeForLogout: async () => {
        const all = [...ref.current.records, ...Object.values(ref.current.others ?? {}).flatMap((b) => b.records)];
        for (const r of all) { await Store.deleteVideo(r.id).catch(() => {}); Store.deleteThumbs(r.id); }
        await commit((d) => ({ records: [], points: 0, markDefault: true, badges: [], badgeAt: {}, missions: [], remind: d.remind, pending: [], others: {},
          deleted: d.deleted, deleting: d.deleting, pointsOf: undefined, sortedFor: undefined }));
        setDraftState(null); setDraftUri(null);
        const keys = await AsyncStorage.getAllKeys().catch(() => [] as readonly string[]);
        await AsyncStorage.multiRemove(keysToWipe(keys)).catch(() => {});
      },
      cards,
      cardByKey: (key) => cards().find((c) => c.key === key) ?? keptCard(key),
    };
  }, [data, ready, draft, draftUri, deferredDraft, unavailableDraft, commit, confirmReplaceDraft]);
  return <AppState.Provider value={value}>{children}{replaceSheet}</AppState.Provider>;
}

export function useApp() {
  const c = useContext(AppState);
  if (!c) throw new Error("AppStateProvider missing");
  return c;
}
