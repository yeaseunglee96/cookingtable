// 영상 보내기 (S15P31E109-804, 시안 B "한 화면에 한 가지만"): the way in for participants on an iPhone, who cannot install the Android app.
// The recruitment page sends them to /app/send. One question and one filled button per screen, sized for people in their 50s and 60s
// (body 18, title 28, the big 64px button):
//   1/3 어떤 요리 영상을 보낼까요?  → the photo library
//   2/3 이 영상이 맞나요?           → the cover, the length and the dish name
//   3/3 보내는 중이에요             → one big number, "화면을 끄지 마세요"; a stop (screen off, connection lost) offers 이어서 보내기,
//                                    which continues the same upload (sendRecipeAnalysis keeps it per record id)
//   다 보냈어요                     → the analysis status screen, then the same review as the app: every step 맞아요 or 수정할래요 (the span on
//                                    the timeline and the name), and only then the reward. That review is what the reward pays for.
// The sending itself is lib/sendOriginal.ts, the same code the app's 분석 screen runs.
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { Image } from "expo-image";
import { keepIn } from "../components/Photo";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, Chef } from "../components/ui";
import * as Auth from "../lib/auth";
import { reportError, svcConfig } from "../lib/appsvc";
import { LIMITS } from "../lib/limits";
import * as Media from "../lib/media";
import { pickVideoAsset, type PickedVideo } from "../lib/pick";
import { sendWholeOriginal } from "../lib/sendOriginal";
import { MIN_SEND_S, mmssKo, PHASE_LINE, progressOf, remainingText, screenOffStopsSend, stopReason } from "../lib/sendflow";
import { splitJobs } from "../lib/splitJobStore";
import { failView } from "../lib/uploadfail";
import { C, FONT } from "../lib/theme";
import { KeyboardSafe } from "../components/KeyboardSafe";
import { WebPushCard } from "../components/WebPushCard";

type Step = "checking" | "pick" | "confirm" | "sending" | "stopped" | "sent" | "blocked";

// keeps an iPhone from locking its screen while the video goes up (Safari 16.4+); a phone without it just shows the warning
type WakeLock = { release: () => Promise<void> };
async function holdScreen(): Promise<WakeLock | null> {
  try {
    const n = (globalThis as { navigator?: { wakeLock?: { request: (t: "screen") => Promise<WakeLock> } } }).navigator;
    return n?.wakeLock ? await n.wakeLock.request("screen") : null;
  } catch { return null; }
}

export default function Send() {
  const router = useRouter();
  const { retry } = useLocalSearchParams<{ retry?: string }>();
  const [step, setStep] = useState<Step>("checking");
  const [video, setVideo] = useState<(PickedVideo & { length: number }) | null>(null);
  const [cover, setCover] = useState<string | null>(null);
  const [dish, setDish] = useState("");
  const [detail, setDetail] = useState("");
  const [stop, setStop] = useState<{ title: string; body: string } | null>(null);
  const [blocked, setBlocked] = useState<{ title: string; body: string } | null>(null);
  const [picking, setPicking] = useState(false);
  const [pickError, setPickError] = useState<{ title: string; body: string } | null>(null);
  const runId = useRef<string | null>(null);
  const hidden = useRef(false);
  const rate = useRef<{ t: number; pct: number } | null>(null);
  const [, tick] = useState(0);

  // signed in and connected to the team service? Otherwise the login screen does both and comes back here (login.tsx finish()).
  useEffect(() => {
    let live = true;
    void (async () => {
      const token = await Auth.accessToken();
      const cfg = await svcConfig().catch(() => null);
      if (!live) return;
      if (!token || !cfg?.enabled) { router.replace({ pathname: "/login", params: { next: "/send" } }); return; }
      setStep("pick");
    })();
    return () => { live = false; };
  }, [retry]); // eslint-disable-line react-hooks/exhaustive-deps

  // a page hidden while sending (screen off, another app) is why Safari stopped it
  useEffect(() => {
    if (Platform.OS !== "web" || typeof document === "undefined") return;
    const on = () => { if (document.visibilityState === "hidden" && step === "sending") hidden.current = true; };
    document.addEventListener("visibilitychange", on);
    return () => document.removeEventListener("visibilitychange", on);
  }, [step]);

  useEffect(() => {
    if (step !== "sending") return;
    const t = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, [step]);

  async function pick() {
    if (picking) return;
    setPicking(true); setPickError(null);
    try {
      const a = await pickVideoAsset();
      if (!a) return;
      const length = await Media.duration(a.uri, a.ms > 0 ? a.ms / 1000 : null).catch(() => 0);
      if (!(length > 0)) { setPickError({ title: "이 영상을 열지 못했어요", body: "사진이 아니라 영상을 골랐는지 확인해 주세요. 영상은 오른쪽 아래에 3:25처럼 길이가 적혀 있어요." }); return; }
      if (length < MIN_SEND_S) { setPickError({ title: "영상이 너무 짧아요", body: `${MIN_SEND_S}초 이상, 요리하는 모습을 찍은 영상을 골라 주세요.` }); return; }
      if (length > LIMITS.seconds) { setPickError({ title: `이 영상은 ${mmssKo(length)}이라 받을 수 없어요`, body: `${mmssKo(LIMITS.seconds)} 이하 영상을 골라 주세요.` }); return; }
      setVideo({ ...a, length });
      setCover(null);
      Media.thumbs(a.uri, [Math.min(1, length / 2)]).then(([uri]) => setCover(uri || null), () => {});
      setStep("confirm");
    } finally { setPicking(false); }
  }

  async function send() {
    if (!video) return;
    // the same record id on 이어서 보내기, so the upload continues instead of starting over
    const id = runId.current ?? `r${Date.now().toString(36)}`;
    runId.current = id;
    const name = dish.trim() || "오늘의 요리";
    if (!splitJobs.start({ id, uri: video.uri, dish: name, lengthS: video.length, mode: "auto", startedAt: Date.now(),
      params: { ms: String(video.ms), mime: video.mime, bytes: String(video.bytes), dish: name } })) {
      setStop({ title: "앞서 보내던 영상이 아직 가고 있어요", body: "그 영상이 끝난 뒤에 보내 주세요." });
      setStep("stopped");
      return;
    }
    hidden.current = false; rate.current = null; setDetail(""); setStop(null); setStep("sending");
    splitJobs.step(id, 1);
    const lock = await holdScreen();
    try {
      const end = await sendWholeOriginal({ id, uri: video.uri, name, duration: video.length, mime: video.mime, bytes: video.bytes,
        wanted: () => splitJobs.wanted(id), detail: (text) => { splitJobs.detail(id, text); setDetail(text); } });
      if (end.kind === "stopped") return;
      if (end.kind === "unread") {
        splitJobs.clear(id);
        if (end.why === "login") { router.replace({ pathname: "/login", params: { next: "/send" } }); return; }
        setBlocked({ title: "지금은 영상을 받을 수 없어요", body: "분석 서버가 잠시 쉬고 있어요. 잠시 뒤 다시 들어와 주세요." });
        setStep("blocked");
        return;
      }
      splitJobs.finish(id, { kind: "sent", recordId: id });
      splitJobs.clear(id);
      setStep("sent");
    } catch (e) {
      const message = String((e as Error)?.message ?? e);
      reportError("send.web", message);
      splitJobs.clear(id);
      // S15P31E109-906: a video the server will not take (longer than it splits automatically, too big, a type it does not read) is said as that, with
      // its numbers; sending it again cannot work, so there is no 이어서 보내기, only 처음으로
      if ((e as { kind?: unknown } | null)?.kind === "limit") {
        const why = failView(e);
        setBlocked({ title: why.title, body: why.why });
        setStep("blocked");
        return;
      }
      setStop(stopReason(message, hidden.current));
      setStep("stopped");
    } finally {
      await lock?.release().catch(() => {});
    }
  }

  function quit() {
    if (runId.current) splitJobs.cancel(runId.current);
    setStep(video ? "confirm" : "pick");
  }

  function another() {
    runId.current = null; setVideo(null); setCover(null); setDish(""); setDetail(""); setStop(null); setStep("pick");
  }

  const p = progressOf(detail);
  const now = { t: Date.now(), pct: p.pct };
  if (step === "sending" && p.phase === "upload" && (!rate.current || rate.current.pct > p.pct)) rate.current = now;
  const left = step === "sending" && p.phase === "upload" ? remainingText(rate.current, now) : null;

  if (step === "checking") {
    return <SafeAreaView style={st.screen}><View style={[st.page, st.center]}><ActivityIndicator color={C.brand} size="large" /></View></SafeAreaView>;
  }

  const dots = (n: number) => (
    <View style={{ gap: 10 }}>
      <View style={st.dots} accessibilityLabel={`3단계 중 ${n}단계`}>{[1, 2, 3].map((i) => <View key={i} style={[st.dot, i <= n && st.dotOn]} />)}</View>
      <Text style={st.stepNo}>{n} / 3</Text>
    </View>
  );

  let body: React.ReactNode, foot: React.ReactNode;
  if (step === "pick") {
    body = <>
      {dots(1)}
      <Text style={st.title} accessibilityRole="header">어떤 요리 영상을{"\n"}보낼까요?</Text>
      <Text style={st.body}>사진 앱에 있는 영상 1편을 골라 주세요. 요리하는 손이 보이면 좋아요.</Text>
      {pickError ? <View style={st.warn} accessibilityLiveRegion="polite"><Text style={st.warnTitle}>{pickError.title}</Text><Text style={st.warnBody}>{pickError.body}</Text></View>
        : <Chef mood="happy" size={130} style={{ alignSelf: "center", marginTop: 16 }} />}
      {/* S15P31E109-941: on an iPhone in Safari, how to get the "끝났어요" notice (Home Screen app); there, the button for it */}
      <WebPushCard when="before" />
    </>;
    foot = <>
      <Button big title={picking ? "여는 중…" : pickError ? "다시 고르기" : "사진 앱에서 고르기"} icon="images-outline" onPress={pick} disabled={picking} />
      <Pressable onPress={() => router.replace("/")} accessibilityRole="link" style={st.link}><Text style={st.linkText}>보낸 영상과 결과 보기</Text></Pressable>
    </>;
  } else if (step === "confirm" && video) {
    body = <>
      {dots(2)}
      <Text style={st.title} accessibilityRole="header">이 영상이 맞나요?</Text>
      <View style={st.cover}>
        {cover ? <Image source={{ uri: cover }} style={StyleSheet.absoluteFill} contentFit="cover" cachePolicy={keepIn(cover)} accessibilityIgnoresInvertColors /> : null}
        <View style={st.len}><Text style={st.lenText}>{mmssKo(video.length)}</Text></View>
      </View>
      <View style={{ gap: 8 }}>
        <Text style={st.label} nativeID="dishLabel">무슨 요리인가요?</Text>
        <TextInput style={st.input} value={dish} onChangeText={setDish} placeholder="예: 볶음밥" placeholderTextColor={C.hint}
          accessibilityLabelledBy="dishLabel" accessibilityLabel="무슨 요리인가요?" maxLength={30} returnKeyType="done" />
      </View>
    </>;
    foot = <>
      <Button big title="맞아요, 보내기" icon="paper-plane-outline" onPress={send} />
      <Pressable onPress={() => { setVideo(null); setStep("pick"); void pick(); }} accessibilityRole="button" style={st.link}><Text style={st.linkText}>다른 영상 고르기</Text></Pressable>
    </>;
  } else if (step === "sending") {
    body = <>
      {dots(3)}
      <Text style={st.title} accessibilityRole="header">보내는 중이에요</Text>
      <View style={{ gap: 12, marginTop: 8 }} accessibilityLabel={`${p.pct}퍼센트`} accessibilityRole="progressbar">
        <Text style={st.pct}>{p.pct}<Text style={st.pctUnit}>%</Text></Text>
        <View style={st.bar}><View style={[st.barFill, { width: `${Math.max(2, p.pct)}%` }]} /></View>
        <Text style={st.body}>{left ?? PHASE_LINE[p.phase]}</Text>
      </View>
      {/* S15P31E109-954: only the upload needs this screen; say so, so that nobody waits here for the analysis too */}
      <Text style={[st.body, { fontFamily: FONT.bold }]}>다 올라가면 이 화면을 닫아도 돼요. 분석은 서버에서 이어서 해요.</Text>
      {/* S15P31E109-888: only where the screen going off really stops the send (not the Android app, whose keep-alive service goes on) */}
      {screenOffStopsSend(Platform.OS) ? <View style={st.warn}><Text style={st.warnTitle}>화면을 끄지 마세요.</Text><Text style={st.warnBody}>화면이 꺼지거나 다른 앱으로 가면 보내기가 멈춰요. 멈추면 이어서 보낼 수 있어요.</Text></View> : null}
    </>;
    foot = <Pressable onPress={quit} accessibilityRole="button" style={st.link}><Text style={st.linkText}>멈추기</Text></Pressable>;
  } else if (step === "stopped") {
    body = <>
      {dots(3)}
      <Text style={st.title} accessibilityRole="header">{stop?.title ?? "보내기가 멈췄어요"}</Text>
      <Text style={st.body}>{stop?.body}</Text>
      <Chef mood="worried" size={110} style={{ alignSelf: "center", marginTop: 12 }} />
    </>;
    foot = <>
      <Button big title="이어서 보내기" icon="refresh" onPress={send} />
      <Pressable onPress={another} accessibilityRole="button" style={st.link}><Text style={st.linkText}>다른 영상 고르기</Text></Pressable>
    </>;
  } else if (step === "blocked") {
    body = <>
      <Text style={st.title} accessibilityRole="header">{blocked?.title}</Text>
      <Text style={st.body}>{blocked?.body}</Text>
      <Chef mood="worried" size={110} style={{ alignSelf: "center", marginTop: 12 }} />
    </>;
    foot = <Button big title="처음으로" onPress={another} />;
  } else {
    // sent: the server splits it now; the person comes back to check every step, which is what the reward is for
    body = <View style={[st.center, { gap: 14, flex: 1 }]}>
      <Chef mood="joy" size={140} />
      <Text style={[st.title, { textAlign: "center" }]} accessibilityRole="header">다 보냈어요.{"\n"}고맙습니다!</Text>
      <Text style={[st.body, { textAlign: "center" }]}>이제 서버가 영상을 읽고 요리 단계를 나눠요. 몇 분 걸려요.</Text>
      {/* S15P31E109-941: the video is on the server now, so closing this page stops nothing */}
      <Text style={[st.body, { textAlign: "center", fontFamily: FONT.bold }]}>이 화면을 닫아도 분석은 서버에서 계속돼요.</Text>
      <WebPushCard when="after" />
      <View style={[st.warn, st.next]}><Text style={st.warnTitle}>아직 끝이 아니에요</Text><Text style={st.warnBody}>나눠진 단계를 보고 맞는지 확인해 주세요. 틀린 곳은 고칠 수 있어요. 확인까지 마쳐야 참여가 끝나요.</Text></View>
    </View>;
    foot = <>
      <Button big title="단계 확인하러 가기" icon="list-outline" onPress={() => runId.current && router.replace({ pathname: "/analysis-status", params: { recordId: runId.current } })} />
      <Pressable onPress={another} accessibilityRole="button" style={st.link}><Text style={st.linkText}>다른 영상 보내기</Text></Pressable>
    </>;
  }

  return (
    <SafeAreaView style={st.screen}>
      <KeyboardSafe><ScrollView contentContainerStyle={[st.page, { flexGrow: 1 }]} keyboardShouldPersistTaps="handled">{body}</ScrollView></KeyboardSafe>
      <View style={st.foot}><View style={st.footIn}>{foot}</View></View>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  screen: { flex: 1, backgroundColor: C.bg },
  page: { paddingHorizontal: 22, paddingTop: 20, paddingBottom: 24, gap: 16, width: "100%", maxWidth: 520, alignSelf: "center" },
  center: { alignItems: "center", justifyContent: "center" },
  dots: { flexDirection: "row", gap: 8 },
  dot: { flex: 1, height: 6, borderRadius: 3, backgroundColor: "#e2d7cd" },
  dotOn: { backgroundColor: C.brand },
  stepNo: { fontFamily: FONT.bold, fontSize: 16, color: C.brandInk },
  title: { fontFamily: FONT.bold, fontSize: 28, lineHeight: 37, color: C.ink, letterSpacing: -0.6 },
  body: { fontFamily: FONT.regular, fontSize: 18, lineHeight: 27, color: C.ink2 },
  label: { fontFamily: FONT.bold, fontSize: 17, color: C.ink },
  input: { fontFamily: FONT.regular, height: 58, borderRadius: 12, borderWidth: 1.5, borderColor: "#d9cdc2", backgroundColor: C.card, paddingHorizontal: 16, fontSize: 19, color: C.ink },
  cover: { width: "100%", aspectRatio: 16 / 10, borderRadius: 16, backgroundColor: C.sunk, overflow: "hidden" },
  len: { position: "absolute", right: 10, bottom: 10, backgroundColor: "rgba(0,0,0,0.68)", borderRadius: 8, paddingHorizontal: 10, paddingVertical: 4 },
  lenText: { fontFamily: FONT.bold, fontSize: 16, color: "#fff" },
  pct: { fontFamily: FONT.bold, fontSize: 52, lineHeight: 58, color: C.ink, letterSpacing: -1 },
  pctUnit: { fontSize: 26 },
  bar: { height: 18, borderRadius: 9, backgroundColor: "#eadfd5", overflow: "hidden" },
  barFill: { height: "100%", borderRadius: 9, backgroundColor: C.brand },
  warn: { backgroundColor: C.brandSoft, borderRadius: 14, padding: 16, gap: 4 },
  warnTitle: { fontFamily: FONT.bold, fontSize: 18, lineHeight: 26, color: "#5a2006" },
  warnBody: { fontFamily: FONT.regular, fontSize: 17, lineHeight: 25, color: "#6e2a0a" },
  next: { alignSelf: "stretch" },
  foot: { borderTopWidth: 1, borderTopColor: C.line, backgroundColor: "rgba(251,247,243,0.96)" },
  footIn: { paddingHorizontal: 22, paddingTop: 12, paddingBottom: 18, gap: 4, width: "100%", maxWidth: 520, alignSelf: "center" },
  link: { minHeight: 52, alignItems: "center", justifyContent: "center" },
  linkText: { fontFamily: FONT.regular, fontSize: 18, color: C.ink2, textDecorationLine: "underline" },
});
