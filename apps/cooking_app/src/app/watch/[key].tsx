// 영상 보기: the video with its steps as chapters; tap a chapter to jump, current step is highlighted.
// S15P31E109-912: a 둘러보기 video comes from the server feed by a signed address that lasts 15 minutes. An address about to run out is renewed
// before playing, and a video that will not play asks for a fresh address once (lib/feedsvc.ts refreshCard); after that, or offline, the
// reason and 다시 시도 show where the video should be. The steps (text) stay readable either way.
import { useLocalSearchParams, useRouter } from "expo-router";
import { goBack } from "../../lib/nav";
import { useCallback, useEffect, useRef, useState } from "react";
import { Image, Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ClampText } from "../../components/ClampText";
import { Player } from "../../components/Player";
import { Loading } from "../../components/Loading";
import { Missing } from "../../components/Missing";
import { Button, Icon } from "../../components/ui";
import { coverSource, useCardVideo } from "../../lib/cards";
import { confirmedInfo, mmss } from "../../lib/domain";
import { NO_VIDEO_NOTE, NO_VIDEO_TITLE, NO_VIDEO_WHY } from "../../lib/novideo";
import { lookAfterReport, stepAt } from "../../lib/playjump";
import { useApp } from "../../lib/state";
import { urlStale, type FeedCard } from "../../lib/explorelist";
import { refreshCard } from "../../lib/feedsvc";
import { useSettled } from "../../lib/usesettled";
import { C, s } from "../../lib/theme";

// S15P31E109-886: a tip (up to 120 characters on the card) longer than this is cut and opened by 더보기
const TIP_SHOWN = 60;
// S15P31E109-910: the same objects every drawing, so the player (components/Player.tsx is memo) is not drawn again for them
const PORTRAIT = { aspectRatio: 4 / 5 } as const;
const NO_STEPS: readonly { start: number; end: number }[] = [];

export default function Watch() {
  const router = useRouter();
  const { key } = useLocalSearchParams<{ key: string }>();
  const { cardByKey, data, ready } = useApp();
  const found = cardByKey(key) as (FeedCard | undefined);
  // -912: a feed card with a renewed address replaces the one found; `trouble` is why a feed video cannot be shown (null: none)
  const [fresh, setFresh] = useState<FeedCard | null>(null);
  const c = fresh && fresh.key === key ? fresh : found;
  const feed = !!c && (c as FeedCard).feed === true;
  const [trouble, setTrouble] = useState<"offline" | "failed" | null>(null);
  const [renewing, setRenewing] = useState(() => !!found && found.feed === true && (!!found.offline || !found.video || urlStale(found)));
  const retried = useRef(false);
  const renew = async (again: boolean) => {
    if (!key) return;
    setRenewing(true);
    const card = await refreshCard(key);
    setRenewing(false);
    if (card?.video) { setFresh(card); setTrouble(null); retried.current = !again; } else setTrouble(card ? "failed" : "offline");
  };
  // an address that has run out (or is about to) is renewed before the video is asked for; a saved offline card has none at all
  useEffect(() => {
    if (!feed || !c) return;
    if ((c as FeedCard).offline || !c.video) void renew(true);
    else if (urlStale(c as FeedCard)) void renew(true);
  }, [key, feed]); // eslint-disable-line react-hooks/exhaustive-deps
  const playFailed = () => { if (!feed) return; if (!retried.current) { retried.current = true; void renew(false); } else setTrouble("failed"); };
  // my own records carry the recipe info I typed on the card (재료·인분·난이도·팁)
  const savedInfo = c?.recId ? data.records.find((r) => r.id === c.recId)?.info : undefined;
  const info = savedInfo ? confirmedInfo(savedInfo) : undefined;
  const { source: cardSource, ready: videoReady } = useCardVideo(c);
  const source = feed && (trouble || renewing) ? null : cardSource;
  // S15P31E109-882: a record of mine whose video is not on this phone says so where the video should be (it was a black box with nothing said).
  // S15P31E109-938: it no longer guesses why (another phone, a logout, a deleted file): lib/novideo.ts
  const noVideo = !!c?.recId && videoReady && !source;
  // S15P31E109-910: the player reports the time twice a second. This screen used to keep that time, so the whole screen (every step row and its photo) was
  // drawn again at every report. It only needs which step the time is in, and a state that is set to the value it already has draws nothing (even the first
  // report, which is still the first step, leaves the state as it is: lookAfterReport).
  const steps = c?.steps ?? NO_STEPS;
  const [at, setAt] = useState<number | null>(null);   // null = nothing reported yet: the first step, as at time 0
  const onTime = useCallback((t: number) => setAt((prev) => lookAfterReport(prev, steps, t)), [steps]);
  // S15P31E109-938 (QA 11/17): the card's cover stands where the video is until its first frame (둘러보기: the feed cover; my record: its cover, coverThumb)
  const poster = c ? coverSource(c) : undefined;
  const settled = useSettled();   // the player is made once the screen has come in, not while it slides in (lib/settle.ts)
  const [seek, setSeek] = useState<{ t: number; n: number }>();
  if (!c) return ready ? <Missing /> : <Loading />;   // S15P31E109-888: a spinner while the records are being read, not a blank page
  const now = at ?? stepAt(c.steps, 0);

  return (
    <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
      <View style={{ backgroundColor: "#000" }}>
        {source ? <Player key={typeof source === "string" ? source : undefined} source={source} soundContext="watch" seekTo={seek} onTime={onTime} hold={!settled} onError={playFailed} style={c.portrait ? PORTRAIT : undefined} poster={poster} />
          : feed ? (
            <View style={[{ aspectRatio: 16 / 9 }, st.noVideo]} accessible accessibilityLabel={renewing ? "영상을 불러오는 중" : trouble === "offline" ? "인터넷이 연결되어야 볼 수 있어요" : "영상을 재생하지 못했어요"}>
              {renewing ? <Text style={st.noVideoWhy}>영상을 불러오는 중…</Text> : <>
                <Icon name={trouble === "offline" ? "cloud-offline-outline" : "film-outline"} size={28} color="#9a9189" />
                <Text style={st.noVideoTitle}>{trouble === "offline" ? "인터넷이 연결되어야 볼 수 있어요" : "영상을 재생하지 못했어요"}</Text>
                <Text style={st.noVideoWhy}>{trouble === "offline" ? "둘러보기 영상은 서버에 있어요. 단계는 아래에서 그대로 볼 수 있어요." : "잠시 뒤 다시 시도해 주세요. 단계는 아래에서 그대로 볼 수 있어요."}</Text>
                <Pressable onPress={() => { retried.current = false; void renew(true); }} accessibilityRole="button" hitSlop={8} style={({ pressed }) => [st.retry, pressed && s.pressed]}><Text style={st.retryText}>다시 시도</Text></Pressable>
              </>}
            </View>
          ) : <View style={[{ aspectRatio: 16 / 9 }, noVideo && st.noVideo]} accessible={noVideo} accessibilityLabel={noVideo ? NO_VIDEO_NOTE : undefined}>
            {noVideo ? <>
              <Icon name="film-outline" size={28} color="#9a9189" />
              <Text style={st.noVideoTitle}>{NO_VIDEO_TITLE}</Text>
              <Text style={st.noVideoWhy}>{NO_VIDEO_WHY}</Text>
            </> : null}
          </View>}
        <Pressable onPress={() => goBack(router, "/explore")} style={({ pressed }) => [st.back, pressed && s.pressedCard]} accessibilityLabel="뒤로"><Icon name="chevron-back" color="#fff" /></Pressable>
      </View>
      <ScrollView contentContainerStyle={[s.page, { paddingTop: 16 }]}>
        <Text style={s.title}>{c.dish}</Text>
        {/* -378 (진미리: too much scrolling): who made it joins the meta line instead of a ruled row of its own */}
        <Text style={s.small}>{[c.by === "나" || (feed && (c as FeedCard).mine) ? "내 기록" : feed && (c as FeedCard).team ? c.by : `${c.by} 님`, info?.serv && `${info.serv}인분`, info?.level, `${c.steps.length}단계`, mmss(c.duration)].filter(Boolean).join(" · ")}</Text>
        {/* ingredients as chips, from the recipe info typed on the card */}
        {info?.ingr ? (
          <View style={st.chips}>{info.ingr.split(/[,·\n]/).map((x) => x.trim()).filter(Boolean).map((x) => <Text key={x} style={st.ingr}>{x}</Text>)}</View>
        ) : null}
        {/* S15P31E109-886 (진미리: 글자 수 제한·더보기): a long tip shows its first 60 characters, 더보기 opens the rest */}
        {info?.tip ? <ClampText style={[s.body, { color: C.brandInk }]} text={`팁 · ${info.tip}`} limit={TIP_SHOWN} lines={3} /> : null}
        <View style={[s.row, { justifyContent: "space-between", marginTop: 6 }]}><Text style={s.h2}>단계</Text><Text style={s.small}>누르면 해당 장면으로 넘어가요</Text></View>
        {/* the steps are one tight list, not spaced out by the page gap */}
        <View style={{ gap: 2 }}>
        {c.steps.map((x, i) => (
          <Pressable key={i} onPress={() => setSeek({ t: x.start, n: Date.now() })} style={({ pressed }) => [st.step, i === now && { backgroundColor: C.brandSoft }, pressed && s.pressed]} accessibilityRole="button">
            {x.thumb ? (
              <View><Image source={{ uri: x.thumb }} style={st.thumb} /><View style={[st.n, st.nOnThumb, i === now && { backgroundColor: C.brand }]}><Text style={[st.nText, i === now && { color: "#fff" }]}>{i + 1}</Text></View></View>
            ) : <View style={[st.n, i === now && { backgroundColor: C.brand }]}><Text style={[st.nText, i === now && { color: "#fff" }]}>{i + 1}</Text></View>}
            <Text style={[st.label, i === now && { color: C.brandInk }]}>{x.label}</Text>
            <Text style={s.small}>{mmss(x.start)}</Text>
          </Pressable>
        ))}
        </View>
        {/* -912: a participant's video in the feed was split by the AI; the team videos were split by people */}
        <Text style={[s.small, { marginTop: 10, lineHeight: 18 }]}>{c.recId || (feed && (c as FeedCard).team) ? "실제 요리 영상이고, 단계는 사람이 직접 나눴어요." : "참여자가 찍은 실제 요리 영상이고, 단계는 AI가 나눴어요."}</Text>
      </ScrollView>
      {/* fixed at the bottom like the wireframe: 요리 모드 and, on phones, 나도 따라 찍기 (saving it earns the usual +100P) */}
      {/* -378 (proposal A): the +100P moves out of the button onto its own line; the two button weights stay as in v3 */}
      {/* -486 (진미리: "요리 모드가 뭔지 모르겠다 — 내가 모르면 사용자도 모른다"): the button says what you do with it, and
          one line says what that screen gives you. 요리 모드 = the cook screen: one step at a time, looping, timer, awake */}
      <View style={st.bar}>
        {/* S15P31E109-938 (장효준 11/17): 나도 따라 찍기는 폐기하고 단계별 보기만 남긴다 */}
        <Button title="단계별 보기" icon="restaurant-outline" style={{ flex: 1 }} onPress={() => router.push({ pathname: "/cook/[key]", params: { key: c.key } })} />
      </View>
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  noVideo: { alignItems: "center", justifyContent: "center", gap: 4, paddingHorizontal: 24 },
  noVideoTitle: { color: "#fff", fontSize: 15, fontWeight: "700", textAlign: "center" },
  noVideoWhy: { color: "#b9b1a9", fontSize: 13, lineHeight: 19, textAlign: "center" },
  retry: { marginTop: 6, minHeight: 40, paddingHorizontal: 16, borderRadius: 999, borderWidth: 1, borderColor: "#6b625b", justifyContent: "center" },
  retryText: { color: "#fff", fontSize: 14, fontWeight: "700" },
  back: { position: "absolute", left: 12, top: 12, width: 40, height: 40, borderRadius: 20, backgroundColor: "rgba(0,0,0,.45)", alignItems: "center", justifyContent: "center" },
  step: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 11, paddingHorizontal: 10, borderRadius: 12 },
  n: { width: 26, height: 26, borderRadius: 13, backgroundColor: C.sunk, alignItems: "center", justifyContent: "center" },
  nText: { fontSize: 12, fontWeight: "700", color: C.ink2 },
  label: { flex: 1, fontSize: 15, fontWeight: "600", color: C.ink },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  ingr: { fontSize: 13, color: C.ink2, backgroundColor: C.sunk, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 6, overflow: "hidden" },
  thumb: { width: 56, height: 40, borderRadius: 8 },
  nOnThumb: { position: "absolute", left: 3, top: 3, width: 18, height: 18, borderRadius: 9, backgroundColor: "rgba(255,255,255,.9)" },
  // no rule line over the bottom bar (진미리 -378)
  bar: { flexDirection: "row", gap: 10, padding: 16, paddingTop: 6, paddingBottom: 20, backgroundColor: C.bg, width: "100%", maxWidth: 720, alignSelf: "center" },
  hint: { fontSize: 13, lineHeight: 19, color: C.ink2, paddingHorizontal: 16, paddingTop: 10, backgroundColor: C.bg, width: "100%", maxWidth: 720, alignSelf: "center" },
  reward: { fontSize: 13, fontWeight: "600", color: C.brandInk, textAlign: "right", paddingHorizontal: 16, paddingTop: 10, backgroundColor: C.bg, width: "100%", maxWidth: 720, alignSelf: "center" },
});
