// 요리 모드: one step at a time in large type, the step's clip looping, a step timer, the screen kept awake.
// With follow=1 (따라 찍기) the back camera records the user's own cooking in a small window; 완성 sends that
// recording through the normal analyze flow under the same dish name, giving the team several takes of one dish. Leaving while it records
// (✕ or the back key) asks 저장하고 단계 나누기 (the same as 완성) / 버리기 / 계속 찍기 (S15P31E109-891, lib/followrec.ts).
import { CameraView, useCameraPermissions } from "expo-camera";
import { useKeepAwake } from "expo-keep-awake";
import { useLocalSearchParams, useRouter } from "expo-router";
import { goBack } from "../../lib/nav";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useConfirmSheet } from "../../components/ConfirmSheet";
import { Missing } from "../../components/Missing";
import { Player } from "../../components/Player";
import { RecClock } from "../../components/RecClock";
import { StepTimer } from "../../components/StepTimer";
import { Button, Icon, toast } from "../../components/ui";
import { followed, svcConfig } from "../../lib/appsvc";
import { cookLoopNote, soundDefault } from "../../lib/soundpref";
import { useCardVideo } from "../../lib/cards";
import { afterStepEnds, runState, shouldRun, STEP_MIN_S, stepSeconds, tapped, type Wish } from "../../lib/cookflow";
import { backOnFollow } from "../../lib/backplan";
import { FOLLOW_EXIT_ASK, followedFrom, followExitPick, followParams } from "../../lib/followrec";
import { useApp } from "../../lib/state";
import { useBackHandler } from "../../lib/useBackHandler";
import { useSettled } from "../../lib/usesettled";
import { C, s } from "../../lib/theme";
import { NO_VIDEO_TITLE } from "../../lib/novideo";

// S15P31E109-910: the same style object every drawing, so the player (components/Player.tsx is memo) sees no change in it
const FILL = { aspectRatio: undefined, height: "100%" } as const;

export default function Cook() {
  // the browser may refuse or not yet grant the wake lock; leaving the screen then must not throw an uncaught
  // "has not activated yet" error (found by using 요리 모드 → 완성 on the web, 510 QA)
  useKeepAwake(undefined, { suppressDeactivateWarnings: true });
  const router = useRouter();
  const { key, follow } = useLocalSearchParams<{ key: string; follow?: string }>();
  const { cardByKey, setDraft, confirmReplaceDraft, ready } = useApp();
  // S15P31E109-910: looked up again only when the records change, not at every drawing (cardByKey builds the card of every record to find one)
  const c = useMemo(() => cardByKey(key), [cardByKey, key]);
  const { source, ready: videoReady } = useCardVideo(c);
  // S15P31E109-910: the video player and the camera are made once the screen has come in, not while it slides in (lib/settle.ts)
  const settled = useSettled();
  const [i, setI] = useState(0);
  // S15P31E109-910: the person's own say, stop or go (a tap on the video or the screen, the timer button, the end of the last step). Until they say anything the
  // steps run by themselves once the screen has come in (and, in 따라 찍기, the camera records): lib/cookflow.ts
  const [wish, setWish] = useState<Wish>(null);
  const [sound, setSound] = useState(soundDefault("cook"));   // S15P31E109-897: the video's sound, told by the Player (the loop pill below says so)
  const step = c?.steps[i];
  const count = c?.steps.length ?? 0;
  const total = step ? stepSeconds(step.start, step.end) : STEP_MIN_S;
  // the same object while the step is the same: the player is not asked to look at a new range at every drawing
  const range = useMemo(() => (step ? { start: step.start, end: step.end } : undefined), [step?.start, step?.end]); // eslint-disable-line react-hooks/exhaustive-deps

  // 따라 찍기: record in the background window; keep=false on exit throws the recording away
  const following = follow === "1" && Platform.OS !== "web";
  const cam = useRef<CameraView>(null);
  // S15P31E109-910: only 따라 찍기 asks the phone about the camera (a plain 단계별 보기 asked at every opening and never used the answer)
  const [camPerm, askCam] = useCameraPermissions({ get: following });
  const [recording, setRecording] = useState(false);
  const rec = useRef<{ promise: Promise<{ uri: string } | undefined> | null; started: number }>({ promise: null, started: 0 });
  const [sheet, , choose] = useConfirmSheet();
  useEffect(() => { if (following) askCam(); }, [following]); // eslint-disable-line react-hooks/exhaustive-deps
  // S15P31E109-910: does it run now. The timer and the video go together: the video plays exactly while this is true (-884)
  const flow = { settled, following, recording, cameraDenied: following && camPerm?.status === "denied", wish };
  const running = shouldRun(flow);
  const run = runState(flow);
  const toggle = () => setWish(tapped(running));   // a tap on the video or the screen, and the timer button
  function startFollow() {
    if (!cam.current || rec.current.promise) return;
    rec.current = { promise: cam.current.recordAsync({ codec: "avc1" }).catch(() => undefined), started: Date.now() };
    setRecording(true);
  }
  async function stopFollow(keep: boolean) {
    const p = rec.current.promise;
    if (!p) return null;
    cam.current?.stopRecording();
    const r = await p;
    rec.current.promise = null;
    setRecording(false);
    return keep && r?.uri ? { uri: r.uri, ms: Date.now() - rec.current.started } : null;
  }
  // leaving while the camera records is asked first (the close button and the back key). S15P31E109-891: it used to offer only 버리고 나가기 /
  // 계속 따라 찍기; now 저장하고 단계 나누기 (the same as 완성), 버리기 and 계속 찍기. Closing the question any other way goes on recording.
  async function exit() {
    if (rec.current.promise) {
      const pick = followExitPick(await choose(FOLLOW_EXIT_ASK));
      if (pick === "continue") return;
      if (pick === "save") return done();
    }
    await stopFollow(false); goBack(router, "/explore");
  }
  useBackHandler(() => {
    if (backOnFollow({ recording: !!rec.current.promise }) === "leave") return false;
    void exit();
    return true;
  });
  async function done() {
    // steps are being checked already: keep them (the recording is dropped, their review opens) or start over with the recording. Closing the
    // sheet changes nothing and the recording goes on. It used to return here with the recording still running and no word said.
    if (rec.current.promise && !(await confirmReplaceDraft({
      replaceScreen: true,
      ask: { title: "작성 중인 단계가 있어요", body: "따라 찍은 영상으로 새로 시작하면 지금 작성 중인 단계가 지워져요. 단계를 지키려면 따라 찍은 영상은 저장하지 않아요.", confirm: "새 영상으로 시작", cancel: "단계 지키고 영상 버리기" },
      onKeep: async () => { await stopFollow(false); toast("따라 찍은 영상은 저장하지 않았어요", { sub: "작성 중인 단계를 먼저 확인해 주세요." }); },
    }))) return;
    const wasRecording = !!rec.current.promise;
    const r = await stopFollow(true);
    if (!r || !c) {
      // the person asked to keep a recording that has no file (the camera failed): say so instead of leaving without a word
      if (!r && wasRecording) toast("따라 찍은 영상을 저장하지 못했어요", { sub: "카메라가 영상을 만들지 못했어요. 다시 찍어 주세요.", tone: "error" });
      return goBack(router, "/explore");
    }
    // count me as someone who followed this card (team service only; ignored when not connected)
    svcConfig().then((cfg) => { if (cfg.enabled) return followed(c.key); }).catch(() => {});
    setDraft(null, r.uri);
    // S15P31E109-891: the record made from this take remembers the card it followed (on this phone only): "따라 한 요리 · <원본 요리 이름>"
    router.replace({ pathname: "/analyze", params: { ms: String(r.ms), mime: "video/mp4", dish: c.dish, ...followParams(followedFrom(c)) } });
  }

  // S15P31E109-910: the seconds are counted inside StepTimer (one per step, from how long that step took in the original video), so this screen is drawn again
  // only when something here changes. It is told once, when a step's time is up: the phone buzzes, and the next step begins while the run goes on. The last
  // step stops, and the person decides (a tap plays it again, 완성 finishes). Before, every step began stopped, and the end of its time stopped it again.
  const stepEnded = useCallback(() => {
    // S15P31E109-938 (QA 4회차 w7: 필요 없다): no buzz when a step ends any more
    const next = afterStepEnds(i, count);
    setI(next.step);
    if (next.stop) setWish("stop");
  }, [i, count]);
  if (!c || !step) return ready ? <Missing /> : null;
  const last = i === c.steps.length - 1;

  return (
    <SafeAreaView style={st.screen}>
      {sheet}
      <View style={st.top}>
        <Pressable onPress={exit} style={({ pressed }) => [st.round, pressed && s.pressedCard]} accessibilityLabel="단계별 보기 끝내기"><Icon name="close" color="#fff" /></Pressable>
        {/* S15P31E109-938 (장효준 11/17): "화면이 꺼지지 않아요"·"화면 켜짐" 표시는 뺀다. 화면은 지금처럼 켜 둔다 */}
        <View style={{ flex: 1 }}><Text style={st.dish}>{c.dish}</Text></View>
        {recording ? <RecClock since={rec.current.started} /> : null}
      </View>
      <View style={st.dots}>{c.steps.map((_, j) => <View key={j} style={[st.dot, j <= i && { backgroundColor: j === i ? C.brand : "#8a3a35" }]} />)}</View>
      {/* S15P31E109-910: a tap anywhere on the video or the step text stops the steps, and another tap goes on (the phone stands on the counter and the hands are
          busy). The buttons keep their own presses (the sound button on the video, the timer, 이전/다음 단계); not a group for a screen reader, which has the timer button */}
      <Pressable style={st.tap} onPress={toggle} accessible={false}>
        <View style={st.media}>
          {source ? <Player source={source} controls={false} hold={!settled} playing={running} soundContext="cook" onSoundChange={setSound} range={range} style={FILL} />
            : videoReady ? <View style={st.noclip}><Icon name="restaurant-outline" size={32} color="#888" /><Text style={{ color: "#999" }}>{c.recId ? NO_VIDEO_TITLE : "예시 카드라 영상이 없어요"}</Text></View> : null}
          {source && cookLoopNote(run, sound) ? <View pointerEvents="none" style={st.loopRow}><View style={st.loop}><Icon name={run === "running" ? "play-forward" : run === "stopped" ? "pause" : "time-outline"} size={13} color="#fff" /><Text style={st.loopText}>{cookLoopNote(run, sound)}</Text></View></View> : null}
          {source && run === "stopped" ? <View pointerEvents="none" style={st.pauseMark}><View style={st.pauseDot}><Icon name="play" size={34} color="#fff" /></View></View> : null}
          {following && camPerm?.granted && settled ? (
            <View style={st.pip}>
              <CameraView ref={cam} style={StyleSheet.absoluteFill} facing="back" mode="video" videoQuality="720p" mute onCameraReady={startFollow} />
              <Text style={st.pipLabel}>{recording ? "● 내 요리 녹화 중" : "카메라 준비 중"}</Text>
            </View>
          ) : null}
        </View>
        <Text style={st.stepNo}>{i + 1}단계 / {c.steps.length}</Text>
        <Text style={st.step}>{step.label}</Text>
        <StepTimer key={i} total={total} running={running} onToggle={toggle} onEnd={stepEnded} />
        {/* -420 (wireframe v5 16): the next step in one line, so the cook can get ready for it */}
        {!last ? <Text style={st.next} numberOfLines={1}>다음 · {i + 2}단계 {c.steps[i + 1].label}</Text> : null}
      </Pressable>
      <View style={st.nav}>
        <Button title="이전" kind="dark" icon="chevron-back" disabled={i === 0} onPress={() => setI(i - 1)} style={{ flex: 1 }} />
        <Button title={last ? (following ? "완성 · 내 영상 정리" : "완성") : "다음 단계"} onPress={() => (last ? (following ? done() : goBack(router, "/explore")) : setI(i + 1))} style={{ flex: 1 }} />
      </View>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  // S15P31E109-910: the pill is longer now ("알아서 다음 단계로 넘어가요 · 화면을 누르면 멈춰요"): its row stops short of the sound button in the corner (8 + 44 + 10),
  // and the pill takes as much of it as its words need, then goes on to a second line
  loopRow: { position: "absolute", left: 10, right: 62, top: 10, flexDirection: "row" },
  loop: { flexShrink: 1, flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: "rgba(0,0,0,0.55)", borderRadius: 16, paddingHorizontal: 10, paddingVertical: 5 },
  loopText: { flexShrink: 1, color: "#fff", fontSize: 12, fontWeight: "700" },
  // the stopped video says so in its middle too (the way to go on is a tap anywhere). Both overlays let touches through (pointerEvents none): the pause mark covers
  // the whole video, and the sound button in its corner must still be pressable while it is stopped
  pauseMark: { position: "absolute", left: 0, right: 0, top: 0, bottom: 0, alignItems: "center", justifyContent: "center" },
  pauseDot: { width: 64, height: 64, borderRadius: 32, backgroundColor: "rgba(0,0,0,0.55)", alignItems: "center", justifyContent: "center" },
  tap: { flex: 1, gap: 14 },
  screen: { flex: 1, backgroundColor: "#16120f", paddingHorizontal: 18, gap: 14 },
  top: { flexDirection: "row", alignItems: "center", gap: 12, paddingTop: 8 },
  round: { width: 44, height: 44, borderRadius: 22, backgroundColor: "#2a2420", alignItems: "center", justifyContent: "center" },
  dish: { color: "#fff", fontWeight: "700", fontSize: 16 },
  count: { color: "#a39a92", fontSize: 12 },
  stepNo: { color: "#f08a4b", fontSize: 14, fontWeight: "700", marginTop: 12 },
  awake: { flexDirection: "row", gap: 4, alignItems: "center", backgroundColor: "#173826", paddingHorizontal: 10, height: 30, borderRadius: 15 },
  dots: { flexDirection: "row", gap: 4 },
  dot: { flex: 1, height: 4, borderRadius: 2, backgroundColor: "#3a332e" },
  media: { height: 230, borderRadius: 16, overflow: "hidden", backgroundColor: "#000" },
  noclip: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
  pip: { position: "absolute", right: 8, bottom: 8, width: 96, height: 128, borderRadius: 10, overflow: "hidden", borderWidth: 2, borderColor: C.brand, backgroundColor: "#000" },
  pipLabel: { position: "absolute", left: 4, right: 4, bottom: 4, color: "#fff", fontSize: 11, fontWeight: "700", textAlign: "center", backgroundColor: "rgba(0,0,0,.55)", borderRadius: 4 },
  step: { color: "#fff", fontSize: 28, fontWeight: "700", lineHeight: 36 },
  nav: { flexDirection: "row", gap: 10, marginTop: "auto", paddingBottom: 12 },
  next: { color: "rgba(255,255,255,0.7)", fontSize: 14, textAlign: "center", paddingHorizontal: 20 },
});
