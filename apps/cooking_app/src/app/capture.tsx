// 촬영: back camera (0.4.17: no framing guide), record start -> finish, then name the dish and analyze.
// Native records MP4 (what the team API accepts). Browsers cannot record through expo-camera, so web offers the gallery.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { CameraView, PermissionStatus, useCameraPermissions, useMicrophonePermissions } from "expo-camera";
import { Accelerometer } from "expo-sensors";
import { useKeepAwake } from "expo-keep-awake";
import { useIsFocused, useRouter } from "expo-router";
import { goBack } from "../lib/nav";
import { useEffect, useRef, useState } from "react";
import { AppState, Linking, Platform, Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useConfirmSheet } from "../components/ConfirmSheet";
import { BackBar, Button, Chef, Icon, toast } from "../components/ui";
import { splitJobs } from "../lib/splitJobStore";
import { blocksNewVideo, INPUT_BUSY } from "../lib/splitJob";
import { mmss } from "../lib/domain";
import { backOnCapture } from "../lib/backplan";
import { handOffCamera, previewCameraOn } from "../lib/capturespot";
import { pushSample, STEADY_INTERVAL_MS, STEADY_TEXT, steadiness, type Accel, type Steady } from "../lib/steady";
import { usePickVideo } from "../lib/pick";
import { useApp } from "../lib/state";
import { useBackHandler } from "../lib/useBackHandler";
import { C, s } from "../lib/theme";

// 촬영 준비 (S15P31E109-316, -873). 0.4.17 (장효준 2026-11-22 최종 미리보기 ④, S15P31E109-873·906 의 '위치 고르기·점선 박스'를 되돌림): 위치 세 가지와 점선 박스,
// 밝기 줄을 없애고 카메라 화면을 크게 보여 준다. 그 밑 '휴대폰 고정' 줄은 가속도 센서로 실제로 잰 값만 말한다(lib/steady.ts). 센서가 없으면 그 줄을 그리지 않는다.
// 옛 기록에 남은 '위에서 찍음'(Rec.spot)은 그대로 두고 읽기만 한다(lib/capturespot.ts): 새 기록에는 위치가 붙지 않는다.
const TIPS_KEY = "recipick-capture-tips-off";

export default function Capture() {
  useKeepAwake();
  const router = useRouter();
  const { setDraft, confirmReplaceDraft } = useApp();
  const pick = usePickVideo();
  const cam = useRef<CameraView>(null);
  const [camPerm, askCam, getCam] = useCameraPermissions();
  // -950 (QA 11/18): recordings carry sound now. The microphone is asked when 찍기 starts; a "no" still records, without sound
  const [micPerm, askMic] = useMicrophonePermissions();
  const [permissionBusy, setPermissionBusy] = useState(false);
  const [permissionMessage, setPermissionMessage] = useState("");
  const awaitingSettings = useRef(false);
  // S15P31E109-873: the preview camera runs only while the app is in front (and this screen is on top, see focused below)
  const [appActive, setAppActive] = useState(() => AppState.currentState !== "background" && AppState.currentState !== "inactive");
  useEffect(() => {
    const sub = AppState.addEventListener("change", (state) => {
      setAppActive(state === "active");
      if (state !== "active" || Platform.OS === "web") return;
      const returningFromSettings = awaitingSettings.current;
      awaitingSettings.current = false;
      getCam().then((permission) => {
        if (permission.granted) setPermissionMessage("");
        else if (returningFromSettings) setPermissionMessage("아직 카메라가 허용되지 않았어요. 설정에서 다시 확인해 주세요.");
      }, () => { if (returningFromSettings) setPermissionMessage("권한을 확인하지 못했어요. 다시 시도해 주세요."); });
    });
    return () => sub.remove();
  }, [getCam]);
  async function enableCamera() {
    if (!camPerm || permissionBusy) return;
    setPermissionBusy(true); setPermissionMessage("");
    try {
      if (camPerm.canAskAgain) await askCam();
      else { awaitingSettings.current = true; await Linking.openSettings(); }
    } catch {
      awaitingSettings.current = false;
      setPermissionMessage(camPerm.canAskAgain ? "카메라 권한을 요청하지 못했어요. 다시 시도해 주세요." : "설정을 열지 못했어요. 휴대폰 설정에서 카메라를 허용해 주세요.");
    } finally { setPermissionBusy(false); }
  }
  const [rec, setRec] = useState(false);
  const [sec, setSec] = useState(0);
  const started = useRef(0);
  const [prep, setPrep] = useState<boolean | null>(null);   // null = still reading the "skip next time" choice
  const [skipNext, setSkipNext] = useState(false);
  useEffect(() => {
    let live = true;
    AsyncStorage.getItem(TIPS_KEY).catch(() => null).then((off) => { if (live) setPrep(off !== "1"); });
    return () => { live = false; };
  }, []);

  // S15P31E109-873: the preview on 촬영 준비 is the camera itself. One CameraView at a time (Android gives the camera to one view): the preview
  // camera is mounted only while previewCameraOn says so, it comes down before 녹화 시작 mounts the recording camera (handOffCamera), and it is
  // off whenever this screen is not on top or the app is in the background.
  const focused = useIsFocused();
  const win = useWindowDimensions();
  const [starting, setStarting] = useState(false);   // 녹화 시작 was pressed: the preview camera is down, the recording camera follows
  const startingRef = useRef(false);
  const [previewReady, setPreviewReady] = useState(false);
  const [previewFailed, setPreviewFailed] = useState(false);
  const [previewTry, setPreviewTry] = useState(0);   // a new number mounts a fresh preview camera (after 다시 켜기)
  const previewOn = previewCameraOn({ prep: prep === true, granted: !!camPerm?.granted, focused, appActive, starting }) && !previewFailed;
  useEffect(() => { if (!previewOn) setPreviewReady(false); }, [previewOn]);
  // coming back to the front (another app used the camera meanwhile) is a new try for a preview that failed to start
  useEffect(() => { if (focused && appActive) setPreviewFailed(false); }, [focused, appActive]);
  const retryPreview = () => { setPreviewFailed(false); setPreviewTry((n) => n + 1); };
  // 휴대폰 고정 (0.4.17): the accelerometer while 촬영 준비 is on top. null = no sensor on this phone (the row is not drawn)
  const [steady, setSteady] = useState<Steady | null>("measuring");
  useEffect(() => {
    if (Platform.OS === "web" || prep !== true || !focused || !appActive) return;
    let live = true, samples: Accel[] = [];
    let sub: { remove: () => void } | null = null;
    Accelerometer.isAvailableAsync().then((ok) => {
      if (!live) return;
      if (!ok) { setSteady(null); return; }
      setSteady("measuring");
      Accelerometer.setUpdateInterval(STEADY_INTERVAL_MS);
      sub = Accelerometer.addListener((a) => {
        samples = pushSample(samples, a);
        const now = steadiness(samples);
        setSteady((was) => (was === now ? was : now));
      });
    }, () => { if (live) setSteady(null); });
    return () => { live = false; sub?.remove(); };
  }, [prep, focused, appActive]);
  // the first time, this screen asks for the camera itself because the preview needs it; a refusal leaves the picture and a 카메라 켜기 button
  const askedOnce = useRef(false);
  useEffect(() => {
    if (Platform.OS === "web" || prep !== true || askedOnce.current || !camPerm) return;
    if (camPerm.granted || camPerm.status !== PermissionStatus.UNDETERMINED || !camPerm.canAskAgain) return;
    askedOnce.current = true;
    void enableCamera();
  }, [prep, camPerm]); // eslint-disable-line react-hooks/exhaustive-deps
  async function ready() {
    if (blocksNewVideo(splitJobs.get())) { toast(INPUT_BUSY); return; }
    if (startingRef.current) return;
    startingRef.current = true;
    await handOffCamera({
      previewWasOn: previewOn,
      stopPreview: () => setStarting(true),
      startRecording: async () => {
        if (skipNext) await AsyncStorage.setItem(TIPS_KEY, "1").catch(() => {});
        setPrep(false);
      },
    }).catch(() => setPrep(false));
  }

  // 흔들림 경고 (S15P31E109-322): a sudden change in acceleration while recording means the phone was bumped or picked up
  const [shaken, setShaken] = useState(false);
  useEffect(() => {
    if (!rec) return;
    let last: { x: number; y: number; z: number } | null = null, hide: ReturnType<typeof setTimeout> | undefined;
    Accelerometer.setUpdateInterval(200);
    const sub = Accelerometer.addListener((a) => {
      if (last && Math.abs(a.x - last.x) + Math.abs(a.y - last.y) + Math.abs(a.z - last.z) > 0.6) {
        setShaken(true); clearTimeout(hide); hide = setTimeout(() => setShaken(false), 4000);
      }
      last = a;
    });
    return () => { sub.remove(); clearTimeout(hide); setShaken(false); };
  }, [rec]);

  useEffect(() => {
    if (!rec) return;
    const t = setInterval(() => setSec(Math.floor((Date.now() - started.current) / 1000)), 500);
    return () => clearInterval(t);
  }, [rec]);

  async function start() {
    // 기존 단계 유지 opens that draft's review in place of this camera screen (S15P31E109-760)
    if (!cam.current || !(await confirmReplaceDraft({ replaceScreen: true }))) return;
    if (!micPerm?.granted && micPerm?.canAskAgain !== false) await askMic().catch(() => null);
    if (!cam.current) return;
    setRec(true); setSec(0); started.current = Date.now();
    const r = await cam.current.recordAsync({ codec: "avc1" }).catch(() => undefined);
    setRec(false);
    if (!r?.uri) return;
    setDraft(null, r.uri);
    // 0.4.17: no place is chosen any more, so none goes along (analyze.tsx and the record treat a missing spot as "not said", like records before -873)
    router.replace({ pathname: "/analyze", params: { ms: String((Date.now() - started.current)), mime: "video/mp4" } });
  }
  const stop = () => cam.current?.stopRecording();
  // S15P31E109-760: the back key used to pop this screen under a running recording; it asks first, and "촬영 끝내기" ends the recording
  // the same way the shutter does (the video goes on to be split)
  const [endSheet, askEnd] = useConfirmSheet();
  const confirmEnd = () => void askEnd({ title: "촬영을 끝낼까요?", body: "끝내면 찍은 영상으로 단계 나누기를 이어서 해요.", confirm: "촬영 끝내기", cancel: "계속 촬영", icon: "videocam-outline", tone: "brand" }).then((yes) => { if (yes) stop(); });
  useBackHandler(() => {
    if (backOnCapture({ recording: rec }) === "leave") return false;
    confirmEnd();
    return true;
  });

  if (Platform.OS === "web") {
    return (
      <SafeAreaView style={[st.dark, { padding: 24, gap: 14, justifyContent: "center" }]}>
        <Icon name="videocam-off-outline" size={40} color="#fff" />
        {/* -378 (proposal A): say what can be done here first; one filled button, and "닫기" as plain text */}
        <Text style={st.big}>{"카메라 녹화는\n휴대폰 앱에서 할 수 있어요"}</Text>
        <Text style={[st.muted, { textAlign: "left" }]}>{"여기서는 찍어 둔 영상을 골라\n바로 단계를 나눌 수 있어요."}</Text>
        <Button title="찍어 둔 영상 고르기" icon="images-outline" onPress={pick} />
        <Pressable onPress={() => goBack(router)} accessibilityRole="button" style={({ pressed }) => [{ height: 44, alignItems: "center", justifyContent: "center" }, pressed && s.pressed]}>
          <Text style={{ color: "rgba(255,255,255,.85)", fontSize: 15, fontWeight: "600" }}>닫기</Text>
        </Pressable>
      </SafeAreaView>
    );
  }
  if (prep === null) return <View style={st.dark} />;
  if (prep) {
    const needsPermission = !!camPerm && !camPerm.granted;   // null while the answer is still being read: no button yet
    const blocked = !!camPerm && !camPerm.canAskAgain;
    return (
      <SafeAreaView style={s.screen}>
        <View style={[s.page, { flex: 1, paddingTop: 12, paddingBottom: 20 }]}>
          {/* S15P31E109-906 (team QA 11/17): the "약 1분" that stood at the right of this bar confused people (a minute of what?), so it is gone */}
          <BackBar title="촬영 준비" onBack={() => goBack(router)} />
          {/* a small phone screen is tight: the middle scrolls, and the skip choice and 녹화 시작 stay at the bottom */}
          {/* 0.4.18 (0.4.17 폰 QA: 커버 화면에서 아래 안내가 한 줄만 보였다): 카메라가 남는 높이만 쓴다(flex, 180~440). 커버 화면 높이에서도 제목·카메라·
              휴대폰 고정·안내가 스크롤 없이 다 보이고, 글자를 아주 크게 키운 경우에만 스크롤된다 */}
          <ScrollView style={{ flex: 1 }} contentContainerStyle={{ flexGrow: 1, gap: 12, paddingBottom: 6 }} showsVerticalScrollIndicator={false}>
            <Text style={s.title}>손과 냄비가 보이게 세워 주세요</Text>
            {/* 미리 보기 (S15P31E109-873): the camera's own picture, large. Without the camera (not allowed yet, or it did not start) a plain dark box says why */}
            <View style={[st.cam, st.camFlex]} accessible accessibilityLabel={previewOn ? "지금 카메라에 보이는 화면" : "카메라 미리 보기 자리"}>
              {previewOn ? (
                <CameraView key={previewTry} style={StyleSheet.absoluteFill} facing="back" mode="video" videoQuality="720p" mute
                  onCameraReady={() => setPreviewReady(true)} onMountError={() => setPreviewFailed(true)} />
              ) : (
                <View style={st.finderFill}><Icon name="restaurant-outline" size={34} color="rgba(255,255,255,.8)" /></View>
              )}
              {previewOn && !previewReady ? <View pointerEvents="none" style={st.finderFill}><Text style={st.finderNote}>카메라 켜는 중…</Text></View> : null}
              {previewOn && previewReady ? <View pointerEvents="none" style={st.live}><View style={st.liveDot} /><Text style={st.liveText}>실시간</Text></View> : null}
              <View pointerEvents="none" style={st.camPill}><Text style={st.camPillText}>위에서든 옆에서든 괜찮아요</Text></View>
            </View>
            {needsPermission ? (
              <View style={{ gap: 8 }}>
                <Text style={s.body}>{blocked ? "카메라가 꺼져 있어요. 설정에서 켜 주세요." : "카메라를 켜면 여기에 실제 화면이 보여요."}</Text>
                {permissionMessage ? <Text accessibilityRole="alert" style={[s.body, { color: C.brandInk }]}>{permissionMessage}</Text> : null}
                <Button title={permissionBusy ? "확인하는 중…" : blocked ? "설정에서 카메라 켜기" : "카메라 켜기"} icon="camera-outline" kind="ghost" small onPress={enableCamera} disabled={permissionBusy} style={{ alignSelf: "flex-start" }} />
              </View>
            ) : previewFailed ? (
              <View style={{ gap: 8 }}>
                <Text style={[s.body, { color: C.brandInk }]}>카메라가 켜지지 않았어요. 다른 앱이 카메라를 쓰고 있는지 확인해 주세요.</Text>
                <Button title="다시 켜기" icon="refresh" kind="ghost" small onPress={retryPreview} style={{ alignSelf: "flex-start" }} />
              </View>
            ) : null}
            {/* 휴대폰 고정: what the accelerometer measured over the last 2 seconds (lib/steady.ts); no row on a phone without the sensor */}
            {steady ? (
              <View style={st.steady} accessibilityLiveRegion="polite" accessibilityLabel={`휴대폰 고정, ${STEADY_TEXT[steady]}`}>
                <Icon name={steady === "still" ? "checkmark-circle" : steady === "moving" ? "alert-circle-outline" : "ellipsis-horizontal-circle-outline"} size={22}
                  color={steady === "still" ? C.green : steady === "moving" ? C.brand : C.ink3} />
                <Text style={st.steadyLabel}>휴대폰 고정</Text>
                <Text style={[st.steadyText, steady === "moving" && { color: C.brandInk }]} numberOfLines={2}>{STEADY_TEXT[steady]}</Text>
              </View>
            ) : null}
            <Text style={s.small}>끝날 때까지 휴대폰을 그대로 두면 단계가 정확해져요. 찍은 영상은 우선 휴대폰에 저장되고, 자동으로 단계를 나누면 일부 장면을 서버로 보내요.</Text>
          </ScrollView>
          {/* -378 (proposal A): the skip option sits right above the button it changes; no rule line over the bottom area */}
          <Pressable onPress={() => setSkipNext(!skipNext)} style={({ pressed }) => [s.row, { alignSelf: "center" }, pressed && s.pressed]} accessibilityRole="checkbox" accessibilityState={{ checked: skipNext }}>
            <Icon name={skipNext ? "checkbox" : "square-outline"} size={18} color={skipNext ? C.brand : C.ink3} /><Text style={s.small}>다음부터 이 안내 건너뛰기</Text>
          </Pressable>
          <Button title="녹화 시작" icon="ellipse" onPress={ready} disabled={starting} />
        </View>
      </SafeAreaView>
    );
  }
  // the camera first; the microphone is asked when 찍기 starts (-950: recordings carry sound, wireframe 02b had them silent)
  if (!camPerm?.granted) {
    return (
      <SafeAreaView style={s.screen}>
        <ScrollView contentContainerStyle={[s.page, { flexGrow: 1, justifyContent: "center", alignItems: "center", gap: 14 }]}>
          <Chef size={120} ground />
          <Text style={[s.title, { textAlign: "center", alignSelf: "stretch" }]}>요리를 찍으려면{"\n"}카메라가 필요해요</Text>
          <Text style={[s.body, { textAlign: "center", alignSelf: "stretch" }]}>{camPerm && !camPerm.canAskAgain ? "휴대폰 설정에서 카메라를 허용해 주세요." : "휴대폰을 세워 두고 요리하는 모습을 찍어요.\n다음 화면에서 허용을 눌러 주세요."}</Text>
          <View style={[s.card, { alignSelf: "stretch" }]}>
            {["요리하는 동안만 카메라를 켜요", "소리도 함께 찍혀요", "촬영한 영상은 우선 휴대폰에 저장돼요", "자동 단계 나누기에는 일부 장면을 서버로 보내요"].map((t) => (
              <View key={t} style={s.row}><Icon name="checkmark-circle" size={18} color={C.green} /><Text style={[s.body, { flex: 1 }]}>{t}</Text></View>
            ))}
          </View>
          {camPerm && !camPerm.canAskAgain ? <Text style={[s.small, { textAlign: "center" }]}>카메라 권한이 꺼져 있어요. 설정 › 앱 › 쿠킹테이블 › 권한에서 켜 주세요.</Text> : null}
          {permissionMessage ? <Text accessibilityRole="alert" style={[s.body, { textAlign: "center", color: C.brand }]}>{permissionMessage}</Text> : null}
          <Button title={permissionBusy ? "확인하는 중…" : camPerm && !camPerm.canAskAgain ? "설정에서 카메라 켜기" : "카메라 켜기"} icon="camera-outline" onPress={enableCamera} disabled={!camPerm || permissionBusy} style={{ alignSelf: "stretch" }} />
          <Button title="찍어 둔 영상으로 하기" kind="ghost" onPress={pick} style={{ alignSelf: "stretch" }} />
        </ScrollView>
      </SafeAreaView>
    );
  }
  return (
    <View style={st.dark}>
      <CameraView ref={cam} style={StyleSheet.absoluteFill} facing="back" mode="video" videoQuality="720p" mute={!micPerm?.granted} />
      {endSheet}
      {/* 0.4.17: no dotted frame over the camera any more (장효준 11-22) */}
      <SafeAreaView style={st.overlay}>
        <View style={st.top}>
          {/* S15P31E109-883 (QA 11/16: it opened 단계 나누기 without being asked): while recording, 닫기 asks the same question as the back key; it used to stop the recording and go on to the analysis */}
          <Pressable onPress={() => (rec ? confirmEnd() : goBack(router))} style={({ pressed }) => [st.round, pressed && s.pressedCard]} accessibilityLabel="닫기"><Icon name="close" color="#fff" /></Pressable>
          <View style={[st.pill, rec && { backgroundColor: C.brand }]}><Text style={st.pillText}>{rec ? `● 녹화 중 ${mmss(sec)}` : "손과 냄비가 보이게"}</Text></View>
          <View style={{ width: 44 }} />
        </View>
        {shaken ? (
          <View style={st.warn}>
            <Chef mood="oops" size={40} />
            <View style={{ flex: 1 }}><Text style={{ fontWeight: "700", color: C.ink }}>앗, 휴대폰이 흔들렸어요</Text><Text style={s.small}>거치대나 벽에 기대 두면 더 정확해요</Text></View>
          </View>
        ) : null}
        <View style={st.bottom}>
          <Text style={st.muted}>{rec ? "요리가 끝나면 버튼을 눌러 주세요." : "불 켜기 전부터 찍어 주세요."}</Text>
          {/* 720p uses roughly 60MB a minute; warn once a recording gets long */}
          {rec && sec >= 600 ? <Text style={[st.muted, { color: "#ffd166" }]}>{Math.floor(sec / 60)}분째 촬영 중 · 약 {Math.round((sec / 60) * 60)}MB 사용 중이에요. 저장 공간을 확인해 주세요.</Text> : null}
          <Pressable onPress={rec ? stop : start} style={({ pressed }) => [st.shutter, pressed && s.pressedCard]} accessibilityLabel={rec ? "녹화 끝내기" : "녹화 시작"}>
            <View style={rec ? st.stopIn : st.recIn} />
          </Pressable>
        </View>
      </SafeAreaView>
    </View>
  );
}

const st = StyleSheet.create({
  cam: { borderRadius: 18, overflow: "hidden", backgroundColor: "#1a110b" },
  camFlex: { flexGrow: 1, flexShrink: 1, minHeight: 180, maxHeight: 440 },
  camPill: { position: "absolute", left: 0, right: 0, bottom: 12, alignItems: "center" },
  camPillText: { color: "#fff", fontSize: 13, fontWeight: "700", backgroundColor: "rgba(0,0,0,.55)", borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6, overflow: "hidden" },
  steady: { flexDirection: "row", alignItems: "center", gap: 8, minHeight: 48 },
  steadyLabel: { fontSize: 16, fontWeight: "700", color: C.ink },
  steadyText: { flex: 1, fontSize: 14, color: C.ink2, textAlign: "right" },
  finderFill: { position: "absolute", left: 0, right: 0, top: 0, bottom: 0, alignItems: "center", justifyContent: "center" },
  finderNote: { color: "rgba(255,255,255,.75)", fontSize: 11, fontWeight: "600", textAlign: "center", paddingHorizontal: 6 },
  live: { position: "absolute", top: 6, left: 6, flexDirection: "row", alignItems: "center", gap: 4, height: 18, paddingHorizontal: 6, borderRadius: 9, backgroundColor: "rgba(0,0,0,.55)" },
  liveDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: "#4ade80" },
  liveText: { color: "#fff", fontSize: 10, fontWeight: "700" },
  warn: { position: "absolute", top: 70, left: 14, right: 14, flexDirection: "row", alignItems: "center", gap: 10, backgroundColor: "rgba(255,255,255,.95)", borderRadius: 16, padding: 10 },
  dark: { flex: 1, backgroundColor: "#111" },
  big: { color: "#fff", fontSize: 22, fontWeight: "700" },
  muted: { color: "rgba(255,255,255,.75)", fontSize: 14, lineHeight: 20, textAlign: "center" },
  overlay: { flex: 1, justifyContent: "space-between" },
  top: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: 14 },
  round: { width: 44, height: 44, borderRadius: 22, backgroundColor: "rgba(0,0,0,.45)", alignItems: "center", justifyContent: "center" },
  pill: { paddingHorizontal: 14, height: 34, borderRadius: 17, backgroundColor: "rgba(0,0,0,.5)", justifyContent: "center" },
  pillText: { color: "#fff", fontWeight: "700", fontSize: 13 },
  bottom: { alignItems: "center", gap: 18, paddingBottom: 30, paddingHorizontal: 24 },
  shutter: { width: 78, height: 78, borderRadius: 39, borderWidth: 4, borderColor: "#fff", alignItems: "center", justifyContent: "center" },
  recIn: { width: 60, height: 60, borderRadius: 30, backgroundColor: C.brand },
  stopIn: { width: 30, height: 30, borderRadius: 6, backgroundColor: C.brand },
});
