import { completeQuality, needsQuality } from "../lib/qualityRequired";
// 결과 확인: look first, then decide (S15P31E109-743). Tapping a step (its row, or its number or bar on the timeline) sends the video to
// its start and plays only that step, over and over. The two buttons under it are 맞아요 (confirm, then on to the next step not
// confirmed yet) and 수정할래요, which opens the fix view of that step (components/StepEditor.tsx): what the step is, the timeline to drag,
// right under it the start and end with −5 … +5 s buttons (the video follows to the frame), the name, and a folded 더 보기
// with split / join / move the whole step / delete (S15P31E109-780 put the ends under the timeline and above the name). 완료 confirms the
// step and goes back to the list; it is pinned above the scrolling part of the fix view, and again at the end of it.
// S15P31E109-799: the fix view also takes the scene the video shows: 여기서 시작 / 여기서 끝 / 여기서 나누기 (here / cutHere below, the time asked of the
// player through `clockRef`), and the name box has names to tap (pickName; lib/labelsuggest.ts). They go through commit() like every other edit.
// S15P31E109-800 (제품 책임자): while a step is being fixed, a tap on another step's bar of the timeline, or 이전 단계 / 다음 단계, finishes it the way 완료
// does (closeEdit(true, to): the same code, so points, journal and confirm rules are the same) and opens the fix view of that step with the video paused
// on its first frame (jumpTo below; lib/stepjump.ts). A line with 되돌리기 follows for about 3 s: it takes the finish back and returns to the first step.
// S15P31E109-903 (사용자 결정): the list has no step lock any more. A tapped step sends the video to its start and it plays on; when the video moves on
// or the person moves it with the video's own bar, the step looked at follows the time (lib/playjump.ts followStep), which never moves the video. The fix
// view's preview still loops its step, but stops looping when the person moves the video out of it (Player onLeaveRange).
// The user's corrections are the human-reviewed signal the team wants. Before S15P31E109-743, a circle confirmed a step without watching
// it, a boundary being fixed did not move the video, and a video that had finished ignored the taps (see components/Player.tsx).
// The logic that needs no screen (next step, the step edge buttons, what the action block offers) is in lib/stepreview.ts. The
// review journal, the rating sheet, the follow-up and the accept buttons are S15P31E109-573 and work as before.
//
// S15P31E109-760 (제품 책임자가 갤럭시 S22로 시험): (1) the rating sheet no longer opens on arrival, it is asked when the person moves on to
// the card after looking at the steps (or from its button); (2) the timeline's numbers and bars pick a step; (3) the buttons under the list
// are part of the page, not a bar pinned to the bottom; (8) 모두 맞아요 is a button, not a small underlined text; (9) every step edit can be
// taken back (lib/stepHistory.ts: 되돌리기 · 다시 하기, and back to the AI's split), the fix view is for people who are not video editors,
// and "4단계를 고쳤어요 · 되돌리기" follows 완료; (6) the Android back key closes the fix view first.
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState, type ComponentRef } from "react";
import { Keyboard, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, useWindowDimensions, View, type ViewStyle } from "react-native";
import { Image } from "expo-image";
import { keepIn } from "../components/Photo";
import { SafeAreaView } from "react-native-safe-area-context";
import { useConfirmSheet } from "../components/ConfirmSheet";
import { acceptedNote, afterAcceptButton, finishSavedNote, saveOnFinish, savedToMine } from "../lib/reviewsave";
import { recordFromDraft, saveDraftToMine } from "../lib/savedraft";
import * as Store from "../lib/store";
import { Player } from "../components/Player";
import { RateSheet } from "../components/RateSheet";
import { RatingRow } from "../components/RatingRow";
import { StepEditor } from "../components/StepEditor";
import { UndoBar } from "../components/UndoBar";
import { answer, askedIds, flushRatings, savedQuality } from "../lib/rating";
import { ratingDue, resultRatingKey } from "../lib/ratingcore";
import type { RatingInput } from "../lib/readtrail";
import { Timeline } from "../components/Timeline";
import { Button, Icon, toast } from "../components/ui";
import { deleteSegment, editStep, fillThumbs, fixes, keyTime, mmss, moveSegment, needsThumb, POINTS, splitAt, stepSpan } from "../lib/domain";
import * as Media from "../lib/media";
import { originLine } from "../lib/origin";
import { backOnResult } from "../lib/backplan";
import { backToTab } from "../lib/nav";
import { completeReview, recordReviewChange, recoverReviewDraft, retractReviewChanges, type ChangeKind, captureVideoIdentity, flushReview, flushVideoIdentity, journalSteps, observeReview, reviewFollowup, sendFollowup, requestRepeatRelabel } from "../lib/reviewqueue";
import { reportError } from "../lib/appsvc";
import { checkedEveryStep, sameStepContent } from "../lib/reviewdecision";
import { useApp } from "../lib/state";
import { canResetToFirst, canRedo, canUndo, emptyHistory, entryOf, nextRedo, nextUndo, opsOf, pointOf, record, redo, since, undo, undoAll, undoTo, type History, type Moved } from "../lib/stepHistory";
import { barPlan, confirmAll, confirmStep, deleteNote, edgeTime, fixedText, hasLooked, nextUnconfirmed, nudgeEdge, setEdgeAt, WHAT, type Edge, type Link } from "../lib/stepreview";
import { BOX_MAX_HEIGHT } from "../lib/inputlimits";
import { backText, EMPTY_NAME_ASK, JUMP_GUARD_MS, JUMP_NOTICE_MS, jumpNotice, jumpPlan, neighbourStep } from "../lib/stepjump";
import { FOLLOW_HOLD_MS, followStep, stopAtEnd, type Hold } from "../lib/playjump";
import { C, s } from "../lib/theme";
import type { Step } from "../lib/types";
import { useBackHandler } from "../lib/useBackHandler";

// the name a step had when its fix view opened, to go back to; and what the line after a jump needs to put the fix view of the step we came from back as it was
type Baseline = { index: number; start: number; end: number; count: number; label: string };
type JumpBack = { from: number; to: number; mark: number; baseline: Baseline | null; session: number };

const PRIMARY = { start: "한 단계씩 확인하기", resume: "이어서 확인하기", make: "레시피 카드 만들기", done: "완료" } as const;
const LINKS = { all: "모두 맞아요", none: "확인하지 않고 계속", rest: "나머지는 그대로 두고 카드 만들기", skip: "카드 만들기로 건너뛰기" } as const;

// the draft is cleared once the card is saved; a screen that is still in the stack under the card has nothing to show, so when the person
// comes back to it (the back arrow on the card) it removes itself, instead of redirecting and leaving two home screens (S15P31E109-760)
// S15P31E109-964: it leaves for home (backToTab drops what is above the tabs), not one screen back: a result opened from the 영상 분석 상태 screen has that screen under
// it, and "one back" landed there (a stale screen offering the steps again). The Android back key is answered on the card itself now (app/card.tsx); this is what
// is left for the ways that do not go through it (iOS swipe, the browser's back button).
function Gone() {
  const router = useRouter();
  useFocusEffect(useCallback(() => { backToTab(router, "/"); }, [router]));
  return null;
}

export default function Result() {
  const router = useRouter();
  const [confirmSheet, ask] = useConfirmSheet();
  const { draft, draftUri, setDraft, deferDraft, data, saveRecord, updateRecord, syncToService } = useApp();
  const [preview, setPreview] = useState<NonNullable<typeof draft>["steps"] | null>(null);
  const [nameValue, setNameValue] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);
  const savingRef = useRef(false);
  const [journalConflict, setJournalConflict] = useState(false);   // S15P31E109-882: the saved edit history could not be read (a plain mismatch is mended, see the effect below)
  const [recheck, setRecheck] = useState(0);
  const [recovering, setRecovering] = useState(true);
  const [open, setOpen] = useState<number | null>(null);   // the step whose fix view is open
  const [look, setLook] = useState<number | null>(null);   // the step being looked at: follows the video's time (-903)
  const [previewing, setPreviewing] = useState(false);     // the fix view plays its step over and over until something is changed
  const [nameBaseline, setNameBaseline] = useState<Baseline | null>(null);
  const [keyboardVisible, setKeyboardVisible] = useState(false);
  const scrollRef = useRef<ComponentRef<typeof ScrollView>>(null);
  const stepOffsets = useRef<Record<number, number>>({});
  const actionY = useRef(0);   // where the action block under the timeline starts
  const stayPut = useRef(false);   // a step was picked on the timeline: the page must not scroll away from it, the next tap is on the timeline too
  const focusedStep = useRef<number | null>(null);
  useEffect(() => {
    if (Platform.OS !== "android") return;
    const show = Keyboard.addListener("keyboardDidShow", () => {
      setKeyboardVisible(true);
      setTimeout(() => { const i = focusedStep.current; if (i !== null) scrollRef.current?.scrollTo({ y: Math.max(0, (stepOffsets.current[i] ?? 0) - 20), animated: true }); }, 120);
    });
    const hide = Keyboard.addListener("keyboardDidHide", () => setKeyboardVisible(false));
    return () => { show.remove(); hide.remove(); };
  }, []);
  const [seek, setSeek] = useState<{ t: number; n: number; play?: boolean }>();
  const clockRef = useRef<(() => number) | null>(null);   // asks the player where the video is right now (S15P31E109-799)
  const lastN = useRef(0);
  const holdRef = useRef<Hold>(null);   // -903: a step was just tapped: old time reports do not move the step looked at for a moment
  // -950: the step the video already stopped at the end of. -958: a hook, so it stays above the early return below (if (!draft) return): it sat
  // under it and saving the card (which clears the draft) closed the app with "Rendered fewer hooks than expected"
  const endStopped = useRef<number | null>(null);
  const lastOk = useRef(0);
  const lastGo = useRef(0);
  const comeBack = useRef<number | null>(null);   // the row to bring into view when the list is back after 완료
  const [now, setNow] = useState(0);
  const [accepted, setAccepted] = useState<"sent" | "local" | null>(null);
  const [previousCompleted, setPreviousCompleted] = useState(false);
  // 평가 창 (S15P31E109-573): it does not open by itself on arrival any more (S15P31E109-760). Which results were rated or skipped is read
  // here, so that moving on to the card knows whether to ask; the button on the screen always opens it
  const [ratingOpen, setRatingOpen] = useState(false);
  // S15P31E109-886: the latest rating saved for this result (undefined: not read yet, null: none). A rated result is not asked about again: it says
  // 평가 완료 ★ with 다시 평가하기 (components/RatingRow.tsx) and ends with 마치기. The server keeps every rating; this is only what the screen shows.
  const [savedRating, setSavedRating] = useState<RatingInput | null | undefined>(undefined);
  const feedbackDone = completeQuality(savedRating ?? undefined);
  const [askedKeys, setAskedKeys] = useState<readonly string[]>([]);
  const afterRating = useRef<(() => void) | null>(null);   // what to do when the sheet closes (go on to the card)
  useEffect(() => {
    let active = true;
    setSavedRating(undefined);
    if (draft) {
      askedIds().then(ids => { if (active) setAskedKeys(ids); }).catch(() => {});
      savedQuality(draft).then(input => { if (active) setSavedRating(completeQuality(input) ? input : null); }).catch(() => { if (active) setSavedRating(null); });
    }
    return () => { active = false; };
  }, [draft?.id, draft?.readId]);
  async function rated(input?: RatingInput) {
    if (!draft || !completeQuality(input)) return;
    await answer(draft.id, input, draft);
    setRatingOpen(false);
    setAskedKeys((keys) => [...keys, resultRatingKey(draft)]);
    setSavedRating(input ?? null);   // the prompt is gone at once, also after rating again; the rating is sent below, whenever the record is on the server
    // answered or skipped: go on to what the person was doing (the card), then send the rating in the background
    const go = afterRating.current;
    afterRating.current = null;
    go?.();
    if (input) { await flushRatings(id => data.records.find(r => r.id === id)).catch(() => 0); }
  }
  const [accepting, setAccepting] = useState(false);
  const [followup, setFollowup] = useState<Awaited<ReturnType<typeof reviewFollowup>>>(null);
  const [followupMessage, setFollowupMessage] = useState("");
  const [repeatReason, setRepeatReason] = useState("");
  const [repeatOpen, setRepeatOpen] = useState(false);
  const [followupBusy, setFollowupBusy] = useState(false);
  // wide screens (PC web, tablets): video on the left, steps on the right instead of a video band on top
  const { width, height } = useWindowDimensions();
  const wide = width >= 900;
  // S15P31E109-883: the video's band is one fixed size per window: 16:9, at most 40 % of the window's height (see the render below)
  const bandHeight = Math.min(Math.round(width * 9 / 16), Math.round(height * 0.4));
  // 되돌리기 · 다시 하기 (S15P31E109-760): every edit of the steps goes through commit() below and lands here
  const [hist, setHist] = useState<History>(emptyHistory());
  const histRef = useRef(hist);
  const putHist = (h: History) => { histRef.current = h; setHist(h); };
  const sessionMark = useRef(0);   // how many edits there were when the fix view opened: 되돌리기 after 완료 takes back everything since
  const [undoBar, setUndoBar] = useState<{ text: string; len: number; step: number; back?: JumpBack } | null>(null);
  const lastJump = useRef(0);   // when the last move to another step began (S15P31E109-800)
  const [bulk, setBulk] = useState(false);   // 모두 맞아요 was pressed: the steps show as confirmed for a moment, then the card opens
  const bulkTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(bulkTimer.current), []);
  // -486 (진미리, 삼성폰): a step made by 나누기 (or moved by 앞당기기·미루기·dragging) showed an empty photo until some
  // other button redrew the list. Take the photo again for every step without one, right after the edit, and put it on
  // the step only if that step still covers the same stretch.
  const live = useRef(draft);
  const finished = useRef(false);
  live.current = draft;
  const tried = useRef(new Set<string>());
  const [shooting, setShooting] = useState(0);
  useEffect(() => { putHist(emptyHistory()); setUndoBar(null); }, [draft?.id, draft?.readId]); // a new draft starts with nothing to undo
  useEffect(() => {
    if (!draft) return;
    observeReview(draft).then(() => recoverReviewDraft(draft)).then(async recovered => {
      let steps = recovered.steps, conflict = recovered.conflict;
      // S15P31E109-882 (QA 11/16: "저장된 수정 이력과 초안이 달라" and 맞아요 / 수정할래요 that did nothing): the draft and the on-device edit history differ when the result is
      // opened again from the server (its draft is made from the server's first steps) after edits were made, or after the app was closed between the two writes. The
      // history is written before every edit and is what goes to the server as the person's review, so the draft follows it: the steps come back as the person left them
      // and every button works, instead of a screen that waits for an operator. The history itself is not changed.
      if (conflict) {
        const saved = await journalSteps(draft);
        if (saved) { steps = saved; conflict = false; toast("저장해 둔 수정 내용으로 이어서 볼게요"); }
      }
      setJournalConflict(conflict);
      if (steps !== draft.steps) setDraft({ ...draft, steps });
      setRecovering(false);
      if (draftUri) captureVideoIdentity(draft, draftUri).catch(() => {});
    }).catch((e) => { reportError("review.journal", String((e as Error)?.message ?? e)); setJournalConflict(true); setRecovering(false); }).then(() => flushReview(draft)).catch(() => {}).then(() => flushVideoIdentity(draft)).catch(() => {}).then(() => reviewFollowup(draft)).then(setFollowup).catch(() => {});
  }, [draft?.id, draft?.readId, draftUri, recheck]); // eslint-disable-line react-hooks/exhaustive-deps
  // -743: not while the fix view is open — every press there moves the video; the photos are taken as soon as it is closed
  useEffect(() => {
    if (!draft || !draftUri || shooting || open !== null) return;
    const miss = needsThumb(draft.steps, tried.current);
    if (!miss.length) return;
    miss.forEach((x) => tried.current.add(stepSpan(x)));
    setShooting((n) => n + 1);
    Media.stepShots(draftUri, miss, keyTime)
      .then((shots) => {
        const cur = live.current;
        if (!cur || finished.current) return;
        const next = fillThumbs(cur.steps, new Map(miss.map((x, k) => [stepSpan(x), shots[k]] as const).filter(([, u]) => !!u)));
        if (next !== cur.steps) setDraft({ ...cur, steps: next });
      })
      .catch(() => {})
      .finally(() => setShooting(0));
  }, [draft?.steps, draftUri, shooting, open]); // eslint-disable-line react-hooks/exhaustive-deps
  // bring the step being looked at into view (the fix view starts at the top, where its name and times are); waits a moment for the rows
  // to settle after its buttons open or close
  useEffect(() => {
    if (stayPut.current) { stayPut.current = false; return; }
    const row = open ?? look ?? comeBack.current;
    if (row === null) return;
    comeBack.current = null;
    const id = setTimeout(() => {
      const y = open !== null ? 0 : stepOffsets.current[row];
      if (y != null) scrollRef.current?.scrollTo({ y: Math.max(0, y - 12), animated: true });
    }, 120);
    return () => clearTimeout(id);
  }, [look, open]);
  // every step is confirmed: the card button (or the accept button) is the one thing to do, so bring the action block into view
  const steps0 = preview ?? draft?.steps ?? [];
  const allDone = steps0.length > 0 && steps0.every((x) => x.confirmed);
  const wasDone = useRef(allDone);
  useEffect(() => {
    if (allDone && !wasDone.current && open === null) {
      const id = setTimeout(() => scrollRef.current?.scrollTo({ y: Math.max(0, actionY.current - 12), animated: true }), 150);
      wasDone.current = true;
      return () => clearTimeout(id);
    }
    wasDone.current = allDone;
  }, [allDone]); // eslint-disable-line react-hooks/exhaustive-deps
  // the Android back key: the fix view closes first (its changes are already kept), then the screen is left as usual
  // -773: a step picked to look at (한 단계씩 확인하기) is let go of before leaving, and the page goes back up to the overview
  useBackHandler(() => {
    const action = backOnResult({ editing: open !== null, looking: look !== null });
    if (action === "leave") return false;
    if (action === "close-look") { setLook(null); setPreviewing(false); scrollRef.current?.scrollTo({ y: 0, animated: true }); return true; }
    void closeEdit(false);
    return true;
  });
  // the draft is cleared once the card is saved; going back here then goes on back instead of showing a blank page.
  // 마치기 saves and clears the draft itself and is already leaving for home (S15P31E109-938): nothing to draw, and no second move
  if (!draft) return finished.current ? null : <Gone />;
  // S15P31E109-882: touches are ignored only while something is being saved or checked; with an unreadable history the page stays usable, so 다시 확인 can be pressed
  const frozen = savingEdit || recovering;
  const steps = preview ?? draft.steps;
  // `busy`: touches wait (pointerEvents, and the handlers below) while an edit is being written, recovered or in conflict.
  // `locked`: what the buttons LOOK like. S15P31E109-883: a save lasts a few tens of milliseconds, and greying out every button for that long made the whole
  // screen blink on each press (QA 11/16: "any edit button flickers"). Only the journal being recovered or in conflict greys them out now.
  const busy = savingEdit || recovering || journalConflict;
  const locked = recovering || journalConflict;
  // `from` is the list the edit starts from: the one on screen, or, for a drag, the one before it
  // Every edit of the steps is written to the review journal first (S15P31E109-573), then the draft, then the undo history.
  const commit = (next: Step[], kind: ChangeKind, what: string, o: { key?: string; from?: Step[] } = {}): Promise<boolean> => {
    const from = o.from ?? steps;
    if (next === from || savingRef.current || journalConflict) return Promise.resolve(false);
    savingRef.current = true; setSavingEdit(true);
    return recordReviewChange(draft, from, next, kind).then(() => {
      setAccepted(null);
      setDraft({ ...(live.current ?? draft), steps: next });
      putHist(record(histRef.current, entryOf(from, next, kind, what, o.key), Date.now()));
      setUndoBar(null);
      return true;
    }).catch(() => { toast("편집을 저장하지 못해 이전 상태로 되돌렸어요. 다시 시도해 주세요."); return false; })
      .finally(() => { savingRef.current = false; setSavingEdit(false); });
  };
  const patch = (i: number, p: Partial<Step>, what: string) => commit(steps.map((x, j) => (j === i ? { ...x, ...p } : x)), "label_change", what);
  const n = fixes(draft);
  const reviewable = draft.origin === "read" && !draft.sample;
  const unchanged = !!draft.firstSteps?.length && sameStepContent(draft.firstSteps, steps);
  // the step on screen right now, from the player (진미리 -378: which part of the video am I looking at?)
  const playing = draftUri ? steps.findIndex((p) => now >= p.start && now < p.end) : -1;
  async function finish() {
    if (savingRef.current || open !== null) { toast("단계 수정을 닫고 저장한 뒤 마쳐 주세요."); return; }
    finished.current = true;
    if (!(await deferDraft())) { finished.current = false; toast("이어 볼 내용을 저장하지 못했어요. 다시 시도해 주세요."); return; }
    backToTab(router, "/");
  }
  // S15P31E109-938 (QA d6, then 이예승 13:35 "큰 문제"): 마치기 used to leave for home without a record, then it asked once and sent the person to the
  // recipe card; either way the dish was not in 내 요리 and home still offered 단계 이어서 하기. Now 마치기 (also after 확인을 마치고 평가하기 and after
  // 모두 맞아요) saves the record right here, with the card's own save (lib/savedraft.ts saveDraftToMine: video, points, record, server queue), clears
  // the draft and goes home. A record already in 내 요리 is updated, not saved twice. The sample is not saved (it leaves as before).
  const savedHere = savedToMine(data.records, draft.id);
  async function finishAndSave() {
    const cur = live.current;
    if (!cur || !saveOnFinish({ sample: cur.sample })) { await finish(); return; }
    if (savingRef.current || open !== null) { toast("단계 수정을 닫고 저장한 뒤 마쳐 주세요."); return; }
    if (finished.current) return;   // a second tap while the first save runs
    finished.current = true;
    let out: Awaited<ReturnType<typeof saveDraftToMine>>;
    try {
      out = await saveDraftToMine(recordFromDraft(cur, data.markDefault), draftUri, data.records, {
        putVideo: Store.putVideo, deleteVideo: Store.deleteVideo, saveRecord, updateRecord, syncToService,
        clearDraft: () => setDraft(null, null),
      });
    } catch { out = { kind: "failed", reason: "record" }; }
    if (out.kind === "failed") {
      finished.current = false;
      reportError("result.finish", `save failed: ${out.reason}`);
      toast("'내 요리'에 저장하지 못했어요", { sub: out.reason === "video" ? "저장 공간이 부족할 수 있어요. 확인하고 다시 시도해 주세요." : "다시 시도해 주세요.", tone: "error" });
      return;
    }
    out.synced.catch(() => {});
    toast(finishSavedNote(out.kind));
    backToTab(router, "/");
  }
  // the step on screen: the one whose fix view is open, else the one looked at (a step that is gone after a merge is no step)
  const editing = open !== null && open < steps.length;
  const cur = editing ? open : look !== null && look < steps.length ? look : null;
  // -903: only the fix view's preview loops its step; the list does not hold the video in the step looked at
  const range = cur !== null && editing && previewing ? { start: steps[cur].start, end: steps[cur].end } : undefined;
  const plan = barPlan(steps, cur !== null && !editing, editing, reviewable);
  // `n` must change on every request (the player jumps when it changes), also for two requests in the same millisecond
  const goTo = (t: number, play = true) => setSeek({ t, n: (lastN.current = Math.max(Date.now(), lastN.current + 1)), play });
  // the video goes to the start of step i and plays on from there; old time reports do not take the step looked at back for a moment (-903)
  const lookAt = (i: number) => {
    endStopped.current = null;
    holdRef.current = { to: i, until: Date.now() + FOLLOW_HOLD_MS };
    goTo(steps[i].start);
    setLook(i);
  };
  // a step was tapped (its row, or its number or bar on the timeline): the video goes to its start (-903: and plays on, no loop). Always a
  // jump of its own, so the same step again starts it over and a tap after the video had ended still moves it
  const pick = (i: number) => {
    if (open !== null || !steps[i]) return;
    lookAt(i);
  };
  // -903: every time report. In the list the step looked at follows the time; this only changes which step is looked at, never the video, and the
  // page is not scrolled (a playing video would otherwise move the page under the person's finger)
  const onTime = (t: number) => {
    setNow(t);
    if (editing) return;
    // -950: the video stops at the end of the step looked at, so its buttons stay under the finger
    if (stopAtEnd(steps, look, t, endStopped.current)) { endStopped.current = look; goTo(Math.max(steps[look!].start, steps[look!].end - 0.05), false); return; }
    const next = followStep({ steps, t, look, hold: holdRef.current, at: Date.now() });
    holdRef.current = next.hold;
    if (next.look !== look) { stayPut.current = true; setLook(next.look); }
  };
  // the same from the timeline's number or bar: the page stays where it is (it scrolled to the row, which took the timeline out of sight,
  // so the second tap had nothing to land on)
  const pickOnTimeline = (i: number) => {
    stayPut.current = true;
    setTimeout(() => { stayPut.current = false; }, 80);   // when the pick changed nothing (the same step again) the effect does not run
    pick(i);
  };
  // 맞아요: confirm and go on to the next step that is not confirmed yet; none left = back to the list. The guard keeps a double tap
  // from confirming the next step unseen (the button of the next step is a new button, so its own guard would not help), and a
  // confirmation that the review journal has not finished writing is not lost by moving on.
  const confirm = (i: number) => {
    const t = Date.now();
    if (t - lastOk.current < 600 || savingRef.current || journalConflict || recovering) return;
    lastOk.current = t;
    const after = confirmStep(steps, i);
    if (after !== steps) void commit(after, "label_change", WHAT.confirm);
    const to = nextUnconfirmed(after, i);
    // -903: the video used to follow the loop of the next step; with no loop it is sent there here
    if (to >= 0 && steps[to]) lookAt(to); else setLook(null);
  };
  // 수정할래요: the fix view (the name box starts as the step's own name and keeps the name it had when the view was opened, to go back
  // to). The video goes on playing the step over and over until the first change; a change stops it on the frame that changed.
  // `still` (S15P31E109-800, coming from the fix view of another step): the video goes to the step's first frame and stays there instead of looping it
  const openFix = (i: number, o: { still?: boolean } = {}) => {
    const x = steps[i];
    if (!x) return;
    setNameBaseline({ index: i, start: x.start, end: x.end, count: steps.length, label: x.label });
    setNameValue(x.label); setOpen(i); setLook(i); setPreviewing(!o.still); setUndoBar(null);
    sessionMark.current = histRef.current.past.length;
    if (o.still) goTo(x.start, false);
  };
  // leave the fix view. `confirmIt` (완료) confirms the step; the list-arrow and the back key only close it, the changes are already kept.
  // A name typed but not saved yet (the keyboard closed with the back key does not leave the box) is saved first.
  // S15P31E109-800: `to` = another step to fix: the same leaving, then the fix view of that step opens (the video paused on its first frame) instead of the
  // list, and a line offers 되돌리기. true = the fix view was left or moved on; false = it stays as it was.
  async function closeEdit(confirmIt: boolean, to?: number): Promise<boolean> {
    const i = open;
    if (i === null) return false;
    for (let k = 0; k < 50 && savingRef.current; k++) await new Promise((r) => setTimeout(r, 20));
    const base = live.current?.steps ?? steps;
    const x = base[i];
    if (!x) { setOpen(null); setNameBaseline(null); setLook(null); setPreviewing(false); return false; }
    const typed = nameValue.trim();
    if (!typed) {
      if (confirmIt) { toast("단계 이름을 입력해 주세요."); return false; }
      setNameValue(x.label); toast("단계 이름이 비어 있어 이전 이름으로 되돌렸어요.");
    }
    let next = base;
    if (typed && nameValue !== x.label) next = next.map((y, j) => (j === i ? { ...y, label: nameValue, edited: true, confirmed: false } : y));
    if (confirmIt) next = next.map((y, j) => (j === i ? { ...y, wrong: false, confirmed: true } : y));
    const lenBefore = histRef.current.past.length;
    if (next !== base && !(await commit(next, "label_change", confirmIt ? WHAT.done : WHAT.rename, { from: base }))) return false;
    if (to !== undefined && base[to]) {
      // the finish is done and written; on to the other step. The line offers to take the finish back, but only when it wrote something (jumpNotice)
      const made = since(histRef.current, sessionMark.current);
      const notice = jumpNotice({ from: i, lenBefore, lenAfter: histRef.current.past.length, fixed: made.fixed });
      const back: JumpBack = { from: i, to, mark: notice?.mark ?? lenBefore, baseline: nameBaseline, session: sessionMark.current };
      openFix(to, { still: true });
      if (notice) setUndoBar({ text: notice.text, len: histRef.current.past.length, step: i, back });
      return true;
    }
    setOpen(null); setNameBaseline(null); setLook(null); setPreviewing(false);
    comeBack.current = i;
    goTo(x.start, false);
    const made = since(histRef.current, sessionMark.current);
    if (made.fixed) setUndoBar({ text: fixedText(i), len: histRef.current.past.length, step: i });
    return true;
  }
  const fixDone = (i: number) => { if (i === open) void closeEdit(true); };
  // another step to fix (S15P31E109-800): a tap on its bar of the timeline, or 이전 단계 / 다음 단계. The step on screen is finished exactly as 완료 finishes it
  // (closeEdit: the same name rule, confirmation, journal entry, history entry and points), then the fix view of the other step opens with the video paused
  // on its first frame. Nothing is asked, except when the name box is empty, which the finish of 완료 would not take (lib/stepjump.ts jumpPlan). Two
  // requests closer than JUMP_GUARD_MS count as one, so that a double tap on 다음 단계 does not confirm the next step before anyone saw it.
  const jumpTo = async (to: number) => {
    const from = open;
    if (from === null || busy || bulk || savingRef.current || Date.now() - lastJump.current < JUMP_GUARD_MS) return;
    let plan = jumpPlan({ count: steps.length, from, to, nameEmpty: !nameValue.trim() });
    if (plan.kind === "stay") return;
    lastJump.current = Date.now();
    if (plan.kind === "ask") {
      if (!(await ask({ ...EMPTY_NAME_ASK, icon: "create-outline", tone: "brand" }))) return;
      plan = jumpPlan({ count: steps.length, from, to, nameEmpty: true, asked: true });
    }
    if (plan.kind === "go") await closeEdit(plan.finish === "complete", plan.to);
  };
  const goStep = (dir: -1 | 1) => { const to = open === null ? null : neighbourStep(steps.length, open, dir); if (to !== null) void jumpTo(to); };
  // the name box lost focus: a changed name is kept (an empty one goes back to what it was)
  const blurName = (i: number) => {
    focusedStep.current = null;
    const x = steps[i];
    if (!x) return;
    if (!nameValue.trim()) { setNameValue(x.label); toast("단계 이름이 비어 있어 이전 이름으로 되돌렸어요."); }
    else if (nameValue !== x.label) void patch(i, { label: nameValue, edited: true, confirmed: false }, WHAT.rename);
  };
  // a suggested name was tapped (S15P31E109-799): it fills the name box and is kept the way a typed name is kept when the box is left (so the step
  // card above shows it at once, and 이름만 되돌리기 and 되돌리기 know it); the person can still edit it
  const pickName = (i: number, name: string) => {
    const x = steps[i];
    if (!x || savingRef.current || journalConflict) return;
    setNameValue(name);
    if (name !== x.label) void patch(i, { label: name, edited: true, confirmed: false }, WHAT.rename);
  };
  // −5 … +5 s on a step edge: the video goes to the new time and stays on that frame
  const nudge = (i: number, edge: Edge, d: number) => {
    if (savingRef.current || journalConflict) return;
    const next = nudgeEdge(steps, i, edge, d, draft.duration);
    if (next === steps) return;
    setPreviewing(false);
    void commit(next, "boundary_move", edge === "start" ? WHAT.start : WHAT.end, { key: `nudge:${i}:${edge}` });
    goTo(edgeTime(next, i, edge), false);
  };
  const shift = (i: number, dir: -1 | 1) => {
    if (savingRef.current || journalConflict) return;
    const next = moveSegment(steps, i, steps[i].start + dir * 0.5, draft.duration);
    if (next === steps) return;
    setPreviewing(false);
    void commit(next, "segment_move", WHAT.shift, { key: `shift:${i}` });
    goTo(next[i].start, false);
  };
  const cut = (i: number) => {
    if (savingRef.current || journalConflict) return;
    const next = editStep(steps, "split", i);
    if (next === steps) return;
    setPreviewing(false);
    void commit(next, "split", WHAT.split);
    goTo(next[i].end, false);   // show the frame where it was cut
  };
  // 여기서 시작 · 여기서 끝 · 여기서 나누기 (S15P31E109-799): the scene the video shows now becomes the step's start, its end, or the cut. The time is asked of the
  // player at the press (the last one it reported can be half a second old), the last reported time stands in when it cannot answer. The same rules as the
  // buttons (lib/stepreview setEdgeAt, lib/domain splitAt: 0.5 s grid, a neighbour keeps 1 s, the steps touched are unconfirmed), the same journal kinds
  // (boundary_move, split), and the video goes to the new edge and stays on that frame. The buttons are greyed out for a scene that cannot be used, so
  // the message is for a press that raced the video.
  const sceneTime = () => { const t = clockRef.current?.(); return typeof t === "number" && Number.isFinite(t) ? t : now; };
  const here = (i: number, edge: Edge) => {
    if (savingRef.current || journalConflict || !draftUri) return;
    const next = setEdgeAt(steps, i, edge, sceneTime(), draft.duration);
    if (next === steps) { toast(`지금 장면은 ${edge === "start" ? "시작" : "끝"}으로 삼을 수 없어요. 옆 단계가 1초 이상 남는 곳에서 눌러 주세요.`, { tone: "error" }); return; }
    setPreviewing(false);
    void commit(next, "boundary_move", edge === "start" ? WHAT.start : WHAT.end, { key: `nudge:${i}:${edge}` });
    goTo(edgeTime(next, i, edge), false);
  };
  const cutHere = (i: number) => {
    if (savingRef.current || journalConflict || !draftUri) return;
    const next = splitAt(steps, i, sceneTime());
    if (next === steps) { toast("지금 장면에서는 나눌 수 없어요. 단계 양쪽이 1초 이상 남는 곳에서 눌러 주세요.", { tone: "error" }); return; }
    setPreviewing(false);
    void commit(next, "split", WHAT.split);
    goTo(next[i].end, false);   // show the frame where it was cut
  };
  const join = (i: number) => {
    const next = editStep(steps, "merge", i);
    if (next === steps) return;
    setPreviewing(false);
    void commit(next, "merge", WHAT.merge);
    goTo(next[i].start, false);
  };
  // S15P31E109-905: the deleted step's time goes to a neighbour (domain.deleteSegment), so the dialog says who takes it over instead of saying the time is deleted
  const remove = async (i: number) => {
    if (!(await ask({ title: "이 단계를 삭제할까요?", body: `${deleteNote(i)} 원본 영상은 그대로 남아요.\n삭제한 뒤에도 되돌리기로 살릴 수 있어요.`, confirm: "단계 삭제", cancel: "취소", icon: "trash-outline", tone: "danger" }))) return;
    if (await commit(deleteSegment(steps, i), "delete", WHAT.remove)) { setOpen(null); setNameBaseline(null); setLook(null); setPreviewing(false); }
  };
  const toggleWrong = (i: number) => void patch(i, steps[i].wrong ? { wrong: false } : { wrong: true, confirmed: false }, steps[i].wrong ? WHAT.wrongOff : WHAT.wrong);
  // ---- 되돌리기 · 다시 하기 ----
  // after an undo or a redo the video goes to what changed, and the fix view follows the step it was on (or closes when that step is gone)
  const showResult = (from: Step[], to: Step[], said: string, what: string | undefined) => {
    const at = pointOf(from, to);
    if (at !== null) goTo(at, false);
    setPreviewing(false);
    setUndoBar(null);
    if (open !== null) { if (open >= to.length) { setOpen(null); setNameBaseline(null); setLook(null); } else setNameValue(to[open].label); }
    setLook((l) => (l !== null && l >= to.length ? null : l));
    toast(what ? `${said} · ${what}` : said);
  };
  // The list is changed first and the journal after, so that a crash in between leaves the journal ahead of the draft (which
  // recoverReviewDraft mends); if the journal cannot take the changes out, the list goes back to what it was.
  // S15P31E109-800: true when the steps were taken back; `after` runs right after the screen has been told, in the same turn (the line after a jump uses it
  // to open the fix view of the step it came from)
  async function takeBack(plan: Moved | null, said = "되돌렸어요", what = plan?.entries.at(-1)?.what, after?: (moved: Moved) => void): Promise<boolean> {
    const cur0 = live.current;
    if (!plan || !cur0 || savingRef.current || journalConflict) return false;
    savingRef.current = true; setSavingEdit(true);
    const was = cur0.steps;
    try {
      setDraft({ ...cur0, steps: plan.steps });
      if (!(await retractReviewChanges(cur0, opsOf(plan.entries)))) {
        setDraft({ ...cur0, steps: was });
        toast("되돌리지 못했어요. 이미 보낸 확인 내용은 되돌릴 수 없어요.", { tone: "error" });
        return false;
      }
      putHist(plan.history); setAccepted(null);
      showResult(was, plan.steps, said, what);
      after?.(plan);
      return true;
    } catch {
      setDraft({ ...cur0, steps: was });
      toast("되돌리지 못했어요. 다시 시도해 주세요.", { tone: "error" });
      return false;
    } finally { savingRef.current = false; setSavingEdit(false); }
  }
  async function putBack() {
    const cur0 = live.current;
    const plan = redo(histRef.current, steps);
    if (!plan || !cur0 || savingRef.current || journalConflict) return;
    savingRef.current = true; setSavingEdit(true);
    const was = cur0.steps;
    const wrote: { before: Step[]; after: Step[] }[] = [];
    try {
      for (const op of plan.entries[0].ops) { await recordReviewChange(cur0, op.before, op.after, op.kind); wrote.push(op); }
      setDraft({ ...cur0, steps: plan.steps });
      putHist(plan.history); setAccepted(null);
      showResult(was, plan.steps, "다시 했어요", plan.entries[0].what);
    } catch {
      await retractReviewChanges(cur0, wrote).catch(() => false);
      toast("다시 하지 못했어요. 다시 시도해 주세요.", { tone: "error" });
    } finally { savingRef.current = false; setSavingEdit(false); }
  }
  const undoOne = () => void takeBack(undo(histRef.current, steps));
  const undoSession = () => void takeBack(undoTo(histRef.current, sessionMark.current, steps), "되돌렸어요", `${(undoBar?.step ?? 0) + 1}단계의 수정`);
  // 되돌리기 on the line after a jump (S15P31E109-800): the finish is taken back, and only the finish (what was done in that step's fix view stays), then the fix view
  // of the step it came from opens again as it was: the name box, the name to go back to, and the mark that 되돌리기 after its 완료 counts from
  const undoJump = () => {
    const b = undoBar?.back;
    if (!b) return;
    void takeBack(undoTo(histRef.current, b.mark, steps), backText(b.from), "", (moved) => {
      const x = moved.steps[b.from];
      if (!x) return;
      setNameValue(x.label); setNameBaseline(b.baseline); sessionMark.current = b.session;
      setOpen(b.from); setLook(b.from); setPreviewing(false);
    });
  };
  const resetToFirst = async () => {
    if (!(await ask({ title: "AI가 나눈 처음 단계로 되돌릴까요?", body: "고친 곳이 모두 AI가 나눈 처음 모습으로 돌아가요.\n'다시 하기'로 하나씩 되살릴 수 있어요.", confirm: "처음 단계로", cancel: "취소", icon: "refresh", tone: "brand" }))) return;
    await takeBack(undoAll(histRef.current, steps), "처음 단계로 되돌렸어요", undefined);
  };
  const canFirst = canResetToFirst(hist, draft.firstSteps);
  // on to the card: confirmMode none = "확인하지 않고 계속"; step = what was checked (the card button, and the rest of a part-way review):
  // "step" only when every step was checked. When the person looked at the steps and the result was not rated yet, the rating sheet comes
  // first (S15P31E109-760: it used to open the moment the AI split came back); answering or skipping it goes on to the card.
  // 카드로 이동하기 전에 저장된 두 점수를 확인한다. 표시/옛 건너뛰기 기록은 평가 완료가 아니다.
  const withQuality = async (go: () => void) => {
    if (!needsQuality(draft)) { go(); return; }
    try {
      if (completeQuality(await savedQuality(draft))) { go(); return; }
      afterRating.current = go; setRatingOpen(true);
    } catch { toast("저장된 평가를 확인하지 못했어요. 다시 시도해 주세요."); }
  };
  const toCard = (mode: "none" | "step") => {
    const t = Date.now();
    if (t - lastGo.current < 800) return;   // a second tap must not open the card twice
    lastGo.current = t;
    const looked = hasLooked(steps);
    const go = () => {
      const now0 = live.current;
      if (!now0) return;
      setDraft({ ...now0, confirmMode: mode === "step" && checkedEveryStep(now0.steps) ? "step" : undefined });
      router.push("/card");
    };
    void withQuality(go);
  };
  // 모두 맞아요: every step is marked confirmed (confirmMode all), shown as 확인했어요 for a moment, then the card opens. Not a fix.
  const confirmEverything = () => {
    const t = Date.now();
    if (t - lastGo.current < 800 || busy || bulk) return;
    lastGo.current = t;
    setBulk(true);
    void commit(confirmAll(steps), "label_change", WHAT.confirmAll).then(() => {
      bulkTimer.current = setTimeout(() => {
        const now0 = live.current;
        setBulk(false);
        if (!now0) return;
        void withQuality(() => { setDraft({ ...now0, confirmMode: "all", steps: confirmAll(now0.steps) }); router.push("/card"); });
      }, 600);
    });
  };
  // send the review (reviewable drafts): 모두 맞아요 when nothing was changed, 수정한 내용이 좋아요 when it was (S15P31E109-573)
  const acceptBlocked = accepting || savingEdit || recovering || journalConflict || open !== null || steps.some(x => !x.label.trim());
  const accept = async () => {   // an arrow function, so `draft` keeps its not-null type from the check above
    setAccepting(true);
    try {
      await completeReview(draft);
      let outcome: "sent" | "local" = "local";
      try { outcome = await flushReview(draft); } catch { /* retained locally */ }
      setDraft({ ...draft, confirmMode: unchanged ? "all" : "step", steps: steps.map((x) => ({ ...x, wrong: false, confirmed: true })) });
      setAccepted(outcome); setPreviousCompleted(true);
      // the review has been completed (and sent when it could be): what came before it cannot be taken back any more
      putHist(emptyHistory()); setUndoBar(null);
    } catch { toast("확인 내용을 저장하지 못했어요. 앱을 지우지 말고 운영자에게 알려 주세요."); }
    finally { setAccepting(false); }
  };
  const skipBlocked = savingEdit || recovering || open !== null;
  const acceptLabel = unchanged ? "모두 맞아요" : "수정한 내용이 좋아요";
  const onPrimary = () => {
    if (plan.primary === "make") { toCard("step"); return; }
    if (plan.primary === "accept") { void withQuality(() => { void accept(); }); return; }
    if (plan.primary === "done") { if (open !== null) fixDone(open); return; }
    const to = nextUnconfirmed(steps, -1);   // 한 단계씩 확인하기 starts at the first step (the first one not confirmed yet when some are)
    if (to >= 0) pick(to);
  };
  const onLink = (link: Link) => {
    if (link === "all") confirmEverything();
    else if (link === "none") toCard("none");
    else if (link === "rest") toCard("step");
    else if (link === "accept") { if (!acceptBlocked) void withQuality(() => { void accept(); }); }
    else if (!skipBlocked) toCard("step");
  };
  // `loop`: the video starts over at its end instead of finishing, so a tap on a step always has a running video to move.
  // onLeaveRange (-903): the person moved the video out of the step the fix view is previewing: it stops looping and stays where it was put
  const video = (style: ViewStyle) => draftUri ? <Player source={draftUri} soundContext="review" autoPlay={false} loop range={range} seekTo={seek} onTime={onTime} onLeaveRange={() => setPreviewing(false)} timeRef={clockRef} style={style} /> : null;
  const undoRow = (
    <View style={[s.row, { gap: 8, flexWrap: "wrap" }]}>
      <Button small kind="ghost" icon="arrow-undo" title="되돌리기" disabled={locked || !canUndo(hist)} onPress={undoOne} hint={nextUndo(hist) ? `${nextUndo(hist)}을 되돌려요` : undefined} />
      <Button small kind="ghost" icon="arrow-redo" title="다시 하기" disabled={locked || !canRedo(hist)} onPress={() => void putBack()} hint={nextRedo(hist) ? `${nextRedo(hist)}을 다시 해요` : undefined} />
    </View>
  );
  const timeline = (
    <View style={[s.card, { marginTop: editing ? 0 : 14, marginBottom: editing ? 0 : 6 }, editing && { padding: 12, gap: 8 }]}>
      {/* the review list drags nothing; the fix view of a step drags its start and end, and the video follows the handle */}
      <Timeline steps={steps} duration={draft.duration} onChange={(next) => setPreview(next)} onCommit={(before, after, kind) => {
        if (savingRef.current || journalConflict) { setPreview(null); return; }
        void commit(after, kind, kind === "segment_move" ? WHAT.shift : WHAT.handle, { from: before }).finally(() => setPreview(null));
      }} onSeek={(t) => { setPreviewing(false); goTo(t, false); }} now={draftUri ? now : undefined}
        focus={editing ? cur : null} active={cur ?? undefined} caption={editing ? "손잡이를 끌어 이 단계의 시작·끝을 옮겨요" : undefined} onPick={editing ? undefined : pickOnTimeline}
        onTap={editing ? (i) => void jumpTo(i) : undefined} />
      {editing ? null : <Text style={[s.small, { textAlign: "center", color: C.green, fontWeight: "700" }]}>{steps.filter((x) => x.confirmed).length} / {steps.length} 확인</Text>}
    </View>
  );

  return (
    <SafeAreaView style={[s.screen, wide && { flexDirection: "row" }]} edges={["top", "bottom"]}>
      {confirmSheet}
      <View style={[wide && !!draftUri && { flex: 1 }, keyboardVisible && !wide && { display: "none" }]}>
      {wide
        ? (draftUri ? <View style={st.side}>{video({ maxHeight: height - 48, aspectRatio: undefined, height: height - 48 })}</View> : null)
        // a fixed band: on narrow web (and a landscape video) the box otherwise grew to fill the whole window.
        // S15P31E109-883 (QA 11/16: the picture changed size and moved around between the review list and the fix view): the band itself is the fixed box
        // (black, the picture centred in it with contain), not the player, so what the player is doing (loading, looping, jumping to a step) cannot resize it
        : draftUri ? <View style={[st.band, { height: bandHeight }]}>{video({ width: "100%", height: "100%", aspectRatio: undefined })}</View> : null}
      </View>
      {/* the page scrolls as a whole: the timeline, the buttons under it and the steps. The wide column is a fixed width with no grow or
          shrink: "flex: 0" with a width became "flex-basis: 0%" on the web, which ignored the width and squeezed the list to a thin strip
          beside the video (S15P31E109-743, found while checking this layout in a browser). */}
      <View style={wide ? { width: 560, flexGrow: 0, flexShrink: 0 } : { flex: 1 }}>
      {/* S15P31E109-780: in the fix view 목록으로 and 완료 are pinned above the part that scrolls (the nudge buttons, the name and the rest
          are below them), so 완료 is in reach wherever the page is scrolled to. It waits while an edit is being saved, like the rest. */}
      {editing ? (
        <View pointerEvents={busy ? "none" : "auto"} style={[s.page, { paddingTop: 12, paddingBottom: 6, gap: 0, backgroundColor: C.bg }]}>
          <View style={[s.row, { justifyContent: "space-between" }]}>
            <Pressable onPress={() => void closeEdit(false)} accessibilityRole="button" accessibilityLabel="목록으로" hitSlop={8}
              style={({ pressed }) => [s.row, { gap: 6, minHeight: 44 }, pressed && s.pressed]}>
              <Icon name="arrow-back" size={22} /><Text style={st.back}>목록으로</Text>
            </Pressable>
            <View style={[s.row, { gap: 8 }]}>
              <Button small kind="ghost" icon="arrow-undo" title="되돌리기" disabled={locked || !canUndo(hist)} onPress={undoOne}
                hint={nextUndo(hist) ? `직전 수정인 ${nextUndo(hist)}을 한 번 되돌려요` : "되돌릴 수정이 없어요"} />
              <Button small icon="checkmark" title="완료" disabled={locked} onPress={() => fixDone(open!)} />
            </View>
          </View>
        </View>
      ) : null}
      <ScrollView pointerEvents={frozen ? "none" : "auto"} ref={scrollRef} keyboardShouldPersistTaps="handled" contentContainerStyle={[s.page, { paddingTop: editing ? 4 : 16, gap: 0, paddingBottom: 96 }]}>
        {editing ? (
          canRedo(hist) ? <View style={{ marginBottom: 8, alignItems: "flex-start" }}>
            <Button small kind="ghost" icon="arrow-redo" title="다시 하기" disabled={locked} onPress={() => void putBack()}
              hint={nextRedo(hist) ? `${nextRedo(hist)}을 다시 해요` : undefined} />
          </View> : null
        ) : (
          <>
            <Text style={s.eyebrow}>{draft.dish} · {steps.length}단계 · {mmss(draft.duration)}</Text>
            {draft.origin !== "read" && originLine(draft) ? <Text style={[s.small, { marginTop: 4 }]}>{originLine(draft)}</Text> : null}
            <Text style={[s.title, { marginTop: 4 }]}>요리 단계를 확인해 주세요</Text>

            {canUndo(hist) || canRedo(hist) ? <View style={{ gap: 8, marginTop: 4 }}>{undoRow}</View> : null}
          </>
        )}
        {editing ? null : timeline}
        {editing ? null : (<>
        {/* what to do now: under the timeline, part of the page (it was a bar pinned to the bottom of the screen) */}
        <View onLayout={(e) => { actionY.current = e.nativeEvent.layout.y; }} style={{ gap: 10, marginBottom: 14 }}>
          {recovering ? <Text style={s.body}>저장된 수정 내용을 확인하고 있어요.</Text> : null}
          {journalConflict ? <View style={{ gap: 8 }}>
            <Text style={s.body}>저장된 수정 내용을 읽지 못해서 지금은 단계를 고칠 수 없어요. 앱을 지우지 말고 '다시 확인'을 눌러 주세요. 계속 안 되면 운영자에게 알려 주세요.</Text>
            <Button title="다시 확인" kind="ghost" icon="refresh" onPress={() => { setJournalConflict(false); setRecovering(true); setRecheck((n) => n + 1); }} />
          </View> : null}
          {/* S15P31E109-938 (QA d6): the review being received is not the record being saved; it says which of the two happened */}
          {accepted ? <Text style={[s.body, !savedHere && { fontWeight: "700" }]}>{acceptedNote(accepted, !!draft.readId, savedHere)}</Text> : null}
          {accepted === "local" && draft.readId ? <Button title={accepting ? "다시 보내는 중…" : "확인 내용 다시 보내기"} kind="ghost" disabled={accepting} onPress={async () => {
            setAccepting(true);
            try { setAccepted(await flushReview(draft)); } catch { setAccepted("local"); }
            finally { setAccepting(false); }
          }} /> : null}
          {previousCompleted && !accepted ? <Text style={s.body}>이전 확인 이후 수정했어요. 확인을 마치면 새 수정으로 기록해요.</Text> : null}
          {steps.some((x) => x.confirmed) && !checkedEveryStep(steps) ? <Text style={[s.small, { textAlign: "center" }]}>확인하지 않은 단계는 미확인으로 남아요</Text> : null}
          {reviewable && !accepted && steps.some(x => !x.label.trim()) ? <Text style={s.body}>각 단계의 이름을 입력해 주세요.</Text> : null}
          {bulk ? (
            <View style={[s.row, { gap: 8, justifyContent: "center", minHeight: 64 }]} accessibilityLiveRegion="polite">
              <Icon name="checkmark-circle" size={24} color={C.green} /><Text style={[s.h2, { color: C.green }]}>모든 단계를 맞다고 표시했어요</Text>
            </View>
          ) : accepted ? (
            <Button big title={afterAcceptButton(savedHere)} icon={savedHere ? undefined : "bookmark-outline"} onPress={() => toCard("step")} />
          ) : (
            <>
              {plan.primary ? <Button big={plan.primary !== "done"} title={plan.primary === "accept" ? (accepting ? "보내는 중…" : acceptLabel) : PRIMARY[plan.primary]}
                icon={plan.primary === "start" || plan.primary === "resume" ? "play" : undefined}
                disabled={plan.primary === "accept" ? acceptBlocked : false} onPress={onPrimary} /> : null}
              {plan.links.filter((link) => !["skip", "none", "rest"].includes(link)).map((link) => {
                const off = link === "accept" ? acceptBlocked : link === "skip" ? skipBlocked : locked;
                const label = link === "accept" ? acceptLabel : LINKS[link];
                return <Button key={link} kind="ghost" title={label} disabled={off} onPress={() => onLink(link)} />;
              })}
            </>
          )}
          {!accepted && !feedbackDone ? <Button kind="ghost" title="확인을 마치고 평가하기" disabled={locked} onPress={() => { afterRating.current = () => { void finishAndSave(); }; setRatingOpen(true); }} /> : null}
          {accepted || feedbackDone ? <Button title="마치기" kind="ghost" onPress={() => { void withQuality(() => { void finishAndSave(); }); }} /> : null}
          {canFirst ? <Button small kind="ghost" icon="refresh" title="AI가 나눈 처음 단계로 되돌리기" disabled={locked} onPress={() => void resetToFirst()} style={{ alignSelf: "flex-start" }} /> : null}
        </View>
        {followup ? <View style={{ gap: 10, marginVertical: 14 }}>
          <Text style={s.body}>{followup.state === "waiting" ? "다시 나누기 결과를 기다리고 있어요." : "다시 나눈 결과가 도착했어요. 원래 영상과 같은지는 아직 확인되지 않았어요."}</Text>
          {followup.results.map((result, index) => <View key={result.resultEventId} style={{ gap: 6 }}>
            <Text style={s.body}>{index + 1}번째 다시 나눈 결과 · 영상 일치 미확인</Text>
            {result.steps.map((step, i) => <Text key={`${i}-${step.start_s}`} style={s.body}>{i + 1}. {step.label} · {mmss(step.start_s)}–{mmss(step.end_s)}</Text>)}
            {result.answered ? <Text style={s.body}>이 결과에 답변했어요.</Text> : null}
          </View>)}
          {followup.state !== "waiting" && followup.results.length ? <>
            {followup.state === "ready" ? <>
              <Text style={s.body}>최근 결과는 어떠세요?</Text>
              <View style={[s.row, { gap: 8 }]}>{([ ["satisfied", "맘에 들어요"], ["dissatisfied", "아쉬워요"] ] as const).map(([value, label]) =>
                <Button key={value} title={label} kind="soft" style={{ flex: 1 }} disabled={followupBusy} onPress={async () => {
                  setFollowupBusy(true);
                  try { await sendFollowup(draft, followup.currentResultEventId!, value); setFollowup(await reviewFollowup(draft)); setFollowupMessage("답변이 서버에 접수됐어요."); }
                  catch { setFollowupMessage("답변을 보내지 못했어요. 같은 답변으로 다시 시도해 주세요."); }
                  finally { setFollowupBusy(false); }
                }} />)}</View>
            </> : null}
            <Button title={repeatOpen ? "다시 요청 닫기" : "다시 나누기 요청"} kind="soft" disabled={followupBusy} onPress={() => setRepeatOpen(!repeatOpen)} />
            {repeatOpen ? <View style={{ gap: 10 }}>
              <Text style={s.body}>어떤 부분을 다시 나누면 좋을지 적어 주세요. 요청은 접수되며 자동으로 판독하지 않아요.</Text>
              <TextInput value={repeatReason} onChangeText={setRepeatReason} maxLength={1000} multiline placeholder="다시 요청할 이유" placeholderTextColor={C.hint} accessibilityLabel="다시 요청할 이유" style={[s.input, { minHeight: 60, maxHeight: BOX_MAX_HEIGHT }]} />
              <Button title={followupBusy ? "요청 보내는 중…" : "이유와 함께 다시 요청"} disabled={followupBusy || !repeatReason.trim()} onPress={async () => {
                setFollowupBusy(true);
                try { await requestRepeatRelabel(draft, followup.currentResultEventId!, repeatReason); setRepeatReason(""); setRepeatOpen(false); setFollowup(await reviewFollowup(draft)); setFollowupMessage("요청을 접수했어요. 결과는 아직 준비되지 않았어요."); }
                catch { setFollowup(await reviewFollowup(draft).catch(() => followup)); setFollowupMessage("요청 접수를 확인하지 못했어요. 저장된 내용으로 다시 보내 주세요."); }
                finally { setFollowupBusy(false); }
              }} />
            </View> : null}
          </> : null}
          {followup.pendingSend ? <Button title={followupBusy ? "다시 보내는 중…" : "저장된 요청 다시 보내기"} kind="soft" disabled={followupBusy} onPress={async () => {
            setFollowupBusy(true);
            try { await requestRepeatRelabel(draft, followup.pendingSend!.resultEventId, followup.pendingSend!.comment); setFollowup(await reviewFollowup(draft)); setFollowupMessage("요청을 접수했어요. 결과를 기다려 주세요."); }
            catch { setFollowupMessage("요청 접수를 확인하지 못했어요. 다시 시도해 주세요."); }
            finally { setFollowupBusy(false); }
          }} /> : null}
          {followupMessage ? <Text style={s.body}>{followupMessage}</Text> : null}
          <Button title="결과 다시 확인" kind="ghost" onPress={() => reviewFollowup(draft).then(setFollowup).catch(() => setFollowupMessage("지금은 결과를 확인할 수 없어요. 잠시 뒤 다시 시도해 주세요."))} />
        </View> : null}
        </>)}
        {editing && open !== null ? (
          <>
            <StepEditor steps={steps} i={open} duration={draft.duration} busy={locked}
              nameValue={nameValue} onName={setNameValue} onNameBlur={() => blurName(open)} onNameFocus={() => { focusedStep.current = open; }}
              nameBack={nameBaseline?.index === open && nameBaseline.count === steps.length && nameBaseline.start === steps[open].start && nameBaseline.end === steps[open].end && nameBaseline.label !== steps[open].label ? nameBaseline.label : undefined}
              onNameBack={() => { if (nameBaseline) { setNameValue(nameBaseline.label); void patch(open, { label: nameBaseline.label, edited: true, confirmed: false }, WHAT.renameBack); } }}
              previewing={previewing} onPreview={() => { if (previewing) { setPreviewing(false); goTo(now, false); } else setPreviewing(true); }}
              timeline={timeline}
              playhead={draftUri ? now : undefined} onHere={(edge) => here(open, edge)} onCutHere={() => cutHere(open)}
              firstSteps={draft.firstSteps} onPickName={(name) => pickName(open, name)} onGo={goStep}
              onNudge={(edge, d) => nudge(open, edge, d)} onShift={(dir) => shift(open, dir)}
              onSplit={() => cut(open)} onMerge={() => join(open)} onDelete={() => void remove(open)} onWrong={() => toggleWrong(open)}
              canDelete={steps.length > 1 && nameValue === steps[open].label}
              canReset={canFirst} onReset={() => void resetToFirst()} />
            <Button big title="완료" icon="checkmark" disabled={locked} onPress={() => fixDone(open)} style={{ marginTop: 14 }} />
          </>
        ) : steps.map((x, i) => {
          const mine = cur === i;
          return (
            // steps sit on the page with a 1px rule between them instead of one box each (UI book 7.2); the one being looked at is boxed
            <View key={i} onLayout={(e) => { stepOffsets.current[i] = e.nativeEvent.layout.y; }}
              style={[st.step, i === steps.length - 1 && !mine && { borderBottomWidth: 0 }, x.wrong && !mine && st.stepWrong, mine ? st.stepPick : playing === i && st.stepNow]}>
              {/* the whole row is one button: it sends the video to the start of the step (-903: no loop; the old circle that confirmed a step
                  without watching it is only a sign now) */}
              <Pressable style={({ pressed }) => [s.row, pressed && s.pressed]} onPress={() => pick(i)}
                accessibilityRole="button" accessibilityLabel={`${i + 1}단계 ${x.label}${x.confirmed ? ", 확인했어요" : ""}`} accessibilityState={{ selected: mine }}
                accessibilityHint="영상이 이 단계 처음부터 나와요">
                {x.thumb ? <Image source={{ uri: x.thumb }} style={st.thumb} cachePolicy={keepIn(x.thumb)} /> : <View style={[st.thumb, { backgroundColor: C.sunk }]} />}
                <View style={{ flex: 1, gap: 4 }}>
                  <Text style={st.label}>{x.label}</Text>
                  <Text style={[s.small, playing === i && { color: C.brandInk, fontWeight: "600" }, x.confirmed && { color: C.green }]}>{playing === i ? "지금 · " : ""}{i + 1}단계 · {mmss(x.start)}–{mmss(x.end)}{x.confirmed ? " · 확인했어요" : x.edited && !x.wrong ? " · 고침" : ""}</Text>
                  {x.wrong ? <Text style={[st.state, st.stateWrong]}>✕ 틀렸어요</Text> : null}
                </View>
                <View style={[st.ok, x.confirmed && st.okOn]}><Icon name="checkmark" size={18} color={x.confirmed ? "#fff" : C.hint} /></View>
              </Pressable>
              {mine ? (
                <View style={[s.row, { gap: 8 }]}>
                  <Button title="맞아요" icon="checkmark" disabled={locked || bulk} onPress={() => confirm(i)} style={{ flex: 1 }} />
                  <Button title="수정할래요" icon="create-outline" kind="ghost" disabled={locked || bulk} onPress={() => openFix(i)} style={{ flex: 1 }} />
                </View>
              ) : null}
            </View>
          );
        })}
        {!editing && reviewable ? <RatingRow saved={savedRating} onOpen={() => setRatingOpen(true)} /> : null}
      </ScrollView>
      <RateSheet open={ratingOpen} onDone={rated} onCancel={() => { afterRating.current = null; setRatingOpen(false); }} />
      {/* after 완료 or the list arrow (the fix view is closed): "4단계를 고쳤어요 · 되돌리기"; after a move to another step (its fix view is open): about 3 s */}
      {undoBar && hist.past.length === undoBar.len && (undoBar.back ? open === undoBar.back.to : open === null)
        ? <UndoBar text={undoBar.text} label="되돌리기" ms={undoBar.back ? JUMP_NOTICE_MS : undefined} onPress={undoBar.back ? undoJump : undoSession} onHide={() => setUndoBar(null)} /> : null}
      </View>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  side: { flex: 1, minWidth: 0, padding: 24, backgroundColor: "#000", justifyContent: "center" },
  band: { width: "100%", backgroundColor: "#000", alignItems: "center", justifyContent: "center", overflow: "hidden" },
  step: { paddingVertical: 14, gap: 10, borderBottomWidth: 1, borderColor: C.line },
  stepNow: { borderLeftWidth: 3, borderLeftColor: C.brand, paddingLeft: 10 },
  stepWrong: { backgroundColor: C.brandSoft, marginHorizontal: -20, paddingHorizontal: 20, borderColor: C.brandSoft },
  thumb: { width: 64, height: 64, borderRadius: 10 },
  label: { fontSize: 16, fontWeight: "700", color: C.ink, padding: 0 },
  stepPick: { borderWidth: 1.5, borderBottomWidth: 1.5, borderColor: C.brand, borderRadius: 14, backgroundColor: C.card, paddingHorizontal: 12, marginVertical: 6 },
  back: { fontSize: 17, fontWeight: "700", color: C.ink },
  ok: { width: 36, height: 36, borderRadius: 18, borderWidth: 2, borderColor: C.line, alignItems: "center", justifyContent: "center" },
  okOn: { backgroundColor: C.green, borderColor: C.green },
  state: { fontSize: 13, fontWeight: "700", color: C.ink3 },
  stateWrong: { color: C.brand },
});
