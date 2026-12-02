import { draftTrainingDefault } from "../lib/recruitmentMode";
// 분석: name the dish, then split the video into steps (example split until S1~S4 is connected)
// and take one photo per step. Shows each stage as it runs; a failure keeps the video and offers retry or a manual split.
import { useIsFocused, useLocalSearchParams, useRouter } from "expo-router";
import { backToTab, goBack } from "../lib/nav";
import { type ElementRef, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Image as RNImage, Platform, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { Image } from "expo-image";
import { keepIn } from "../components/Photo";
import { SafeAreaView } from "react-native-safe-area-context";
import { useConfirmSheet } from "../components/ConfirmSheet";
import { BackBar, Button, Chef, Icon, toast } from "../components/ui";
import { keyTime, localDay, mmss } from "../lib/domain";
import { guestStatus, readSteps, UNREAD_TEXT, type ReadOutcome, type ReadStatus } from "../lib/readserve";
import { reportError } from "../lib/appsvc";
import { forgetUnsent, noteUnsentFailure, otherVideoAsk, samePick, unsentFor } from "../lib/unsentcore";
import { abandonUnsent, resumeUnsent, sameVideoFile } from "../lib/resumeUnsent";
import * as Store from "../lib/store";
import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Auth from "../lib/auth";
import { trainDefault } from "../lib/trainpref";
import * as Media from "../lib/media";
import { usePickVideo } from "../lib/pick";
import { cannotOpen, checkVideo, unreadable } from "../lib/videocheck";
import { cannotBeOpened } from "../lib/videoname";
import { originOf } from "../lib/origin";
import { MAX_READ_MINUTES, perDayText, POSTPROCESS_VERSION } from "../lib/readsteps";
import { firstSteps } from "../lib/readtrail";
import { backOnAnalyze, mayTakeEnd } from "../lib/backplan";
import { useApp } from "../lib/state";
import { useBackHandler } from "../lib/useBackHandler";
import { analysisPointers } from "../lib/analysisTransport";
import { pointersFor } from "../lib/durableAnalysis";
import { tokenSubject } from "../lib/ratingcore";
import { sendWholeOriginal } from "../lib/sendOriginal";
import { parseSpot, spotInfo } from "../lib/capturespot";
import { bindSpot } from "../lib/capturespotstore";
import { followParams, parseFollowed } from "../lib/followrec";
import { bindFollowed } from "../lib/followstore";
import { C, s } from "../lib/theme";
import type { Step } from "../lib/types";
import { waitLine } from "../lib/waitcore";
import { PIPE_NOTES, PIPE_STAGES, type SplitStage } from "../lib/splitJob";
import { askSplitNotice, noticeSplitEnd, splitJobs, useSplitJob } from "../lib/splitJobStore";
import { StageArt, type ArtKind } from "../components/StageArt";
import { StageRing } from "../components/StageRing";
import { parseDetail, uploadNotice } from "../lib/bgnotice";
import { browserEnv, holdScreen } from "../lib/holdscreen";
import { failView, type FailView } from "../lib/uploadfail";
import { extraOf, sentenceOf } from "../lib/uploadprogress";
import { dishNameIssue, dishNameWhy } from "../lib/dishname";
import { startTrace, type StartStep, type StartTrace } from "../lib/starttrace";

// S15P31E109-792: the stages say what really happens (the app never looked for "장면이 바뀌는 곳"). Since -783 the phone sends the whole original
// and the server reads it, so this screen shows the same four stages as the status screen; only the first one runs here. The run lives in
// splitJob.ts so the person can go home while the video goes up.
const STAGES = PIPE_STAGES;
const STAGE_NOTE = PIPE_NOTES;
// a sample or a split by hand skips the upload and the AI: three rows, shown for job stages 0, 1-2 and 3
const SAMPLE_STAGES = ["샘플 영상 확인", "준비된 단계 불러오기", "단계마다 대표 사진 고르기"];
const SAMPLE_NOTE = ["샘플 영상을 확인하고 있어요", "미리 준비된 단계를 불러오고 있어요", "단계별 대표 사진을 고르고 있어요"];
const MANUAL_STAGES = ["영상 확인", "직접 나눌 단계 준비", "대표 사진 고르기"];
const MANUAL_NOTE = ["영상을 확인하고 있어요", "직접 나눌 수 있도록 준비하고 있어요", "대표 사진을 고르고 있어요"];
const shortRow = (stage: SplitStage) => (stage === 0 ? 0 : stage === 3 ? 2 : 1);
// 실제 분석은 고정 완료 시간을 약속하지 않고 30초 뒤 경과 시간을 표시한다.
// -486 (진미리, 삼성폰: a 6-second clip of the office went through as a one-step "recipe"): a cooking record has to be
// long enough to hold more than one step. Shorter than this stops here, whether it is split automatically or by hand.
export const MIN_COOK_S = 30;
const TOO_SHORT = { title: "요리 영상이라기엔 너무 짧아요", why: `${MIN_COOK_S}초 이상, 요리하는 모습을 찍은 영상을 골라 주세요.\n단계를 나눌 만큼 길어야 레시피가 만들어져요.` };
const NOT_COOKING = { title: "요리 영상이 아닌 것 같아요", why: "영상에서 재료를 다루거나 조리하는 장면을 찾지 못했어요. 요리하는 모습이 나오는 영상을 골라 주세요." };

// why the video was not read, said as what happens next (the old toast told you to split by hand after it had already
// made the one-step record)
// -554: the daily counts go into the words (비회원 하루 1번, 회원은 하루 N번)
type Counts = { perDay?: number; memberPerDay?: number };
const times = perDayText;   // -779: a limit of 1,000,000 a day (the default now) reads as "더 많이"
function unreadWhy(why: keyof typeof UNREAD_TEXT, c: Counts): string {
  switch (why) {
    case "login": return "로그인하면 영상을 읽고, 요리 영상이면\n단계를 자동으로 나눠 드려요.";
    case "off": return "지금은 자동 단계 나누기가 꺼져 있어요.\n잠시 뒤 다시 해 주세요.";
    case "limit": return `오늘 자동 단계 나누기${c.perDay ? `(${times(c.perDay)})` : ""}를 모두 썼어요.\n내일 다시 자동으로 나눌 수 있어요.`;
    case "guest_limit": return `오늘 비회원 자동 나누기${c.perDay ? `(${times(c.perDay)})` : ""}를 모두 썼어요.\n로그인하면 ${times(c.memberPerDay)}까지 자동으로 나눠 드려요.`;
    case "long": return `${MAX_READ_MINUTES}분이 넘는 영상은 아직 자동으로 나누지 못해요.\n짧게 잘라서 다시 골라 주세요.`;
    // -769: the AI service itself said no. Credit or key trouble is the team's to fix; "many people" passes in a little while
    case "ai_blocked": return "AI 분석이 잠시 막혔어요. 운영팀이 확인하고 있어요.\n잠시 뒤 다시 해 주세요.";
    case "ai_busy": return "지금 사용자가 많아요. 잠시 뒤 다시 해 주세요.";
    default: return "영상을 읽지 못했어요.\n다른 영상을 골라 주세요.";
  }
}

export default function Analyze() {
  const router = useRouter();
  const { ms, mime, bytes, dish: given, sample, spot, fromKey, fromDish } = useLocalSearchParams<{ ms?: string; mime?: string; bytes?: string; dish?: string; sample?: string; spot?: string; fromKey?: string; fromDish?: string }>();
  const { draft, draftUri, setDraft, data, cardByKey, deleteRecord } = useApp();
  // 체험: the team video already has human-reviewed steps, so the try-out shows what a good split looks like
  const sampleCard = sample ? cardByKey(sample) : undefined;
  // S15P31E109-873: where the phone stood for a video just filmed here (chosen on 촬영 준비); a gallery video or the sample has none
  const spotKey = sample || Number(bytes) > 0 ? undefined : parseSpot(spot);
  // 따라 찍기 arrives with the followed dish name already filled in
  const [dish, setDish] = useState(given || "");
  // S15P31E109-891: ...and with the card it followed, which the record keeps ("따라 한 요리 · 원본 요리 이름", on this phone only). The name above can
  // be changed here; the card's own name stays as it was.
  const followed = sample ? undefined : parseFollowed(fromKey, fromDish);
  // S15P31E109-792: the split itself lives in splitJobs, outside this screen; this screen shows it and takes over its end
  const job = useSplitJob();
  // S15P31E109-888: the end of a run is taken over once, and only by the analyze screen that is in front (lib/backplan.mayTakeEnd)
  const focused = useIsFocused();
  const taken = useRef<string | null>(null);
  const live = !!job && !job.end && !job.cancelled;
  const stage = live ? job.stage : -1;
  const detail = live ? job.detail : "";
  // S15P31E109-968 (phone test: 단계 나누기 seemed to do nothing for a long time): between the press and the job really starting there are waits on the phone and the
  // network (the login token, the check for a stopped send, the record id...), and the screen kept the name form and a live button until `live` was set. `starting` is on
  // from the first line of run() and shows the progress view at once; it ends when the job is registered (from there `live` shows it) or when the run stops before that.
  // The ref is what a second press meets: a state set a moment ago is not read yet by the second call.
  const [starting, setStarting] = useState(false);
  const startingRef = useRef(false);
  // the clock of the start that begin() made at the press, taken over by run() (starttrace.ts)
  const startClock = useRef<StartTrace | null>(null);
  const [failed, setFailed] = useState(false);
  const [failedAt, setFailedAt] = useState(0);
  // S15P31E109-882: why the sending stopped (the failure screen says it in plain words), the last line of progress, and whether it was an automatic run
  const [failInfo, setFailInfo] = useState<{ why: FailView | null; last: string; auto: boolean; id?: string } | null>(null);
  // -390: a file that will not open as a video (arrived some other way than the checked gallery pick) gets its own
  // screen with the reason and a way to choose again, instead of a black picture and a split of nothing
  const [bad, setBad] = useState<{ title: string; why: string } | null>(null);
  // -486: the video could not be read (not logged in, reading off, ...), so nobody checked that it is a cooking video.
  // Ask instead of quietly making a one-step record: log in so it is read, or say it is a cooking video and split by hand.
  const [unread, setUnread] = useState<keyof typeof UNREAD_TEXT | null>(null);
  const [unreadCounts, setUnreadCounts] = useState<Counts>({});
  const pick = usePickVideo();
  // -510 (phone check): without a login the server cannot read the video, so a video of anything (a restaurant table)
  // went straight to a one-step record that could then be shared as a recipe. Say so before splitting and offer the
  // login that makes it read — and tell 'not cooking' apart — or an honest split by hand. Phone only: on the web the
  // login leaves the page and the picked video does not survive the trip.
  const [needLogin, setNeedLogin] = useState(false);
  // -554 (진미리): not logged in no longer means "split by hand". A guest gets a few automatic splits a day; the card says
  // how many and that a login gives more. guest = null while asking or when the server cannot be reached.
  const [guest, setGuest] = useState<ReadStatus | null>(null);
  const [savedRequestId,setSavedRequestId]=useState<string|null>(null);
  useEffect(()=>{
    if(sample)return;
    let active=true;
    void (async()=>{
      const owner=tokenSubject(await Auth.accessToken());
      if(!owner)return;
      const last=(await pointersFor(analysisPointers,owner)).filter(p=>!!p.requestId).at(-1);
      if(active)setSavedRequestId(last?.requestId??null);
    })();
    return()=>{active=false;};
  },[sample]);
  useEffect(() => {
    if (sample || Platform.OS === "web" || !Auth.loginSupported) return;
    Auth.accessToken().then((t) => setNeedLogin(!t), () => setNeedLogin(true));
  }, [sample]);
  useEffect(() => { if (needLogin) guestStatus().then(setGuest, () => setGuest(null)); }, [needLogin]);
  const guestCan = !!guest?.available && guest.left_today > 0;
  const toLogin = () => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries({ ms, mime, bytes, dish: dish.trim(), spot, ...followParams(followed) })) if (v) q.set(k, String(v));
    router.push({ pathname: "/login", params: { next: `/analyze?${q.toString()}` } });
  };
  // S15P31E109-557: a check that itself fails (the browser threw while opening the file) is a file that will not open, not "no problem found"
  useEffect(() => { if (draftUri && !sample) checkVideo(draftUri, null, mime).then((r) => { if (!r.ok) setBad(r); }, () => setBad(unreadable)); }, [draftUri]); // eslint-disable-line react-hooks/exhaustive-deps   // the stage that was running when it failed (wireframe v2 9쪽)
  // 영상 정보 (wireframe 7): length, where it came from, roughly how long splitting takes
  const [len, setLen] = useState(0);
  // S15P31E109-895 (11/16 phone test: "열 수 없는 영상을 고르면 아무 안내 없이 홈으로 돌아감"): a phone does not open the picked video before this screen (checkVideo is
  // the web's), so a video that does not open used to show this form as if all was well and was found out only after naming the dish and pressing 단계 나누기, or
  // not at all for a person who went home meanwhile. A video with no length (neither its own nor the picker's) now gets the screen that says so, with 다른 영상 고르기.
  useEffect(() => {
    if (!draftUri) return;
    let live = true;
    Media.duration(draftUri, Number(ms) > 0 ? Number(ms) / 1000 : null).then((d) => {
      if (!live) return;
      setLen(d);
      if (cannotBeOpened({ lengthS: d, sample: !!sample, running: splitJobs.running() })) setBad(cannotOpen);
    }, () => {});
    return () => { live = false; };
  }, [draftUri]); // eslint-disable-line react-hooks/exhaustive-deps
  // a cover frame for the video card, and from its shape whether it was filmed upright (wireframe v2 7쪽)
  const [cover, setCover] = useState<{ uri: string; tall: boolean } | null>(null);
  useEffect(() => {
    if (!draftUri || !len) return;
    Media.thumbs(draftUri, [Math.min(1, len / 2)]).then(([uri]) => {
      // S15P31E109-916: the size is read by react-native (expo-image has no getSize); the picture itself is drawn by expo-image
      if (uri) RNImage.getSize(uri, (w, h) => setCover({ uri, tall: h > w }), () => setCover({ uri, tall: false }));
    }, () => {});
  }, [draftUri, len]);
  const [shotAt] = useState(() => new Date().toLocaleTimeString("ko-KR", { hour: "numeric", minute: "2-digit" }));
  const from = sample ? "샘플 영상" : Number(bytes) > 0 ? "갤러리 영상" : "방금 찍은 영상";

  // -552: the progress card says what comes next — a split by hand starts from one step, a reading from its steps
  const byHandRun = live && job.mode === "manual";
  const sampleRun = live && job.mode === "sample";
  // S15P31E109-975: an iPhone screen that locks while the video goes up cuts the piece being sent (empty 400s on 11/20); keep it awake meanwhile
  const holdAwake = Platform.OS === "web" && live && !byHandRun && !sampleRun;
  useEffect(() => {
    if (!holdAwake) return;
    const env = browserEnv();
    return env ? holdScreen(env) : undefined;
  }, [holdAwake]);
  // -694: a once-a-second redraw while it runs so the time goes on
  const [, setNow] = useState(0);
  const upRate = useRef<{ id: string; t0: number | null; p0: number }>({ id: "", t0: null, p0: 0 });
  const ticking = live;
  useEffect(() => {
    if (!ticking) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [ticking]);
  // S15P31E109-792: the end of a split is taken over by whichever analyze screen is open. -760 made the finished split replace no other screen;
  // that stays: away from this screen the end waits in splitJobs, the home card shows it, and opening it brings the person here.
  // S15P31E109-888 (QA 11/16: "갑자기 다른 화면으로 이동"): this used to run on every analyze screen that was mounted, in front or not. A second one further down
  // the stack (a login that came back here opens one more) or one under another screen ran router.replace as well and replaced the screen the person was
  // on. Now only the screen in front takes the end, once for each run; a screen that is covered takes it when it comes to the front again.
  useEffect(() => {
    if (!job?.end || !mayTakeEnd({ focused, takenId: taken.current, jobId: job.id })) return;
    taken.current = job.id;
    const end = job.end, uri = job.uri;
    splitJobs.clear(job.id);
    // retry and 직접 나누기 on the failure screens read draftUri, so it points at this run's video again (another pick may have changed it)
    if (end.kind !== "done" && end.kind !== "sent" && uri !== draftUri) setDraft(draft, uri);
    if (end.kind === "done") { setDraft(end.draft, uri); router.replace("/result"); }
    else if (end.kind === "sent") router.replace({ pathname: "/analysis-status", params: { recordId: end.recordId } });
    else if (end.kind === "failed") { setFailedAt(end.at); setFailInfo({ why: end.reason ?? null, last: job.detail, auto: job.mode === "auto", id: job.id }); setFailed(true); }
    else if (end.kind === "unread") { setUnreadCounts({ perDay: end.perDay, memberPerDay: end.memberPerDay }); setUnread(end.why); }
    else if (end.kind === "not_cooking") setBad(NOT_COOKING);
    else setBad({ title: end.title, why: end.why });
  }, [job?.end, focused]); // eslint-disable-line react-hooks/exhaustive-deps
  const [stopSheet, askStop, chooseStop] = useConfirmSheet();
  // S15P31E109-895: the question about a name that does not look like a dish (begin below) and the name box it puts the cursor back into
  const [nameSheet, askName] = useConfirmSheet();
  const nameBox = useRef<ElementRef<typeof TextInput>>(null);
  const askingName = useRef(false);
  // S15P31E109-968: a start that is being prepared counts as running too (back goes home and the start goes on), also on the failure screen's retry
  const working = (live || starting) && !bad && (starting || (!failed && !unread));
  // the person chose to wait elsewhere: the split goes on and the home card shows it
  const waitAtHome = () => {
    void askSplitNotice();
    toast("단계 나누기는 계속돼요", { sub: "홈 화면 위쪽 카드에서 진행 상황을 볼 수 있어요" });
    backToTab(router, "/");
  };
  const stopAndLeave = () => {
    void askStop({ title: "단계 나누기를 멈출까요?", body: "멈추면 이번 단계 나누기 결과는 사라져요. 영상은 그대로 있어요.", confirm: "멈추기", cancel: "계속 나누기", icon: "hourglass-outline", tone: "danger" })
      .then((yes) => { if (yes && job) { splitJobs.cancel(job.id); void forgetUnsent(AsyncStorage, job.id).catch(() => {}); } });
  };
  // S15P31E109-772 (QA C-15): a video just recorded here (camera or 따라 찍기) is nowhere else yet: not in the gallery, and no draft is kept
  // before there are steps. Leaving without a word lost it. A gallery video (bytes known) and the sample are kept elsewhere and leave as before.
  const freshRecording = !sample && !(Number(bytes) > 0);
  const discardAndLeave = () => {
    void askStop({ title: "찍은 영상을 버릴까요?", body: "아직 단계를 나누지 않았어요. 지금 나가면 방금 찍은 영상은 남지 않아요.", confirm: "버리고 나가기", cancel: "계속하기", icon: "videocam-outline", tone: "danger" })
      .then((yes) => { if (yes) goBack(router); });
  };
  // the back key and the 뒤로 at the top answer the same way; while the split runs, back goes home and the split goes on (-792)
  const back = (): boolean => {
    const action = backOnAnalyze({ running: working, freshRecording });
    if (action === "leave") return false;
    if (action === "go-home-keep-running") waitAtHome(); else discardAndLeave();
    return true;
  };
  useBackHandler(back);
  // S15P31E109-895 (11/16 phone test): the name goes on the record and the card as typed, so a name that does not look like a dish ("누ㅠㄹ류자율 수4—…")
  // is asked about once, when 단계 나누기 is pressed. It never blocks: 이대로 쓰기 goes on with the name as it is, and 이름 고치기 (or closing the
  // sheet) puts the cursor back in the name box. Only the buttons of this form go through here; a retry or a split by hand from the failure screens
  // does not ask again. The check is on the phone only (lib/dishname.ts). A sample has its own name and is not asked about.
  async function begin(manual = false) {
    if (askingName.current || startingRef.current) return;   // S15P31E109-968: a second press while the first start is being prepared
    const clock = startTrace();   // S15P31E109-968: the clock of this start begins at the press; the person's own time on the question below is counted apart
    const issue = sampleCard ? null : dishNameIssue(dish);
    if (issue) {
      askingName.current = true;
      try {
        const keep = await clock.waiting(askName({ title: "요리 이름으로 보이지 않아요", body: `${dishNameWhy(issue)}\n이대로 쓸까요?`, confirm: "이대로 쓰기", cancel: "이름 고치기", icon: "create-outline", tone: "brand" }));
        // the sheet is still leaving the screen for a moment; a cursor put into the box before that does not stay (RenameSheet waits the same way)
        if (!keep) { setTimeout(() => nameBox.current?.focus(), 300); return; }
      } finally { askingName.current = false; }
    }
    clock.mark("name");
    startClock.current = clock;
    void run(manual);
  }
  // S15P31E109-968: `starting` is on from the first line of run() to the moment the job is registered, or to the end of the run when it stops before that (the person's 취소 on
  // a question, another split in the way, an error), so the progress view is there at once on every way in (the button, 다시 시도, 잠시 뒤 다시 해 볼게요) and a second press is turned away.
  async function run(manual = false) {
    // a retry from a failure screen has no press of 단계 나누기 before it: its clock begins here
    const clock = startClock.current ?? startTrace();
    startClock.current = null;
    if (startingRef.current) return;
    startingRef.current = true;
    setStarting(true);
    try { await runStart(manual, clock); }
    finally { startingRef.current = false; setStarting(false); }
  }
  async function runStart(manual: boolean, clock: StartTrace) {
    const uri = draftUri;
    if (!uri) return goBack(router);
    // -392: a double tap on 단계 나누기 started two splits; one split at a time for the whole app now
    // S15P31E109-882: an automatic run of the same video that failed is sent again under its record id, so the upload goes on from where it stopped
    let id = (!manual && !sampleCard && splitJobs.retryId(uri)) || "";
    // S15P31E109-869: one stopped send at a time (phone app). The same video picked again continues it under its record id, so only the pieces the
    // server does not have go up; a different video first asks: go on with the stopped one, or empty it (phone copy, server record and pieces) and send this one.
    if (!id && !manual && !sampleCard && Platform.OS !== "web") {
      const owner = tokenSubject(await Auth.accessToken().catch(() => null));
      clock.mark("token");
      const cur = splitJobs.get();
      const marks = owner ? await unsentFor(AsyncStorage, owner, cur && !cur.end && !cur.cancelled ? cur.id : null).catch(() => []) : [];
      for (const old of marks.slice(0, -1)) await abandonUnsent(old, deleteRecord);   // an older build kept up to five
      const stopped = marks.at(-1);
      const match = stopped ? samePick(stopped, uri, { bytes: Number(bytes) || undefined, duration: len }) : null;
      const kept = stopped && match === "size" ? await Store.videoUri(stopped.id).catch(() => null) : null;
      if (stopped && (match === "address" || (match === "size" && !!kept && await sameVideoFile(kept, uri)))) id = stopped.id;
      else if (stopped) {
        const a = await clock.waiting(chooseStop({ ...otherVideoAsk(stopped), confirm: "멈춘 영상 이어 보내기", extra: "새 영상 보내기", extraTone: "brand", cancel: "취소", icon: "cloud-upload-outline", tone: "brand" }));
        if (a === "confirm") {
          const r = await resumeUnsent(stopped);
          if (r === "no_video") toast("멈춘 영상을 찾지 못했어요", { sub: "새 영상으로 다시 단계 나누기를 눌러 주세요", tone: "error" });
          else if (r === "busy") toast("앞서 시작한 단계 나누기가 아직 진행 중이에요", { sub: "끝난 뒤에 이어 보낼 수 있어요", tone: "error" });
          return;
        }
        if (a !== "extra") return;
        await abandonUnsent(stopped, deleteRecord);
      }
      clock.mark("stalled");
    }
    if (!id) id = `r${Date.now().toString(36)}`;
    clock.mark("id");
    const params: Record<string, string> = {};
    for (const [k, v] of Object.entries({ ms, mime, bytes, dish: dish.trim(), sample, spot, ...followParams(followed) })) if (v) params[k] = String(v);
    const started = splitJobs.start({ id, uri, dish: dish.trim(), lengthS: len, mode: manual ? "manual" : sampleCard ? "sample" : "auto", startedAt: Date.now(), params });
    // S15P31E109-968: the job is registered (or another split is in the way): from here `live` shows the progress, so `starting` is done
    startingRef.current = false; setStarting(false);
    clock.mark("job");
    if (!started) { toast("앞서 시작한 단계 나누기가 아직 진행 중이에요", { sub: "끝난 뒤에 새 영상을 나눌 수 있어요", tone: "error" }); return; }
    void bindSpot(id, spotKey);   // S15P31E109-873: kept with the record id until it is saved (state.tsx saveRecord), on this phone only
    void bindFollowed(id, followed);   // S15P31E109-891: the same for the card this recording followed (the status screen makes the draft when the server has read the video)
    setFailed(false);
    const wanted = () => splitJobs.wanted(id);
    const name = dish.trim() || "오늘의 요리";
    const endWith = (end: Parameters<typeof splitJobs.finish>[1], title: string, body: string) => {
      if (splitJobs.finish(id, end)) void noticeSplitEnd(title, body);
    };
    let at: SplitStage = 0;
    try {
      // the file's own length first, the picker's/recording clock's `ms` when that cannot be read (Media.duration does both)
      const duration = await Media.duration(uri, Number(ms) > 0 ? Number(ms) / 1000 : null);
      clock.mark("size");
      if (!wanted()) return;
      // S15P31E109-557: neither gave a length (0), so a record of 0 seconds would be saved and split; it is a file that will not open
      if (!sampleCard && !(duration > 0)) return endWith({ kind: "bad", ...cannotOpen }, `${name} 영상을 열지 못했어요`, "앱을 열어 다른 영상을 골라 주세요");
      if (!sampleCard && duration > 0 && duration < MIN_COOK_S) return endWith({ kind: "bad", ...TOO_SHORT }, `${name} 영상이 너무 짧아요`, TOO_SHORT.title);
      splitJobs.step(id, (at = 1));
      // S15P31E109-783: an automatic split sends the whole original; the server takes the photos and the 27B model reads them. This screen (or
      // the home card) follows the upload; once the server has the video, the status screen and the home card follow the analysis.
      // S15P31E109-804: the steps live in lib/sendOriginal.ts, shared with the web 보내기 screen (send.tsx)
      if (!manual && !sampleCard) {
        // S15P31E109-968: the later steps of the start (capabilities, kept, record saved, upload session) mark themselves; the session is the last, and a start that
        // took more than 10 s from the press to it is reported once from there (starttrace.ts)
        const startMark = (step: StartStep) => { const slow = clock.mark(step); if (slow) void reportError("start.slow", slow, { recordId: id }); };
        const sent = await sendWholeOriginal({ id, uri, name, duration, mime, bytes: Number(bytes) || undefined, wanted, pickedUri: uri,
          detail: (text) => splitJobs.detail(id, text), mark: startMark });
        if (sent.kind === "stopped") return;
        if (sent.kind === "unread" && sent.why === "login") return endWith({ kind: "unread", why: "login" }, `${name} 단계를 자동으로 나누려면 로그인이 필요해요`, "앱을 열어 로그인해 주세요");
        if (sent.kind === "unread") return endWith({ kind: "unread", why: "off" }, `${name} 단계를 자동으로 나누지 못했어요`, "앱을 열어 이유를 확인해 주세요");
        return endWith({ kind: "sent", recordId: id }, `${name} 영상을 다 보냈어요`, "서버가 단계를 나누고 있어요. 끝나면 홈에서 확인할 수 있어요");
      }
      // steps read from the video on the server when that is on (S15P31E109-457); otherwise the plain split.
      // readSteps says "영상 장면 N개를 고르는 중" while it takes and sends the photos, then "장면을 읽고 단계를 나누는 중" once they are sent
      const read: ReadOutcome | null = manual || sampleCard ? null
        : await readSteps(uri, duration, id, (text) => {
          if (!wanted()) return;
          if (/단계를 나누는/.test(text)) splitJobs.step(id, (at = 2), ""); else splitJobs.detail(id, text);
        }).catch((): ReadOutcome => ({ kind: "unread", why: "failed" }));
      if (!wanted()) return;
      // -467: not a cooking video → stop here with the reason. Could not read it → the person splits it by hand
      // (one step over the whole video), never the made-up "불 켜고 예열하기, 볶기·섞기…" split on a video of anything.
      if (read?.kind === "not_cooking") return endWith({ kind: "not_cooking" }, `${name}: ${NOT_COOKING.title}`, "앱을 열어 다른 영상을 골라 주세요");
      if (read?.kind === "unread") return endWith({ kind: "unread", why: read.why, perDay: read.perDay, memberPerDay: read.memberPerDay }, `${name} 단계를 자동으로 나누지 못했어요`, "앱을 열어 이유를 확인해 주세요");
      const byHand = manual;
      const steps: Step[] = byHand ? [{ label: "단계 1", start: 0, end: Math.max(duration, 3), wrong: false }]
        : sampleCard ? sampleCard.steps.map((x) => ({ label: x.label, start: x.start, end: x.end, wrong: false }))
        : read?.kind === "steps" ? read.steps : [{ label: "단계 1", start: 0, end: Math.max(duration, 3), wrong: false }];
      splitJobs.step(id, (at = 3));   // the reading's last line is not the photos' progress
      // the sharpest of a few frames per step, so blog/SNS photos are not blurred (S15P31E109-342)
      const shots = await Media.stepShots(uri, steps, keyTime, (d, n) => { if (wanted()) splitJobs.detail(id, `${d}/${n}`); });
      if (!wanted()) return;
      steps.forEach((st, i) => (st.thumb = shots[i] || undefined));
      // -510: once the person said yes to "내 요리 영상을 단계 나누기 개선에 쓰기", new records start with it on
      const train = !sampleCard && draftTrainingDefault(await trainDefault());
      if (!wanted()) return;
      const draft = { id, dish: name, date: localDay(), duration, steps, train, mark: data.markDefault, mime: mime || "video/mp4", bytes: Number(bytes) || undefined, sample: !!sampleCard || undefined,
        origin: originOf({ sample: !!sampleCard, read: !byHand && read?.kind === "steps" }), made: new Date().toISOString(),
        // -527: the reading that made these steps, and the steps as first shown (before any fix)
        ...(read?.kind === "steps" && read.readId ? { readId: read.readId, readOwnerSubject: read.ownerSubject, readModel: read.model ?? null, postVer: POSTPROCESS_VERSION } : {}),
        firstSteps: firstSteps(steps),
        ...(followed ? { followedFrom: followed } : {}) };
      endWith({ kind: "done", draft }, `${name} 단계 나누기가 끝났어요`, `${steps.length}단계로 나눴어요. 눌러서 확인해 주세요`);
    } catch (e) {
      const x = e as { status?: number; code?: string };
      const reason = !manual && !sampleCard ? failView(e, { bytes: Number(bytes) || undefined }) : undefined;   // only the automatic run sends the video
      reportError("analyze", `${reason ? `${reason.kind}${x?.status ? ` ${x.status}` : ""}${x?.code ? ` ${x.code}` : ""}: ` : ""}${String((e as Error)?.message ?? e)}`);
      // S15P31E109-914: noted on the stopped-send mark too, so the home card can say why after the app was closed
      if (reason) void noteUnsentFailure(AsyncStorage, id, { kind: reason.kind, title: reason.title, retry: reason.retry, fresh: reason.fresh }).catch(() => {});
      endWith({ kind: "failed", at, ...(reason ? { reason } : {}) }, `${name} 단계를 나누지 못했어요`, reason ? `${reason.title}. 앱을 열어 다시 시도해 주세요` : "앱을 열어 다시 시도해 주세요");
    }
  }

  if (bad) {
    return (
      <SafeAreaView style={s.screen}>
        <View style={[s.page, st.center]}>
          <Chef mood="worried" size={140} ground />
          <Text style={[s.title, { textAlign: "center" }]}>{bad.title}</Text>
          <Text style={[s.body, { textAlign: "center" }]}>{bad.why}</Text>
          <View style={{ alignSelf: "stretch", gap: 10, marginTop: 12 }}>
            <Button title="다른 영상 고르기" icon="images-outline" onPress={() => { setDraft(null, null); backToTab(router, "/"); setTimeout(pick, 0); }} />
            <Button kind="ghost" title="홈으로" onPress={() => { setDraft(null, null); backToTab(router, "/"); }} />
          </View>
        </View>
      </SafeAreaView>
    );
  }

  // S15P31E109-968: a start in preparation (also the retry of a failure screen or of "잠시 뒤 다시 해 볼게요") shows the progress view below instead of the screen it came from
  if (unread && !starting) {
    return (
      <SafeAreaView style={s.screen}>
        <View style={[s.page, st.center]}>
          <Chef mood="worried" size={140} ground />
          <Text style={[s.title, { textAlign: "center" }]}>{/* S15P31E109-938 (QA 4회차: 비회원에게 오류처럼 보였다): a login is what is missing, not a problem with the video */}{unread === "login" || unread === "guest_limit" ? "로그인하면 AI가\n단계를 나눠 드려요" : unread === "ai_blocked" || unread === "ai_busy" ? "AI가 지금\n영상을 읽지 못해요" : "요리 영상인지\n확인하지 못했어요"}</Text>
          <Text style={[s.body, { textAlign: "center" }]}>{unreadWhy(unread, unreadCounts)}</Text>
          <View style={{ alignSelf: "stretch", gap: 10, marginTop: 12 }}>
            {unread === "login" || unread === "guest_limit" ? <Button title={unread === "guest_limit" ? "로그인하고 더 나누기" : "로그인하고 자동으로 나누기"} icon="log-in-outline" onPress={() => { setUnread(null); toLogin(); }} /> : null}
            {unread === "ai_busy" ? <Button title="잠시 뒤 다시 해 볼게요" icon="refresh" onPress={() => { setUnread(null); run(); }} /> : null}
            {/* S15P31E109-869: no split by hand here either (see the login card on the form) */}
            <Button kind={unread === "login" || unread === "guest_limit" || unread === "ai_busy" ? "ghost" : "primary"} title="다른 영상 고르기" icon="images-outline" onPress={() => { setUnread(null); setDraft(null, null); backToTab(router, "/"); setTimeout(pick, 0); }} />
          </View>
        </View>
      </SafeAreaView>
    );
  }

  if (failed && !starting) {
    // S15P31E109-882 (QA 11/16: "실패 안내 없음"): the screen says why it stopped (no connection, the server refused, too large, login) and how far it had got.
    // "다시 시도" sends the same video again under the same record id, so what already reached the server is not sent again.
    const why = failInfo?.why ?? null;
    const auto = failInfo?.auto !== false;
    const got = auto ? parseDetail(failInfo?.last ?? "").percent : null;
    const stoppedAt = auto ? `${STAGES[0]}${got ? ` · ${got}%까지` : ""}` : STAGES[failedAt];
    const again = why?.retry === false ? "다른 영상을 골라야 해요" : why?.fresh ? "처음부터 다시 올려요" : auto ? "멈춘 곳부터 이어서 올려요" : "처음부터 다시 나눠요";
    // S15P31E109-869 (사용자 결정 11-17): two ways out only — try again (or log in / choose another video) and 보내기 취소. Splitting by hand was offered here
    // although the AI split never ran; the app does not ask people to split from scratch (the person corrects an AI split, which is the answer data).
    // 보내기 취소 empties what this send left (phone copy, the empty server record, the server's pieces), the same as 그만두기 on the home card.
    const cancelSend = async () => {
      if (!(await askStop({ title: "영상 보내기를 그만둘까요?", body: "보내다 만 기록은 지워요. 휴대폰 갤러리에 있는 원래 영상은 그대로 있어요.", confirm: "그만두기", cancel: "그대로 두기", icon: "close-circle-outline", tone: "danger" }))) return;
      const sentId = failInfo?.id;
      if (auto && sentId) await abandonUnsent({ id: sentId }, deleteRecord);
      setFailed(false); setDraft(null, null); backToTab(router, "/");
    };
    return (
      <SafeAreaView style={s.screen}>
        {stopSheet}
        <View style={[s.page, st.center]}>
          <Chef mood="worried" size={140} ground />
          <Text style={[s.title, { textAlign: "center" }]}>{why?.title ?? "단계를 나누지 못했어요"}</Text>
          <Text style={[s.body, { textAlign: "center" }]}>{why ? why.why : <>영상은 기기에 그대로 있어요.{"\n"}다시 시도하거나 보내기를 그만둘 수 있어요.</>}</Text>
          <View style={[s.card, { alignSelf: "stretch", gap: 8 }]}>
            {[["요리", `${dish.trim() || "오늘의 요리"}${len ? ` · ${mmss(len)}` : ""}`], ["멈춘 곳", stoppedAt], ["다시 하면", again]].map(([k, v], i) => (
              <View key={k} style={[s.row, { justifyContent: "space-between" }]}><Text style={s.body}>{k}</Text><Text style={{ fontWeight: "700", color: i === 2 ? C.green : C.ink, flexShrink: 1, textAlign: "right" }}>{v}</Text></View>
            ))}
          </View>
          <View style={{ alignSelf: "stretch", gap: 10, marginTop: 12 }}>
            {why?.kind === "login" ? <Button title="로그인하고 이어서 올리기" icon="log-in-outline" onPress={toLogin} /> : null}
            {why?.retry === false ? <Button title="다른 영상 고르기" icon="images-outline" onPress={() => { setFailed(false); setDraft(null, null); backToTab(router, "/"); setTimeout(pick, 0); }} />
              : <Button kind={why?.kind === "login" ? "ghost" : "primary"} title={why?.fresh ? "처음부터 다시 올리기" : "다시 시도"} icon="refresh" onPress={() => run()} />}
            <Button kind="ghost" title="보내기 취소" onPress={() => { void cancelSend(); }} />
          </View>
        </View>
      </SafeAreaView>
    );
  }

  const busy = live || starting;
  // a sample or a split by hand shows three rows; a reading shows the four real stages
  const short = sampleRun || byHandRun;
  const rows: readonly string[] = sampleRun ? SAMPLE_STAGES : byHandRun ? MANUAL_STAGES : STAGES;
  const notes: readonly string[] = sampleRun ? SAMPLE_NOTE : byHandRun ? MANUAL_NOTE : STAGE_NOTE;
  // an automatic split is on its first row (the upload) for as long as it is on this screen; the server's rows follow on the status screen
  const rowNow = !live ? -1 : short ? shortRow(stage as SplitStage) : 0;
  // S15P31E109-796 (시안 C): the upload's own percent in the ring, and under it the same finish time as the status-bar notice
  // (bgnotice.uploadNotice: the speed seen so far plus the analysis estimate)
  const up = parseDetail(detail);
  if (live && job && upRate.current.id !== job.id) upRate.current = { id: job.id, t0: null, p0: 0 };
  if (live && up.phase === "upload" && up.percent !== null && upRate.current.t0 === null) upRate.current = { ...upRate.current, t0: Date.now(), p0: up.percent };
  const eta = live && job && !short ? uploadNotice({ dish: job.dish, lengthS: job.lengthS, detail, params: job.params, startedAt: job.startedAt, now: Date.now(),
    reduceMotion: false, uploadT0: upRate.current.t0, uploadP0: upRate.current.p0 }).title : "";
  // S15P31E109-869 (QA: "같은 영상을 다시 올릴 때 게이지 반응이 이상함"): the ring used to fill to 100% while the file was read for its fingerprint and then
  // drop back to 0% when the pieces started going up. It now shows only what is up on the server; the check moves without a number and says its percent below.
  const ringPercent = up.phase === "request" ? 100 : up.phase === "other" || up.phase === "check" ? null : up.percent;
  // a send that goes on after the app was closed (or the same video picked again) starts from what the server already has
  const resumedFrom = upRate.current.t0 !== null && upRate.current.p0 > 0 ? upRate.current.p0 : 0;
  // S15P31E109-968: no line of progress yet (the press was just made, or the job waits for the server's capabilities): nothing is being sent, so it says it is getting ready
  const sentence = up.phase === "upload" && (resumedFrom > 0 || job?.params.resumed) ? "멈춘 곳부터 이어 보내고 있어요" : sentenceOf(detail ? up.phase : "prepare", detail);
  // before the job exists (`starting` only) the name and length shown are the ones on the form
  const shownDish = (live && job ? job.dish : dish.trim()) || "오늘의 요리";
  const shownLen = live && job ? job.lengthS : len;
  // S15P31E109-882: how much is up and how long it will take, from the same line the home card shows ("38.0 / 102.8MB · 약 1분 남음")
  const more = extraOf(detail);
  const amountLine = [up.phase === "check" && up.percent !== null ? `영상 확인 ${up.percent}%` : "", more.amount, more.left ? `업로드 완료까지 ${more.left}` : "", more.size ? `영상 ${more.size}` : ""].filter(Boolean).join(" · ");
  return (
    <SafeAreaView style={s.screen}>
      {stopSheet}
      {nameSheet}
      {/* -416: flexGrow lets the 단계 나누기 button sit at the bottom like the other screens' main buttons */}
      <ScrollView contentContainerStyle={[s.page, { paddingTop: 12, flexGrow: 1 }]}>
        {/* -378: there was no way back from here (wrong video picked = stuck); hidden while the split runs */}
        {busy ? null : <BackBar title={sample ? "샘플 체험" : "촬영 완료"} onBack={() => { if (!back()) goBack(router); }} />}
        {/* -416 (wireframe v5 08): while splitting, the name form steps aside and the progress is the whole screen */}
        {/* -552 (phone check, 진미리): the progress sat near the top of the screen; header, stages and note now share
            one column centred in the screen */}
        {busy ? (
          <View style={{ flex: 1, justifyContent: "center", gap: 14, paddingBottom: 24 }}>
          {!short ? (
            // S15P31E109-796 (시안 C): one big ring, the stage under it, one sentence and the finish time; nothing else to read
            <View style={{ alignItems: "center", gap: 10 }}>
              <Text style={s.small}>{shownDish}{shownLen ? ` · ${mmss(shownLen)} 영상` : ""}{live && job && job.uri !== draftUri ? " · 앞서 시작한 영상" : ""}</Text>
              <StageRing row={0} percent={ringPercent} />
              <Text style={[s.title, { textAlign: "center" }]}>{sentence}</Text>
              {amountLine ? <Text style={[s.body, { textAlign: "center", color: C.ink, fontWeight: "700" }]}>{amountLine}</Text> : null}
              {up.phase === "upload" && resumedFrom > 0 ? <Text style={[s.small, { textAlign: "center" }]}>처음 {resumedFrom}%는 앞서 보낸 몫이에요</Text> : null}
              {Platform.OS === "web" && up.phase === "upload" ? <Text style={[s.small, { textAlign: "center" }]}>다 올라갈 때까지 화면을 켜 두고 이 화면에 머물러 주세요</Text> : null}
              {more.retries ? <Text style={[s.small, { textAlign: "center" }]}>연결이 불안정해서 {more.retries}번 다시 이어 올렸어요</Text> : null}
              {/* S15P31E109-968: no finish time while the job does not exist yet (the start is being prepared): the two lines would be an empty answer */}
              {eta ? <Text style={[s.small, { textAlign: "center" }]}>AI 분석 완료까지 전체 예상 시간</Text> : null}
              {eta ? <Text style={[s.body, { textAlign: "center" }]}>{eta}</Text> : null}
              {eta === "끝나는 시각을 계산하고 있어요" ? <View style={[s.row, { justifyContent: "center" }]} accessibilityRole="progressbar" accessibilityLabel="진행 속도를 확인하는 중"><ActivityIndicator size="small" color={C.brand} /><Text style={s.small}>전송 속도를 확인 중이에요. 진행 상황은 계속 갱신돼요.</Text></View> : null}
            </View>
          ) : (<>
          <View style={{ alignItems: "center", gap: 6 }}>
            {/* -792: a moving picture of what is happening in this stage instead of one spinner for all of them */}
            <StageArt kind={!short ? (stage === 0 ? "check" : "upload") : rowNow === 0 ? "check" : rowNow === 1 ? "read" : "photos"} />
            <Text style={s.small}>{job?.dish || "오늘의 요리"}{job?.lengthS ? ` · ${mmss(job.lengthS)}` : ""}{job && job.uri !== draftUri ? " · 앞서 시작한 영상" : ""}</Text>
            <Text style={[s.title, { textAlign: "center" }]}>{sampleRun ? "샘플을 준비하고 있어요" : byHandRun ? "직접 나눌 준비를 하고 있어요" : "영상을 서버로 보내고 있어요"}</Text>
            {sampleRun ? <Text style={[s.body, { textAlign: "center" }]}>준비된 단계와 사진을 보여 드려요</Text> : byHandRun ? <Text style={[s.body, { textAlign: "center" }]}>다음 화면에서 직접 단계를 나눠요</Text> : <Text style={[s.body, { textAlign: "center" }]}>{waitLine((Date.now() - (job?.startedAt ?? Date.now())) / 1000)}</Text>}
          </View>
          <View style={s.card}>
            <View style={st.bar}><View style={[st.barIn, { width: `${Math.round(((rowNow + 0.5) / (rows.length + 0.5)) * 100)}%` }]} /></View>
            {rows.map((label, i) => (
              <View key={label} accessible accessibilityLabel={`${label}, ${i < rowNow ? "완료" : i === rowNow ? "진행 중" : "대기 중"}${i === rowNow && detail ? `, ${detail}` : ""}, ${notes[i]}`} style={[s.row, { opacity: i > rowNow ? 0.4 : 1 }]}>
                <View style={[st.dot, i < rowNow && st.dotDone, i === rowNow && st.dotNow]}>
                  {i < rowNow ? <Icon name="checkmark" size={14} color="#fff" /> : i === rowNow ? <ActivityIndicator size="small" color={C.brand} /> : <Text style={st.num}>{i + 1}</Text>}
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={[s.body, i === rowNow && { color: C.ink, fontWeight: "700" }]}>{label}</Text>
                  <Text style={[s.small, i === rowNow && detail ? { color: C.brandInk } : null]}>{i === rowNow && detail ? detail : notes[i]}</Text>
                </View>
              </View>
            ))}
            <Text style={s.small}>{sampleRun ? "미리 준비된 단계를 다음 화면에서 살펴볼 수 있어요." : byHandRun ? "다음 화면에서 영상을 보며 직접 단계를 나눠요." : "다 올라가면 다음 화면에서 서버의 분석 단계를 이어서 보여 드려요."}</Text>
          </View>
          </>)}
          {/* -792: waiting does not hold the person here. Home (or the back key) keeps the split going; the home card shows it */}
          <Button title="홈에서 기다리기" icon="home-outline" onPress={waitAtHome} />
          <Text style={[s.small, { textAlign: "center" }]}>{short ? "다른 메뉴를 써도 계속돼요. 끝나면 홈 카드로 알려 드려요." : "다른 메뉴를 써도 계속 올라가요. 다 올라갈 때까지 앱을 완전히 닫지는 마세요.\n다 올라가면 서버가 분석을 이어 가고, 끝나면 홈 카드와 알림으로 알려 드려요."}</Text>
          {/* an upload that started cannot be called back (the server then makes the analysis), so 멈추기 is offered only where it really stops */}
          {short ? <Button kind="ghost" title="멈추기" icon="close" onPress={stopAndLeave} /> : null}
          </View>
        ) : (
          <>
            <Text style={s.title}>{given ? "이 요리가 맞나요?" : "어떤 요리를 했나요?"}</Text>
            <Text style={s.small}>요리 이름</Text>
            <TextInput ref={nameBox} value={dish} onChangeText={setDish} maxLength={30} placeholderTextColor={C.hint} placeholder="예: 김치볶음밥" style={[s.input, { minHeight: 52, fontSize: 17 }]} />
            {/* S15P31E109-938: no example chips under the box; the name is only the record's label and is not sent to the reading */}
          </>
        )}
        {len && !busy ? (
          <View style={[s.card, s.row]}>
            {cover ? <Image source={{ uri: cover.uri }} style={st.cover} cachePolicy={keepIn(cover.uri)} /> : <View style={[st.cover, { backgroundColor: C.sunk, alignItems: "center", justifyContent: "center" }]}><Icon name="film-outline" size={22} color={C.ink3} /></View>}
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={{ fontWeight: "700", color: C.ink }}>{sample ? "샘플 영상" : Number(bytes) > 0 ? "갤러리에서 고른 영상" : `오늘 ${shotAt} 촬영`}</Text>
              <Text style={s.small}>{[cover ? (cover.tall ? "세로" : "가로") : "", mmss(len), spotKey ? spotInfo(spotKey).note : "", ""   /* -950: recordings carry sound now (the microphone is asked when 찍기 starts) */].filter(Boolean).join(" · ")}</Text>
              <Text style={s.small}>이름은 나중에 바꿔도 돼요</Text>
            </View>
          </View>
        ) : null}
        {busy ? null : (
          <>
            <View style={{ flex: 1 }} />
            {/* -378 (proposal A): one line right above the button it is about; -416: centred, one line, button at the bottom */}
            <Text style={[s.small, { textAlign: "center" }]}>{sampleCard ? "이 샘플은 미리 준비한 단계로 체험해요." : "요리 이름은 기록에 표시돼요. 나중에 바꿀 수 있어요."}</Text>
            {savedRequestId?<Button kind="ghost" title="이전 영상 분석 상태 확인" onPress={()=>router.push({pathname:"/analysis-status",params:{requestId:savedRequestId}})} />:null}
            {needLogin && guestCan ? (
              <>
                {/* -554: a guest splits automatically too; the count and what a login gives are said before pressing */}
                <View style={[s.card, { gap: 4 }]}>
                  <Text style={{ fontWeight: "700", color: C.ink }}>로그인 없이도 자동으로 나눠 드려요</Text>
                  <Text style={s.small}>비회원은 {times(guest?.per_day)} 쓸 수 있어요 · 오늘 {guest?.left_today}번 남음{"\n"}로그인하면 {times(guest?.member_per_day)}까지 나눌 수 있어요.</Text>
                </View>
                <Button title="단계 나누기" icon="sparkles-outline" onPress={() => begin()} />
                <Button kind="ghost" title="로그인하고 더 많이 나누기" icon="log-in-outline" onPress={toLogin} />
              </>
            ) : needLogin ? (
              <>
                <View style={[s.card, { gap: 4 }]}>
                  <Text style={{ fontWeight: "700", color: C.ink }}>{guest?.available ? "오늘 비회원 자동 나누기를 다 썼어요" : "로그인하면 자동으로 나눠 드려요"}</Text>
                  <Text style={s.small}>{guest?.available ? `로그인하면 ${times(guest.member_per_day)}까지 자동으로 나눠 드려요.` : "영상을 읽고 단계를 나눠요."}{"\n"}요리 영상이 아니면 먼저 알려 드려요.</Text>
                </View>
                <Button title="로그인하고 자동으로 나누기" icon="log-in-outline" onPress={toLogin} />
                {/* S15P31E109-869 (사용자 결정 11-17): no split from scratch by hand. The person corrects an AI split; that correction is the answer the
                    model is measured and trained against, so a record with no AI split to compare is not offered. */}
              </>
            ) : <Button title={sampleCard ? "샘플 단계 보기" : "단계 나누기"} icon="sparkles-outline" onPress={() => begin()} />}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  center: { flex: 1, alignItems: "center", justifyContent: "center", gap: 10 },
  dot: { width: 26, height: 26, borderRadius: 13, borderWidth: 1.5, borderColor: C.line, alignItems: "center", justifyContent: "center" },
  dotDone: { backgroundColor: C.brand, borderColor: C.brand },
  dotNow: { borderColor: C.brand },
  num: { fontSize: 12, fontWeight: "700", color: C.ink3 },
  cover: { width: 72, height: 72, borderRadius: 12 },
  bar: { height: 6, borderRadius: 3, backgroundColor: C.sunk, overflow: "hidden" },
  barIn: { height: 6, borderRadius: 3, backgroundColor: C.brand },
});
