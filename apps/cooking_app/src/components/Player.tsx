// One video view used by result / watch / cook. `range` loops a step; `seekTo` jumps when it changes (the same time again too,
// since `n` changes).
// S15P31E109-743, a video that has played to its end: on a phone the result screen stopped answering taps on a step once the
// video had finished (05:11/05:11), and expo-video has no "ended" status to ask about. Three things keep a jump working:
//   1. `loop` (a range always loops): the video starts over instead of finishing, so there is no finished state to get stuck in;
//   2. if it did finish (playToEnd, or status "idle" which is how Android reports it), the player is woken with replay() before
//      it goes to the time;
//   3. a moment after every jump the player looks where the video really is, and a jump that did not land is redone once the
//      long way (replay(), then the time again). The check is in lib/playjump.ts (unit tested); the phone itself is not tested.
// S15P31E109-897, the sound. Every video was muted but the short made on the server (-534), so a video that has a sound never played it. Now:
//   - `muted` is for a caller that decides for itself: a preview in a feed or a list passes `muted soundButton={false}` (silent, no button); the short
//     made on the server passes muted={false}. It is where the video starts; the button still changes it unless there is none (soundButton={false}).
//   - without `muted` the person decides: the last choice kept for `soundContext` ("watch" | "review" | "cook", lib/soundpref.ts keeps it on the phone),
//     else that screen's own start (watch, review and cook start with sound; QA 11/17). With neither a video starts silent, with the button.
//   - a 🔊/🔇 button in the top-right corner (44 × 44, named 소리 끄기 / 소리 켜기) turns the sound on and off. The video's own controls (a browser's
//     volume button) are followed too. Until the kept choice is read the video is silent and the button is not drawn (the first one of a run only).
// The phone's silent switch: expo-video 58 has no option that follows it. On iOS its AudioSessionPolicy always puts the session in `.playback`
// (ios/AudioSessionPolicy.swift), which plays through the silent switch; audioMixingMode only decides how other apps' audio is treated. On Android the
// ringer mode does not touch the media volume at all (the player uses the media stream), so there the media volume decides. What is set below:
// audioMixingMode "auto" (another app's music goes on while this video is muted by the person, and stops only when the person turns
// the sound on) and staysActiveInBackground false (the video pauses when the app leaves the screen). The button and the kept choice are the person's
// control; they are not tied to the silent switch.
import { useEvent, useEventListener } from "expo";
import { useVideoPlayer, VideoView, type VideoSource } from "expo-video";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { useIsFocused } from "expo-router";
import { AppState, Image, Platform, Pressable, StyleSheet, useWindowDimensions, View, type ImageSourcePropType, type StyleProp, type ViewStyle } from "react-native";
import { playbackVideoSource, mayPlay, PLAYBACK_BUFFER } from "../lib/playerpolicy";
import { CHECK_MS, posterShown, rangeExit, seekMissed, TICK_FREE, TICK_LOOP } from "../lib/playjump";
import { soundLabel, type SoundContext } from "../lib/soundpref";
import { useSound } from "../lib/usesound";
import { Icon, toast } from "./ui";

type Props = {
  source: VideoSource; style?: StyleProp<ViewStyle>; controls?: boolean; autoPlay?: boolean;
  range?: { start: number; end: number };
  seekTo?: { t: number; n: number; play?: boolean };   // play: false = go there and stay on that frame
  onTime?: (t: number) => void;
  muted?: boolean;   // the caller decides the sound (see S15P31E109-897 above): true = starts silent, false = starts with sound (the short made on the server, -534)
  soundContext?: SoundContext;   // the screen whose last sound choice is kept; used when `muted` is not given
  soundButton?: boolean;         // the 🔊/🔇 button over the video (default true); false = none
  onSoundChange?: (on: boolean) => void;   // told whether the sound is on once that is known and at every change (요리 모드's loop pill follows it)
  loop?: boolean;    // start over at the end instead of finishing (a looped `range` does this by itself)
  // what a seek request does when it does not say (seekTo.play): pauseOnSeek stays on the frame, playOnSeek (default) plays on,
  // neither leaves the player as it is. These two came with S15P31E109-573; a request's own `play` wins over both.
  playOnSeek?: boolean;
  pauseOnSeek?: boolean;
  // S15P31E109-799: the screen can ask where the video is at this moment. onTime is told every TICK_FREE / TICK_LOOP seconds, so the last time it
  // gave can be up to half a second old; 여기서 시작·끝·나누기 on the fix view want the scene the person is looking at. Filled while the player is
  // there (a function that reads the player's own clock, NaN if it cannot), emptied when it goes. Nothing else about the player changes.
  timeRef?: { current: (() => number) | null };
  // S15P31E109-884: when given, the screen decides play/pause (요리 모드 follows its step timer). A new step or the loop turning over keeps
  // that state instead of always playing; QA 11/16: the video kept playing with the timer stopped, and the first step of 따라 찍기 did not play.
  playing?: boolean;
  // S15P31E109-903: told when the person moves the video out of the looped `range` (the video's own bar, not playback running on). Given, the player
  // leaves the video where the person put it and the screen decides (결과 확인's fix view stops looping); not given, it turns back as before (요리 모드).
  onLeaveRange?: () => void;
  // S15P31E109-910: true = only the box is drawn and the video is not made yet. Making the native player is the heavy part of opening a screen, so a screen that
  // knows when it has come in (lib/usesettled.ts) holds the video back until then; the box keeps its size, so nothing moves when the video appears.
  hold?: boolean;
  // S15P31E109-912: told when the video cannot be played (status "error": a server feed video whose signed address expired, or no internet).
  // 영상 보기 asks for a fresh address once, then shows the reason and a retry instead of a black box.
  onError?: () => void;
  // S15P31E109-938 (QA 11/17): a picture shown over the box until the video has drawn its first frame (영상 보기 passes the card's cover: the 둘러보기
  // photo, or my record's cover). Without it the box was black until the video started. Not given: nothing is drawn over the video, as before.
  poster?: ImageSourcePropType;
};

// S15P31E109-910: the wrapper every screen uses. `memo`: a screen that is drawn again with the same values (the step timer used to make the cook screen do so
// every second) does not draw the player again. Held, only the empty box stands; the player below is the one that was always here.
export const Player = memo(function Player(props: Props) {
  const { height } = useWindowDimensions();
  if (props.hold) return <View style={[st.v, { maxHeight: Math.round(height * 0.45) }, props.style]}>{props.poster ? <Image source={props.poster} style={st.fill} resizeMode="contain" accessibilityIgnoresInvertColors /> : null}</View>;
  return <PlayerBody {...props} />;
});

function PlayerBody({ source, style, controls = true, autoPlay = true, range, seekTo, onTime, muted: forcedMuted, soundContext, soundButton = true, onSoundChange, loop = false, playOnSeek = true, pauseOnSeek = false, timeRef, playing, onLeaveRange, onError, poster }: Props) {
  const { height } = useWindowDimensions();
  const focused = useIsFocused();
  const [appActive, setAppActive] = useState(() => AppState.currentState !== "background" && AppState.currentState !== "inactive");
  useEffect(() => {
    const sub = AppState.addEventListener("change", s => setAppActive(s === "active"));
    return () => sub.remove();
  }, []);
  const [nativeFullscreen, setNativeFullscreen] = useState(false);
  const visible = mayPlay(focused, appActive, true, Platform.OS === "android" && nativeFullscreen);
  const visibleRef = useRef(visible);
  visibleRef.current = visible;
  const playbackSource = useMemo(() => playbackVideoSource(source), [source]);
  const looping = loop || !!range;
  // is the sound on: the caller's `muted`, else the person's last choice for the screen, else the screen's own start. Silent until that is known.
  const sound = useSound(soundContext, forcedMuted === undefined ? undefined : !forcedMuted);
  const silent = !sound.ready || !sound.on;
  const player = useVideoPlayer(playbackSource, (p) => {
    p.muted = silent;
    p.audioMixingMode = "auto";
    p.staysActiveInBackground = false;
    p.bufferOptions = PLAYBACK_BUFFER;
    p.timeUpdateEventInterval = range ? TICK_LOOP : TICK_FREE;
    p.loop = looping;
    if (visible && (playing ?? autoPlay)) p.play();
  });
  const wrote = useRef(0);   // when this player's muted state was last set from here: the "mutedChange" that comes back from that is not the person's doing
  useEffect(() => { player.muted = silent; wrote.current = Date.now(); }, [silent]); // eslint-disable-line react-hooks/exhaustive-deps
  // the video's own controls can change the sound too (a browser's volume button): the button follows and the choice is kept as if it had been pressed.
  // An event just after our own write is that write coming back (it can arrive after a newer render, so it is not compared with the state).
  useEventListener(player, "mutedChange", ({ muted }) => {
    if (!sound.ready || Date.now() - wrote.current < ECHO_MS) return;
    if (muted === sound.on) sound.set(!muted);
  });
  useEffect(() => { player.loop = looping; }, [looping]); // eslint-disable-line react-hooks/exhaustive-deps
  // a looped step is watched more closely so it turns back at its own end
  useEffect(() => { player.timeUpdateEventInterval = range ? TICK_LOOP : TICK_FREE; }, [!!range]); // eslint-disable-line react-hooks/exhaustive-deps
  const time = useEvent(player, "timeUpdate", { currentTime: 0, currentLiveTimestamp: null, currentOffsetFromLive: null, bufferedPosition: 0 });
  // -938: has the video drawn a picture yet (the poster goes then). onFirstFrameRender says so; a clock that has moved says so too, in case that event is missed
  const [drawn, setDrawn] = useState(false);

  useEffect(() => {
    if (!timeRef) return;
    timeRef.current = () => { try { return player.currentTime; } catch { return Number.NaN; } };
    return () => { timeRef.current = null; };
  }, [player, timeRef]);

  const live = useRef({ range, onTime, playing, onSoundChange });   // the latest props for the callbacks below
  live.current = { range, onTime, playing, onSoundChange };
  const prevT = useRef(Number.NaN);   // the time of the last report (or where the player last jumped to), to tell playback from a seek (-903)
  const jumpedAt = useRef(0);         // when the player itself last moved the video (ms)
  // -884: the screen's play/pause, also when the camera beside it has just taken the video's place for a moment
  useEffect(() => {
    if (playing === undefined) return;
    try { if (playing && visibleRef.current) player.play(); else player.pause(); } catch { /* the player is gone */ }
  }, [playing]); // eslint-disable-line react-hooks/exhaustive-deps
  // -897: tell the screen whether the sound is on, once that is known (the loop pill of 단계별 보기 says "소리 없음" only while it is off)
  useEffect(() => { if (sound.ready) live.current.onSoundChange?.(sound.on); }, [sound.ready, sound.on]);
  const ended = useRef(false);              // the video finished and nothing has played since
  const check = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(check.current), []);
  const resume = useRef(playing ?? autoPlay);
  useEffect(() => {
    try {
      if (!visible) {
        resume.current = player.playing;
        clearTimeout(check.current);
        player.pause();
      } else if (playing ?? resume.current) player.play();
    } catch { /* released on unmount */ }
  }, [visible, player]); // a user-paused video stays paused when returning

  // Go to t seconds and play, or stay on that frame (play undefined: leave it as it is). `retry` is the long way for a jump that
  // did not land.
  function jump(t: number, play: boolean | undefined, retry = false) {
    if (!visibleRef.current) return;
    try {
      // a finished (or deaf) player starts again from the top first. Android reports a finished video as status "idle", so that
      // is asked too, in case the playToEnd event never arrived. Not on the web: a <video> has no finished state to get stuck in
      // (setting the time ends it), and replay() = play() followed at once by pause() raises an AbortError there.
      if (Platform.OS !== "web" && (retry || ended.current || player.status === "idle")) player.replay();
      ended.current = false;
      player.currentTime = t;
      prevT.current = t; jumpedAt.current = Date.now();
      if (play === true) player.play(); else if (play === false) player.pause();
    } catch { return; }
    live.current.onTime?.(t);                        // the playhead follows at once, not at the next report
    clearTimeout(check.current);
    if (retry) return;
    check.current = setTimeout(() => {
      try { if (seekMissed(player.currentTime, t, play ?? player.playing)) jump(t, play, true); } catch { /* the player is gone */ }
    }, CHECK_MS);
  }

  useEventListener(player, "playToEnd", () => {
    const r = live.current.range;
    if (r) jump(r.start, live.current.playing ?? true);   // the last step ends where the file ends: start it over right away
    else if (!looping) ended.current = true;
  });
  useEventListener(player, "playingChange", ({ isPlaying }) => {
    if (isPlaying && !visibleRef.current) { player.pause(); return; }
    if (isPlaying) ended.current = false;
  });
  const failed = useRef(onError);
  failed.current = onError;
  useEventListener(player, "statusChange", ({ status }) => { if (status === "error") failed.current?.(); });

  // loop inside the current step: back to its start when playback leaves it. -903: a person who moved the video elsewhere is let go when the screen
  // asked for that (onLeaveRange); lib/playjump.ts rangeExit tells the two apart
  useEffect(() => {
    const t = time.currentTime;
    onTime?.(t);
    const prev = prevT.current;
    prevT.current = t;
    if (!range) return;
    const what = rangeExit({ prev, t, range, sinceJump: Date.now() - jumpedAt.current });
    if (what === "free" && onLeaveRange) { onLeaveRange(); return; }
    if (what !== "stay") { player.currentTime = range.start; prevT.current = range.start; jumpedAt.current = Date.now(); }
  }, [time.currentTime, range?.start, range?.end]); // eslint-disable-line react-hooks/exhaustive-deps

  // another step to loop: go to its start
  useEffect(() => {
    if (range) jump(range.start, live.current.playing ?? true);
  }, [range?.start]); // eslint-disable-line react-hooks/exhaustive-deps

  // an explicit jump (a tap on a step, a dragged handle); `n` changes on every request, so the same time works again too
  useEffect(() => {
    if (seekTo) jump(seekTo.t, seekTo.play ?? (pauseOnSeek ? false : playOnSeek ? true : undefined));
  }, [seekTo?.n]); // eslint-disable-line react-hooks/exhaustive-deps

  // -897: the box takes the caller's style (the video itself used to) so the button can sit in its corner; the video fills the box and keeps its rounded
  // corners. It is sized with width and height 100%, not with all four edges at 0: a <video> on the web is a replaced element and would not stretch.
  const radius = StyleSheet.flatten(style)?.borderRadius;
  const videoView = useRef<VideoView>(null);
  return (
    <View style={[st.v, { maxHeight: Math.round(height * 0.45) }, style]}>
      <VideoView ref={videoView} player={player} style={[st.fill, radius != null && { borderRadius: radius }]} nativeControls={controls} fullscreenOptions={{ enable: true }} onFullscreenEnter={() => setNativeFullscreen(true)} onFullscreenExit={() => setNativeFullscreen(false)} contentFit="contain" onFirstFrameRender={() => setDrawn(true)} />
      {posterShown(!!poster, drawn, time.currentTime) ? (
        <Image source={poster!} style={[st.fill, st.poster, radius != null && { borderRadius: radius }]} resizeMode="contain" accessibilityIgnoresInvertColors pointerEvents="none" />
      ) : null}
      {soundButton && sound.ready ? (
        <Pressable onPress={() => sound.set(!sound.on)} accessibilityRole="button" accessibilityLabel={soundLabel(sound.on)} style={({ pressed }) => [st.sound, pressed && { opacity: 0.7 }]}>
          <Icon name={sound.on ? "volume-high" : "volume-mute"} size={22} color="#fff" />
        </Pressable>
      ) : null}
      <Pressable onPress={() => {
        if (!videoView.current) return;
        setNativeFullscreen(true);
        void videoView.current.enterFullscreen().catch(() => { setNativeFullscreen(false); toast("전체화면을 열지 못했어요. 다시 시도해 주세요."); });
      }} accessibilityRole="button" accessibilityLabel="영상 전체화면" style={({ pressed }) => [st.fullscreen, pressed && { opacity: 0.7 }]}>
        <Icon name="expand-outline" size={22} color="#fff" />
      </Pressable>
    </View>
  );
}

// the sound button's touch target (px), not smaller than the 44 the back button has (BACK_TARGET in ui.tsx)
const SOUND_TARGET = 44;
// how long after setting the muted state ourselves a "mutedChange" is taken to be its echo (ms)
const ECHO_MS = 400;
// width-driven 16:9 grows past the screen on wide PCs and hides everything below; cap it at 45% of the window
const st = StyleSheet.create({
  // S15P31E109-938 (QA 11/17): when the 45% cap wins, the 16:9 box gets narrower than the screen and sat on the left, so a portrait video
  // looked pushed to the left. The box is centred
  v: { width: "100%", aspectRatio: 16 / 9, backgroundColor: "#000", alignSelf: "center" },
  fill: { position: "absolute", top: 0, left: 0, width: "100%", height: "100%" },
  poster: { backgroundColor: "#000" },
  sound: { position: "absolute", top: 8, right: 8, width: SOUND_TARGET, height: SOUND_TARGET, borderRadius: SOUND_TARGET / 2, backgroundColor: "rgba(0,0,0,.55)", alignItems: "center", justifyContent: "center" },
  fullscreen: { position: "absolute", bottom: 48, right: 8, width: SOUND_TARGET, height: SOUND_TARGET, borderRadius: SOUND_TARGET / 2, backgroundColor: "rgba(0,0,0,.55)", alignItems: "center", justifyContent: "center" },
});
