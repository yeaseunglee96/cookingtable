// 앱 안에서 내 목소리 녹음 (S15P31E109-890): 마이크 허용 → 1초 조용히(주변 소음 재기) → 읽기 → 다시 듣기 → 쓸지 고르기.
// 마이크는 [앱에서 녹음하기]를 누른 때만 쓴다(촬영은 그대로 소리 없이). 녹음은 휴대폰 캐시에만 있고, 부모 화면이 "이걸로 등록"을 눌러
// 올릴 때까지 밖으로 나가지 않는다. 쓰지 않게 된 녹음 파일(다시 녹음·취소·화면 나가기·등록 뒤)은 바로 지운다.
// 순서와 정리는 lib/voicesession.ts(상태 기계), 시간 규칙·소리 크기 판단은 lib/voicerec.ts 에 있고 tests/myvoice.test.ts 가 시험한다.
// 여기는 expo-audio 를 상태 기계에 이어 주고 상태를 그리기만 한다.
import { RecordingPresets, getRecordingPermissionsAsync, requestRecordingPermissionsAsync, setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus, useAudioRecorder, type AudioRecorder } from "expo-audio";
import { File } from "expo-file-system";
import { useEffect, useRef, useState } from "react";
import { AppState, Linking, Platform, Text, View } from "react-native";
import type { PickedAudio } from "../lib/myvoice";
import { C, FONT, s } from "../lib/theme";
import { CALIBRATION_MS, canStop, clock, lengthHint, levelFraction, levelTone, NOISY_TITLE, phaseAt, readSeconds, readingHint, type Meter } from "../lib/voicerec";
import { VoiceSession, type Ports, type SessionState } from "../lib/voicesession";
import { Button } from "./ui";

// 한 사람의 목소리라 한 줄(모노). 44.1kHz AAC m4a: 서버가 ffmpeg 로 읽어 32kHz 로 바꾼다.
const REC_OPTIONS = { ...RecordingPresets.HIGH_QUALITY, numberOfChannels: 1, sampleRate: 44100, isMeteringEnabled: true };
const METER: Meter = Platform.OS === "ios" ? "average" : "peak";
const INITIAL: SessionState = { step: "idle", ms: 0, db: null, ambient: "unknown", result: null, accepted: false, message: "", canAskAgain: true };

/** 상태 기계가 쓰는 기기 기능을 expo-audio 와 expo-file-system 으로 채운다 */
function devicePorts(recorder: AudioRecorder): Ports {
  return {
    permission: { get: getRecordingPermissionsAsync, request: requestRecordingPermissionsAsync },
    audioMode: (recording) => setAudioModeAsync({ allowsRecording: recording, playsInSilentMode: true }),
    recorder: { prepare: () => recorder.prepareToRecordAsync(), record: (seconds) => recorder.record({ forDuration: seconds }), stop: () => recorder.stop(), status: () => recorder.getStatus(), uri: () => recorder.uri },
    deleteFile: (uri) => { new File(uri).delete(); },
    fileSize: (uri) => new File(uri).size ?? null,
    now: () => Date.now(),
    every: (ms, fn) => { const h = setInterval(fn, ms); return () => clearInterval(h); },
    meter: METER,
  };
}

/** 방금 녹음한 소리를 다시 듣는 버튼. 보일 때만 플레이어를 만들고, 사라지면 저절로 놓는다. */
function Playback({ uri }: { uri: string }) {
  const player = useAudioPlayer({ uri });
  const status = useAudioPlayerStatus(player);
  const toggle = () => {
    if (status.playing) { player.pause(); return; }
    if (status.didJustFinish || (status.duration > 0 && status.currentTime >= status.duration - 0.1)) void player.seekTo(0);
    player.play();
  };
  return <Button title={status.playing ? "멈추기" : "다시 듣기"} icon={status.playing ? "pause" : "play"} kind="ghost" onPress={toggle} disabled={!status.isLoaded} />;
}

export function VoiceRecorder({ disabled, shortPrompt, onReady, onBusy }: {
  disabled?: boolean;
  shortPrompt?: boolean;                               // 읽을 문장이 짧을 때(종이 안내문 정책) 두 번 읽도록 안내
  onReady: (audio: PickedAudio | null) => void;        // 등록해도 되는 녹음이 생겼을 때(null: 없어졌거나 아직 아니다)
  onBusy?: (busy: boolean) => void;                    // 마이크를 묻거나 녹음 중일 때 true: 부모가 다른 버튼을 잠근다
}) {
  const recorder = useAudioRecorder(REC_OPTIONS);
  const [v, setV] = useState<SessionState>(INITIAL);
  const session = useRef<VoiceSession | null>(null);
  const readyCb = useRef(onReady); readyCb.current = onReady;
  const busyCb = useRef(onBusy); busyCb.current = onBusy;
  const awaitingSettings = useRef(false);

  // 화면에 나오면 상태 기계를 만들고, 나가면(개발 모드는 한 번 지웠다 다시 켠다) 멈춰서 녹음 파일을 지운다
  useEffect(() => {
    const created = new VoiceSession(devicePorts(recorder), { onState: setV, onReady: (a) => readyCb.current(a), onBusy: (b) => busyCb.current?.(b) });
    session.current = created;
    return () => { created.dispose(); if (session.current === created) session.current = null; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // 앱이 뒤로 가면(전화·홈 버튼) 녹음을 버린다. 설정에서 돌아오면 마이크 허용을 다시 확인한다.
  useEffect(() => {
    const sub = AppState.addEventListener("change", (state) => {
      if (state !== "active") { void session.current?.appLeft(); return; }
      if (awaitingSettings.current) { awaitingSettings.current = false; void session.current?.settingsReturned(); }
    });
    return () => sub.remove();
  }, []);

  const start = () => { void session.current?.start(!!disabled); };
  async function openSettings() {
    awaitingSettings.current = true;
    try { await Linking.openSettings(); } catch { awaitingSettings.current = false; setV((x) => ({ ...x, message: "설정을 열지 못했어요. 휴대폰 설정에서 마이크를 허용해 주세요." })); }
  }

  const { step, ms, db, ambient, result, accepted, message, canAskAgain } = v;
  const reading = phaseAt(ms) === "reading";
  const tone = levelTone(db, METER);
  const barColor = tone === "clip" ? C.brand : tone === "loud" ? "#d99a00" : C.green;
  const frac = levelFraction(db);

  return (
    <View style={{ gap: 10 }}>
      {step === "idle" || step === "asking" ? (
        <>
          <Button title={step === "asking" ? "마이크 확인 중…" : "앱에서 녹음하기"} icon="mic" onPress={start} disabled={!!disabled || step === "asking"} />
          <Text style={s.small}>마이크는 녹음하는 동안만 써요. 녹음은 등록 버튼을 누르기 전에는 이 휴대폰 밖으로 나가지 않아요.</Text>
        </>
      ) : null}

      {step === "denied" ? (
        <View style={{ gap: 8 }}>
          <Text accessibilityRole="alert" style={[s.body, { color: C.brandInk }]}>
            {canAskAgain ? "마이크를 허용해야 녹음할 수 있어요." : "마이크가 꺼져 있어요. 휴대폰 설정 › 앱 › 쿠킹테이블 › 권한에서 마이크를 켜 주세요."}
          </Text>
          {message ? <Text accessibilityRole="alert" style={[s.small, { color: C.brandInk }]}>{message}</Text> : null}
          <Text style={s.small}>마이크 없이도 아래 「녹음 파일 고르기」로 올릴 수 있어요.</Text>
          <Button title={canAskAgain ? "다시 시도" : "설정 열기"} kind="ghost" onPress={canAskAgain ? start : openSettings} />
        </View>
      ) : null}

      {step === "error" ? (
        <View style={{ gap: 8 }}>
          <Text accessibilityRole="alert" style={[s.body, { color: C.brandInk }]}>{message}</Text>
          <Button title="다시 녹음하기" icon="mic" onPress={start} disabled={!!disabled} />
        </View>
      ) : null}

      {step === "recording" || step === "stopping" ? (
        <View style={{ gap: 10 }}>
          <Text accessibilityLiveRegion="polite" style={[s.h2, { color: reading ? C.brandInk : C.ink2 }]}>{reading ? "지금 읽어 주세요" : "1초만 조용히 있어 주세요"}</Text>
          <Text accessibilityLabel={`읽은 시간 ${Math.floor(readSeconds(ms))}초`} style={{ fontFamily: FONT.bold, fontSize: 40, color: C.ink, fontVariant: ["tabular-nums"] }}>{clock(Math.max(0, ms - CALIBRATION_MS))}</Text>
          <View accessibilityRole="progressbar" accessibilityLabel="소리 크기" accessibilityValue={{ min: 0, max: 100, now: Math.round(frac * 100) }}
            style={{ height: 12, borderRadius: 6, backgroundColor: C.sunk, overflow: "hidden" }}>
            <View style={{ height: 12, width: `${Math.round(frac * 100)}%`, backgroundColor: barColor }} />
          </View>
          <Text style={s.small}>{readingHint(ms)} · {lengthHint()}</Text>
          {ambient === "noisy" || ambient === "very_noisy" ? (
            <View accessibilityRole="alert" style={{ backgroundColor: C.brandSoft, borderRadius: 12, padding: 12, gap: 4 }}>
              <Text style={[s.body, { color: C.brandInk, fontFamily: FONT.bold }]}>{NOISY_TITLE}</Text>
              <Text style={s.small}>그대로 읽어도 되고, 「취소」를 눌러 조용한 곳으로 옮긴 뒤 다시 할 수도 있어요.</Text>
            </View>
          ) : null}
          <Button title="읽기 끝" icon="stop" onPress={() => { void session.current?.finish(); }} disabled={step === "stopping" || !canStop(ms)} />
          <Button title="취소" kind="ghost" onPress={() => { void session.current?.abandon(); }} disabled={step === "stopping"} />
        </View>
      ) : null}

      {step === "review" && result ? (
        <View style={{ gap: 10 }}>
          <Text style={s.body}>읽은 시간 {result.readS.toFixed(1)}초{shortPrompt && result.readS < 5 ? " · 문장이 짧으면 두 번 이어서 읽어도 좋아요" : ""}</Text>
          <Playback key={result.audio.uri} uri={result.audio.uri} />
          {result.assessment.title ? (
            <View accessibilityRole="alert" style={{ backgroundColor: result.assessment.verdict === "ok" ? C.greenSoft : C.brandSoft, borderRadius: 12, padding: 12, gap: 4 }}>
              <Text style={[s.body, { fontFamily: FONT.bold, color: result.assessment.verdict === "ok" ? C.green : C.brandInk }]}>
                {result.assessment.verdict === "ok" ? "✅ " : "⚠ "}{result.assessment.title}
              </Text>
              {result.assessment.advice ? <Text style={s.small}>{result.assessment.advice}</Text> : null}
            </View>
          ) : <Text style={s.small}>소리 크기는 확인하지 못했어요. 먼저 들어 보고 괜찮으면 등록해 주세요.</Text>}
          {result.assessment.warn && !accepted ? <Button title="그래도 사용하기" kind="ghost" onPress={() => session.current?.accept()} /> : null}
          {accepted ? <Text style={s.small}>이 녹음을 쓸게요. 아래에서 동의하고 등록해 주세요.</Text> : null}
          <Button title="다시 녹음하기" icon="mic" kind={result.assessment.blocked || (result.assessment.warn && !accepted) ? "primary" : "ghost"} onPress={() => { void session.current?.again(!!disabled); }} disabled={!!disabled} />
        </View>
      ) : null}
    </View>
  );
}

