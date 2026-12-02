// 홈의 진행 카드 (S15P31E109-792). Work that goes on while the person is elsewhere is shown at the top of home:
//  - the step split started on this phone (splitJobs): running, or finished and waiting to be opened;
//  - a video analysis that the server owns (request-service), found from this account's saved request address.
// Before this, a person who left the waiting screen had to go back to 영상 올리기 and press 이전 영상 분석 상태 확인 to find it again.
// S15P31E109-895: a server analysis that is over (steps ready, steps still missing, stopped / not a cooking video) used to stay for 6 hours whatever the
// person did. It now goes away for good once its result is opened (the card, or 요리 단계 결과 확인 on the status screen) or its ✕ is pressed, and by
// itself after 24 hours (lib/cardclosecore.ts). A card that is still running, and the unsent-upload card, are as they were.
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { StageArt, type ArtKind } from "./StageArt";
import { Button, Icon, toast } from "./ui";
import { useConfirmSheet } from "./ConfirmSheet";
import { accessToken, hasLogin } from "../lib/auth";
import { analysisPointers, requestApi } from "../lib/analysisTransport";
import { pointersFor, viewStatus, type AnalysisView } from "../lib/durableAnalysis";
import { tokenSubject } from "../lib/ratingcore";
import { phaseArt } from "../lib/analysisview";
import { closeCard, closedFor, hideServerCard, isFinishedPhase } from "../lib/cardclosecore";
import { afterStatusError, cardWhenNoAnswer, HOME_STATUS_WAIT_MS, homePollMs, isGoingPhase, offlineCardText } from "../lib/homepoll";
import { abortAfter } from "../lib/authcore";
import type { RequestStatus } from "../lib/durableAnalysis";
import { elapsedText, homeLine, phaseRow, PIPE_STAGES } from "../lib/splitJob";
import { splitJobs, useSplitJob } from "../lib/splitJobStore";
import { C, s } from "../lib/theme";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { abandonUnsent, resumeUnsent } from "../lib/resumeUnsent";
import { lastOwner, rememberOwner, stoppedCardView, stoppedUnsent, type Unsent } from "../lib/unsentcore";
import { flushUploadPurges } from "../lib/upload";
import { usePickVideo } from "../lib/pick";
import { useApp } from "../lib/state";

// onClose: a finished card also has a ✕ that puts it away (S15P31E109-895). The card and the ✕ are two buttons side by side, not one inside the other,
// so a screen reader reads them as two and a tap on the ✕ can never open the card.
function Card({ art, title, sub, onPress, label, onClose }: { art: ArtKind; title: string; sub: string; onPress: () => void; label: string; onClose?: () => void }) {
  const face = (
    <>
      <StageArt kind={art} size={60} />
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={st.title} numberOfLines={2}>{title}</Text>
        <Text style={st.sub}>{sub}</Text>
      </View>
      <Icon name="chevron-forward" size={20} color={C.ink3} />
    </>
  );
  if (!onClose) {
    return <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={label} style={({ pressed }) => [s.card, st.card, pressed && s.pressed]}>{face}</Pressable>;
  }
  return (
    <View style={[s.card, st.card, st.closable]}>
      <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={label} style={({ pressed }) => [st.open, pressed && s.pressed]}>{face}</Pressable>
      <Pressable onPress={onClose} accessibilityRole="button" accessibilityLabel="카드 닫기" style={({ pressed }) => [st.close, pressed && s.pressed]}>
        <Icon name="close" size={20} color={C.ink3} />
      </Pressable>
    </View>
  );
}

// S15P31E109-869: the stopped send, with its two buttons on the card itself (it used to open the phone's plain alert with 지우기 · 나중에 · 이어서 올리기,
// where 지우기 forgot only the card and left the phone copy, the empty server record and the server's pieces). 이어 보내기 starts at once and opens the
// 분석 screen; 그만두기 asks once in the app's own sheet and then removes all of it. Leaving the card as it is is "later".
// S15P31E109-914: also offline (the account seen last online; 이어 보내기 waits for the connection) and with why it stopped (the failure noted
// while the app still ran). The main button follows the reason like the failure screen: 이어 보내기 / 처음부터 다시 올리기 / 로그인 / 다른 영상 고르기.
function StoppedCard({ u, online, onChange }: { u: Unsent; online: boolean; onChange: () => void }) {
  const router = useRouter();
  const { deleteRecord } = useApp();
  const pick = usePickVideo();
  const [sheet, ask] = useConfirmSheet();
  const [busy, setBusy] = useState(false);
  const line = stoppedCardView(u, online);
  const main = async () => {
    if (line.action === "wait") return;
    if (line.action === "login") { router.push("/login"); return; }
    if (line.action === "pick") {
      setBusy(true);
      try { await abandonUnsent(u, deleteRecord); } finally { setBusy(false); onChange(); }
      pick();
      return;
    }
    await resume();
  };
  const resume = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const r = await resumeUnsent(u);
      if (r === "started") router.push({ pathname: "/analyze", params: { dish: u.name, resumed: "1" } });
      else if (r === "busy") toast("다른 영상을 보내고 있어요", { sub: "그 영상이 끝난 뒤에 이어 보낼 수 있어요", tone: "error" });
      else toast("멈춘 영상을 찾지 못했어요", { sub: "영상을 다시 골라 단계 나누기를 해 주세요", tone: "error" });
    } finally { setBusy(false); onChange(); }
  };
  const stop = async () => {
    if (busy) return;
    const yes = await ask({ title: "영상 보내기를 그만둘까요?", body: "보내다 만 기록은 지워요. 휴대폰 갤러리에 있는 원래 영상은 그대로 있어요.", confirm: "그만두기", cancel: "그대로 두기", icon: "close-circle-outline", tone: "danger" });
    if (!yes) return;
    setBusy(true);
    try { await abandonUnsent(u, deleteRecord); toast("영상 보내기를 그만뒀어요"); }
    finally { setBusy(false); onChange(); }
  };
  return (
    <View style={[s.card, st.stopped]}>
      {sheet}
      <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }} accessible accessibilityLabel={`${line.title}, ${line.sub}, ${line.why}`}>
        <StageArt kind={!u.failure && online ? "upload" : "warn"} size={60} />
        <View style={{ flex: 1, gap: 2 }}>
          <Text style={st.title}>{line.title}</Text>
          <Text style={st.sub}>{line.sub}</Text>
        </View>
      </View>
      <Text style={[st.why, !u.failure && online && st.whyQuiet]}>{line.why}</Text>
      <Button title={line.button} icon={line.action === "wait" ? "cloud-offline-outline" : line.action === "pick" ? "images-outline" : line.action === "login" ? "log-in-outline" : "cloud-upload-outline"}
        disabled={busy || line.action === "wait"} onPress={() => { void main(); }} />
      <Button kind="ghost" title="그만두기" disabled={busy} onPress={() => { void stop(); }} />
    </View>
  );
}

export function AnalysisCards() {
  const router = useRouter();
  const job = useSplitJob();
  const [, setNow] = useState(0);
  const running = !!job && !job.end && !job.cancelled;
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [running]);

  // S15P31E109-938 (QA a3): offline = the last question got no answer (airplane mode); checkedAt = when the server last answered
  const [server, setServer] = useState<{ recordId: string; view: AnalysisView; dish?: string; owner: string; offline?: boolean; checkedAt: number | null } | null>(null);
  const [unsent, setUnsent] = useState<Unsent | null>(null);   // -881: an upload the app was closed in the middle of
  const [online, setOnline] = useState(true);   // -914: false while the phone holds a login but cannot reach the login server
  const load = useRef<() => void>(() => {});
  load.current = () => {
    void (async () => {
      const cur = splitJobs.get();
      const runningId = cur && !cur.end && !cur.cancelled ? cur.id : null;
      const owner = tokenSubject(await accessToken());
      if (!owner) {
        // S15P31E109-914: offline with a login kept: the stopped card still shows, for the account seen last online
        const kept = (await hasLogin().catch(() => false)) ? await lastOwner(AsyncStorage) : null;
        // -938: so does the progress card of that account, saying it cannot be checked now (it used to vanish, or stay as if still running)
        setServer((prev) => cardWhenNoAnswer(prev, kept));
        setOnline(!kept);
        setUnsent(kept ? await stoppedUnsent(AsyncStorage, kept, runningId) : null);
        return;
      }
      setOnline(true);
      void rememberOwner(AsyncStorage, owner).catch(() => {});
      void flushUploadPurges().catch(() => 0);   // -914: uploads given up while offline
      setUnsent(await stoppedUnsent(AsyncStorage, owner, runningId));
      // -783: a pointer has its request id only after the server accepted the request; before that it has the uploaded input
      const last = (await pointersFor(analysisPointers, owner)).filter((p) => !!p.requestId || !!p.inputRef).at(-1);
      if (!last) { setServer(null); return; }
      // -938: a question with no answer (airplane mode; Android's fetch can wait for ever) ends after HOME_STATUS_WAIT_MS as "no answer". The card
      // stays and says the connection is being checked, with the time of the last answer, instead of showing the last state as still going
      let status: RequestStatus | null = null;
      const requestId = last.requestId;
      if (requestId) {
        try { status = await abortAfter(HOME_STATUS_WAIT_MS, () => requestApi(owner).status(requestId)); }
        catch (e) {
          if (afterStatusError(e) === "offline") { setServer((prev) => cardWhenNoAnswer(prev, owner, last.recordId)); return; }
          throw e;
        }
      }
      // S15P31E109-895: read after the wait for the server, so a card put away meanwhile stays away
      const closed = (await closedFor(AsyncStorage, owner)).includes(last.recordId);
      if (tokenSubject(await accessToken()) !== owner) return;
      const view = viewStatus(status, !!last.inputRef);
      setServer(hideServerCard({ phase: view.phase, createdAt: last.createdAt, now: Date.now(), closed }) ? null
        : { recordId: last.recordId, view, dish: last.dish, owner, checkedAt: requestId ? Date.now() : null });
    })().catch(() => setServer(null));
  };
  // -914: offline, look again every 10 s so 이어 보내기 turns on by itself once the connection is back (nothing is sent until it is pressed)
  const waiting = !online && !!unsent;
  useEffect(() => {
    if (!waiting) return;
    const t = setInterval(() => load.current(), 10000);
    return () => clearInterval(t);
  }, [waiting]);
  // on every visit to home, and every 20 s while home is open and the analysis is still going; -938: every 10 s while the last question got
  // no answer, so the card comes back by itself once the connection does (lib/homepoll.ts)
  const every = homePollMs(server ? { phase: server.view.phase, offline: server.offline } : null);
  useFocusEffect(useCallback(() => {
    load.current();
    if (every === null) return;
    const t = setInterval(() => load.current(), every);
    return () => clearInterval(t);
  }, [every]));
  // the upload finished while the person was here: the server card takes over from the upload card
  useEffect(() => {
    if (job?.end?.kind !== "sent") return;
    splitJobs.clear(job.id);
    load.current();
  }, [job?.end]); // eslint-disable-line react-hooks/exhaustive-deps

  const cards: React.ReactNode[] = [];
  if (job && !job.cancelled && job.end?.kind !== "sent") {
    const line = homeLine(job);
    const art: ArtKind = !job.end ? (job.mode === "auto" ? "upload" : "read") : job.end.kind === "done" ? "done" : "check";
    const sub = !job.end ? `${line.sub} · ${elapsedText(Date.now() - job.startedAt)}` : line.sub;
    cards.push(<Card key="split" art={art} title={line.title} sub={sub} label={`${line.title}, ${sub}`}
      onPress={() => router.push({ pathname: "/analyze", params: job.params })} />);   // -869: a resumed send opens the 분석 screen too
  }
  if (unsent && !(job && job.id === unsent.id && !job.cancelled)) {
    cards.push(<StoppedCard key="unsent" u={unsent} online={online} onChange={() => load.current()} />);
  }
  if (server) {
    const dish = server.dish || "오늘의 요리";
    const ready = server.view.phase === "ready";
    const row = phaseRow(server.view.phase);
    // -938: a running card whose last question got no answer says so and stands still (the moving picture meant "the server is working")
    const cut = !!server.offline && isGoingPhase(server.view.phase);
    const offline = cut ? offlineCardText(server.dish, server.checkedAt) : null;
    const title = offline ? offline.title : ready ? `${dish} 단계 나누기가 끝났어요` : server.view.notCooking ? `${dish}: 요리 영상이 아니에요` : server.view.phase === "failed" ? `${dish} 분석이 멈췄어요` : `${dish} 분석 중 · ${server.view.stage}`;
    const sub = offline ? offline.sub : ready ? "눌러서 나뉜 단계를 확인해 주세요" : row >= 0 && row < PIPE_STAGES.length
      ? `${row + 1}/${PIPE_STAGES.length} ${PIPE_STAGES[row]}${server.view.percent !== null ? ` · ${server.view.percent}%` : ""}` : "눌러서 자세히 보기";
    // S15P31E109-895: a finished card goes away once it is opened (this press, or 요리 단계 결과 확인 on the status screen) or its ✕ is pressed
    const finished = isFinishedPhase(server.view.phase);
    const putAway = () => { void closeCard(AsyncStorage, server.owner, server.recordId).catch(() => {}); };
    cards.push(<Card key="server" art={cut ? "warn" : phaseArt(server.view.phase)} title={title} sub={sub} label={`${title}, ${sub}`}
      onPress={() => { if (finished) putAway(); router.push({ pathname: "/analysis-status", params: { recordId: server.recordId } }); }}
      onClose={finished ? () => { putAway(); setServer(null); } : undefined} />);
  }
  return cards.length ? <View style={{ gap: 10 }}>{cards}</View> : null;
}

const st = StyleSheet.create({
  card: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, minHeight: 84, borderWidth: 1, borderColor: C.brandSoft },
  title: { fontSize: 17, lineHeight: 23, fontWeight: "700", color: C.ink },
  sub: { fontSize: 15, color: C.ink2 },
  // a card with a ✕: the card's own padding moves into the part that opens it, so the whole card (not just its inside) still opens it
  closable: { paddingHorizontal: 0, paddingVertical: 0, gap: 0 },
  open: { flex: 1, flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, paddingLeft: 16, paddingRight: 4 },
  close: { width: 48, height: 48, marginRight: 4, alignItems: "center", justifyContent: "center" },
  stopped: { gap: 10, paddingVertical: 14, borderWidth: 1, borderColor: C.brandSoft },
  why: { fontSize: 15, lineHeight: 21, fontWeight: "700", color: "#c8443a" },
  whyQuiet: { fontWeight: "400", color: C.ink2 },
});
