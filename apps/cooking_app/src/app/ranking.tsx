// 주간 랭킹: this week's points, my rank highlighted, how many points to the next place.
// Connected to the team server: its real ranking, or (S15P31E109-715) a plain line saying why it could not be had, with a retry.
// Not connected (never signed in): my score among clearly labelled example players.
import { useFocusEffect, useRouter } from "expo-router";
import { goBack } from "../lib/nav";
import { useCallback, useRef, useState } from "react";
import { RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { BackBar, Button, Chef, Icon, Skeleton, Tag } from "../components/ui";
import { weekStart } from "../lib/missions";
import * as Svc from "../lib/appsvc";
import { serverRanking, serverRankingFresh, svcConfig } from "../lib/appsvc";
import * as Auth from "../lib/auth";
import { localDay } from "../lib/domain";
import { failureOrSample, rankedRows, RANKING_WAIT_MS, rankView, timeLeft, toNext, weeklyCount, withTimeout, type RankingFailure, type Row } from "../lib/ranking";
import { useApp } from "../lib/state";
import { C, s } from "../lib/theme";

// -378 (proposal A): no medal or crown emoji — the podium height and the number say the place, with metal colours
const METAL = [
  { medal: "#d4a017", block: "#ffe8a8", ink: "#7a5a00" },   // gold
  { medal: "#9aa3ad", block: "#e9ecef", ink: "#4f5a64" },   // silver
  { medal: "#c27a45", block: "#f6dcc6", ink: "#7a4421" },   // bronze
];

export default function Ranking() {
  const router = useRouter();
  const { data } = useApp();
  // real ranking from the team app service when connected; when it cannot be had, why (S15P31E109-715); otherwise (not connected) my
  // phone's score against labelled examples
  const [server, setServer] = useState<{ rows: (Row & { rank: number })[]; mine: number; rewards?: Svc.ServerRanking["rewards"] } | null>(null);
  const [failed, setFailed] = useState<RankingFailure | null>(null);
  // -383: false until we know whether the server ranking comes; the example rows used to flash before the real ones
  const [ready, setReady] = useState(false);
  const [tick, setTick] = useState(0);
  // S15P31E109-901: one rule for when the ranking is asked again, with no live events: each time the screen comes into view (as the 내 요리
  // header's place does, useplace.ts), when my records change, and on pull-to-refresh or 다시 불러오기, which skip the 15 s memory copy
  // (force). While it is asked again the last ranking stays on screen, and one answer replaces all of it.
  const force = useRef(false);
  const [refreshing, setRefreshing] = useState(false);
  // S15P31E109-928 (vc4, SM-F971N: pull-to-refresh spun for more than a minute): with the React Compiler (S15P31E109-915) a useCallback is
  // remembered by what its body reads, not by the list written after it. The body never read `tick`, so pulling changed `tick` and nothing
  // was asked again while the spinner stayed on. The body now reads both things that should ask again (`tick`, the number of records).
  const asked = useRef({ tick: -1, records: -1 });
  useFocusEffect(useCallback(() => {
    asked.current = { tick, records: data.records.length };
    let live = true;   // an answer to an earlier retry must not replace the current one
    const show = (v: typeof server, f: RankingFailure | null) => { if (live) { setServer(v); setFailed(f); setReady(true); setRefreshing(false); } };
    const fresh = force.current;
    force.current = false;
    svcConfig().then((c) => {
      if (!c.enabled) return show(null, null);   // not connected to the team server: the labelled examples
      withTimeout(fresh ? serverRankingFresh() : serverRanking(), RANKING_WAIT_MS).then((r) => {
        const row = (t: Svc.RankRow, me: boolean) => ({ name: t.nickname || (me ? c.nickname || "나" : ""), score: t.score, rank: t.rank, me, records: t.records, lastOn: t.last_on, change: t.change, reward: t.reward });
        const myName = r.me.nickname || c.nickname;
        const rows = r.top.map((t) => row(t, t.nickname === myName));
        if (!rows.some((x) => x.me)) rows.push(row(r.me, true));
        show({ rows, mine: r.me.score, rewards: r.rewards }, null);
      }, async (e) => {
        // S15P31E109-715: it used to fall back to the examples here, offline too. No login token to ask with is what a signed-in phone has
        // while offline (the token cannot be renewed without a connection) and also what a logged-out one has: only the second shows the examples
        // (S15P31E109-733: that rule is failureOrSample, shared with the 기록장 header and the recipe card)
        show(null, await failureOrSample(e, Auth.hasLogin));
      });
    }, () => { if (live) { setReady(true); setRefreshing(false); } });
    return () => { live = false; };
  }, [data.records.length, tick]));   // eslint-disable-line react-hooks/exhaustive-deps
  // 다시 시도: the same request again, behind the loading shapes, past the memory copy (-901)
  const retry = () => { force.current = true; setFailed(null); setReady(false); setTick((t) => t + 1); };
  // -901: pull-to-refresh keeps the ranking on screen while the server is asked again
  // S15P31E109-928: the spinner never outlives the request's own time limit, whatever happens to the answer
  const pull = () => { force.current = true; setRefreshing(true); setTick((t) => t + 1); setTimeout(() => setRefreshing(false), RANKING_WAIT_MS + 2000); };
  const view = rankView({ ready, server: !!server, failed: !!failed });
  // S15P31E109-922: the place is this week's saved dishes (편), not points
  const mine = server ? server.mine : weeklyCount(data.records);
  const rows = rankedRows(view, server ? server.rows : null, mine);
  const me = rows.find((r) => r.me)!;
  const gap = toNext(rows);
  // -380: only people who scored this week stand on the podium; a 0P me sat on 1st while the card below said "no place yet"
  const podium = rows.filter((r) => r.score > 0).slice(0, 3);
  // -383 (진미리: the small chef over 1st was hard to see): the chef now stands beside the week title and says one line
  // about my next step, like the talking mascots of 배민 and game lobbies; the podium shows each player's face instead
  const cheer = !ready ? "순위를 불러오고 있어요" : failed ? "순위를 아직\n불러오지 못했어요" : mine <= 0 ? "이번 주 첫 요리를 찍으면\n바로 순위에 올라가요!" : gap ? `${gap}편만 더 찍으면\n${me.rank - 1}위예요!` : "지금 1위예요!\n일요일 밤까지 지켜 봐요";

  if (ready && !server) return <SafeAreaView style={s.screen}>
    <ScrollView contentContainerStyle={s.page}>
      <BackBar title="주간 랭킹" onBack={() => goBack(router, "/me")} />
      <Text style={s.title}>순위를 불러오지 못했어요</Text>
      <Text style={s.body}>로그인과 인터넷 연결을 확인한 뒤 다시 시도해 주세요.</Text>
      <Button title="다시 불러오기" onPress={retry} />
      <Button title="로그인하기" kind="ghost" onPress={() => router.push("/login")} />
    </ScrollView>
  </SafeAreaView>;

  return (
    <SafeAreaView style={[s.screen, { backgroundColor: C.brandSoft }]}>
      {/* -378 (진미리: the solid orange hurt the eyes): a pale orange header with dark text, running up under the status bar */}
      <ScrollView style={{ backgroundColor: C.bg }} contentContainerStyle={[s.page, { paddingTop: 0 }]}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={pull} tintColor={C.brandInk} colors={[C.brandInk]} />}>
        <View style={st.head}>
          <BackBar title="주간 랭킹" onBack={() => goBack(router, "/me")} right={<View style={[st.leftBox]}><Icon name="time-outline" size={14} color={C.brandInk} /><Text style={st.left}>{timeLeft()}</Text></View>} />
          <View style={s.row}>
            <Text style={st.week}>{weekLabel(weekStart(new Date()))}</Text>
            {/* one "예시" mark for the whole list instead of "예시 ·" before every name */}
            {view === "sample" ? <Tag label="예시 순위" /> : null}
          </View>
          <View style={st.hero}>
            <Chef mood={failed ? "worried" : ready && mine > 0 && !gap ? "joy" : "happy"} size={88} ground />
            <View style={st.bubble}>
              <View style={st.tail} />
              <Text style={st.bubbleText}>{cheer}</Text>
            </View>
          </View>
          {/* 1~3위 시상대: 2위 · 1위 · 3위 순서로 가운데가 가장 높게, 블록에 이번 주 보상 */}
          {!ready ? (
            <View style={st.podium} accessibilityLabel="순위를 불러오는 중">
              {[64, 86, 50].map((h, i) => <View key={i} style={{ flex: 1, alignItems: "center", gap: 6 }}><Skeleton style={{ width: 48, height: 48, borderRadius: 24 }} /><Skeleton style={{ width: 56, height: 14 }} /><Skeleton style={{ alignSelf: "stretch", height: h, borderBottomLeftRadius: 0, borderBottomRightRadius: 0, backgroundColor: "rgba(255,255,255,.7)" }} /></View>)}
            </View>
          ) : failed ? <View style={{ height: 16 }} /> : <>
          <View style={st.podium}>
            {[1, 0, 2].map((i) => podium[i] ? (
              <View key={i} style={{ flex: 1, alignItems: "center", gap: 4 }}>
                {/* a win should feel like one: a face in a metal ring with a small trophy, metal-coloured blocks (no emoji) */}
                <View>
                  <Avatar name={shown(podium[i])} size={i === 0 ? 60 : 48} ring={METAL[i].medal} me={podium[i].me} />
                  <View style={[st.cup, { backgroundColor: METAL[i].medal }]}><Icon name="trophy" size={12} color="#fff" /></View>
                </View>
                <Text style={st.pName} numberOfLines={1}>{shown(podium[i])}</Text>
                <Text style={st.pScore}>{podium[i].score.toLocaleString()}편</Text>
                <View style={[st.step, { height: i === 0 ? 86 : i === 1 ? 64 : 50, backgroundColor: METAL[i].block }, podium[i].me && { borderWidth: 2, borderColor: C.brand }]}>
                  <Text style={[st.stepNum, { color: METAL[i].ink }, i === 0 && { fontSize: 24 }]}>{i + 1}</Text>
                </View>
              </View>
            ) : <View key={i} style={{ flex: 1 }} />)}
          </View>
          {!podium.length ? <Text style={{ color: C.brandInk, fontWeight: "700", textAlign: "center", paddingBottom: 16 }}>이번 주 1위 자리가 비어 있어요</Text> : null}
          </>}
        </View>
        {!ready ? (
          <View style={{ gap: 14 }}>
            <View style={[s.card, { gap: 12 }]}><Skeleton style={{ width: 60, height: 16 }} /><Skeleton style={{ width: 150, height: 34 }} /><Skeleton style={{ width: "80%", height: 16 }} /></View>
            {[0, 1, 2, 3].map((i) => <View key={i} style={st.row}><Skeleton style={{ width: 30, height: 20 }} /><Skeleton style={{ flex: 1, height: 18 }} /><Skeleton style={{ width: 56, height: 18 }} /></View>)}
          </View>
        ) : failed ? (
          // S15P31E109-715: no example players and no rank here, only what happened and a way to try again
          <View style={[s.card, { gap: 10 }]} accessibilityRole="alert">
            <Text style={{ fontSize: 18, lineHeight: 25, fontWeight: "700", color: C.ink }}>{failed.title}</Text>
            <Text style={{ color: C.ink2, lineHeight: 21 }}>{failed.hint}</Text>
            <Button title="다시 시도" icon="refresh" onPress={retry} style={{ marginTop: 4 }} />
          </View>
        ) : <>
        <View style={[s.card, st.mine]}>
          <Text style={{ color: C.brandInk, fontWeight: "700" }}>내 순위</Text>
          {/* 0P (nothing recorded this week): no place yet, instead of last place among the examples (S15P31E109-352, 진미리 지적) */}
          {mine > 0 ? (
            <>
              <Text style={{ color: C.brand, fontSize: 34, fontWeight: "700" }}>{me.rank}위 <Text style={{ color: C.ink, fontSize: 18 }}>· {mine.toLocaleString()}편</Text></Text>
              {/* how close the next place is, as a bar (Toss shows progress, not just a number) */}
              <View style={st.bar}><View style={[st.barFill, { width: `${Math.round((mine / (mine + gap)) * 100)}%` }]} /></View>
              <Text style={{ color: C.ink2 }}>{gap ? `${me.rank - 1}위까지 ${gap}편 남았어요` : "일요일 밤에 순위가 정해져요"}</Text>
            </>
          ) : (
            <>
              <Text style={{ color: C.ink, fontSize: 24, fontWeight: "700" }}>아직 순위가 없어요</Text>
              <Text style={{ color: C.ink2 }}>이번 주에 저장한 요리 수로 순위를 정해요.</Text>
              {/* the next step right here, not only in words (one filled button on the screen) */}
              <Button title="요리 찍고 순위 올리기" icon="play" onPress={() => router.push("/capture")} style={{ marginTop: 4 }} />
            </>
          )}
        </View>
        {rows.filter((r) => (r.rank > 3 || r.me) && !(r.me && mine === 0)).map((r) => (
          <View key={r.name} style={[st.row, r.me && st.meRow]}>
            <Text style={[st.rank, r.me && { color: C.brandInk }]}>{r.rank}</Text>
            <Avatar name={shown(r)} size={36} me={r.me} />
            <View style={{ flex: 1 }}>
              <Text style={[st.name, r.me && { color: C.brandInk, fontWeight: "700" }]} numberOfLines={1}>{shown(r)}</Text>
              {r.records !== undefined ? <Text style={s.small}>이번 주 {r.records}편{r.lastOn ? ` · 최근 ${ago(r.lastOn)}` : ""}</Text> : null}
            </View>
            {server ? <Text style={[st.change, r.change === null || r.change === undefined ? { color: C.brand } : r.change > 0 ? { color: C.green } : r.change < 0 ? { color: C.ink3 } : null]}>{r.change === null || r.change === undefined ? "NEW" : r.change > 0 ? `▲${r.change}` : r.change < 0 ? `▼${-r.change}` : "–"}</Text> : null}
            <Text style={[st.score, r.me && { color: C.brandInk }]}>{r.score.toLocaleString()}편</Text>
          </View>
        ))}
        </>}

        {/* S15P31E109-922: the score is gone (no points, missions or badges); the ranking counts the dishes saved this week */}
        <View style={[s.card, { gap: 6 }]}>
          <Text style={{ fontWeight: "700", color: C.ink }}>순위 정하는 법 · 이번 주(월~일)</Text>
          <Text style={s.body}>이번 주에 저장한 요리 수가 많을수록 위에 올라가요. 단계가 나눠지지 않았거나 지운 기록은 세지 않아요.</Text>
        </View>
        <Text style={[s.small, { lineHeight: 18 }]}>
          {view === "server" ? "실제 참가자 순위예요." : view === "sample" ? "'예시' 참가자는 화면을 보여 드리기 위한 가상 기록이에요." : ""}
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

// names without the "예시 · " prefix; the list carries one "예시 순위" mark instead
const shown = (r: Row) => r.name.replace(/^예시 · /, "");

// a round face for each player: the first letter of the name, in a metal ring on the podium
function Avatar({ name, size, ring, me }: { name: string; size: number; ring?: string; me?: boolean }) {
  return (
    <View style={{ width: size, height: size, borderRadius: size / 2, alignItems: "center", justifyContent: "center", backgroundColor: me ? C.brandSoft : "#fff", borderWidth: ring ? 3 : 1, borderColor: ring || C.line }}>
      <Text style={{ fontSize: size * 0.4, fontWeight: "700", color: me ? C.brandInk : C.ink2 }}>{Array.from(name)[0] || "?"}</Text>
    </View>
  );
}

// "11월 2일 ~ 8일 주" from the Monday YYYY-MM-DD (the raw date read like a log line, -378)
function weekLabel(mon: string) {
  const a = new Date(mon + "T00:00:00"), b = new Date(a); b.setDate(a.getDate() + 6);
  return `${a.getMonth() + 1}월 ${a.getDate()}일 ~ ${b.getMonth() === a.getMonth() ? "" : `${b.getMonth() + 1}월 `}${b.getDate()}일`;
}

// "오늘", "2일 전" from a YYYY-MM-DD date
function ago(d: string) {
  const n = Math.round((new Date(localDay()).getTime() - new Date(d).getTime()) / 86400000);
  return n <= 0 ? "오늘" : `${n}일 전`;
}

const st = StyleSheet.create({
  change: { width: 40, textAlign: "right", fontSize: 12, fontWeight: "700", color: C.ink2 },
  leftBox: { flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: "rgba(255,255,255,.7)", paddingHorizontal: 10, paddingVertical: 5, borderRadius: 999 },
  left: { fontSize: 13, fontWeight: "600", color: C.brandInk },
  head: { backgroundColor: C.brandSoft, marginHorizontal: -20, paddingHorizontal: 20, paddingTop: 4, gap: 10, borderBottomLeftRadius: 24, borderBottomRightRadius: 24, overflow: "hidden" },
  week: { color: C.brandInk, fontSize: 13, fontWeight: "700" },
  hero: { flexDirection: "row", alignItems: "center", gap: 6, paddingRight: 8 },
  bubble: { flex: 1, backgroundColor: "#fff", borderRadius: 16, paddingVertical: 12, paddingHorizontal: 14 },
  tail: { position: "absolute", left: -6, top: "50%", marginTop: -6, width: 12, height: 12, backgroundColor: "#fff", transform: [{ rotate: "45deg" }] },
  bubbleText: { fontSize: 16, lineHeight: 22, fontWeight: "700", color: C.ink },
  cup: { position: "absolute", right: -4, bottom: -2, width: 22, height: 22, borderRadius: 11, alignItems: "center", justifyContent: "center", borderWidth: 2, borderColor: "#fff" },
  bar: { height: 10, borderRadius: 5, backgroundColor: C.sunk, overflow: "hidden" },
  barFill: { height: 10, borderRadius: 5, backgroundColor: C.brand },
  podium: { flexDirection: "row", alignItems: "flex-end", gap: 8, paddingTop: 6 },
  pName: { fontSize: 13, fontWeight: "700", color: C.ink, maxWidth: "100%" },
  pScore: { fontSize: 12, fontWeight: "700", color: C.ink2, backgroundColor: "rgba(255,255,255,.8)", borderRadius: 999, paddingHorizontal: 8, paddingVertical: 2, overflow: "hidden" },
  step: { alignSelf: "stretch", borderTopLeftRadius: 12, borderTopRightRadius: 12, backgroundColor: "rgba(255,255,255,.88)", alignItems: "center", justifyContent: "center", gap: 2 },
  stepNum: { fontSize: 18, fontWeight: "700", color: C.ink2 },
  stepReward: { fontSize: 12, fontWeight: "700", color: C.brandInk },
  mine: { backgroundColor: C.card, borderColor: C.brand, borderWidth: 1.5 },
  rewards: { backgroundColor: C.brandSoft, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 10 },
  // wireframe v3: a line under each rank instead of a box; my own row keeps a soft orange band
  row: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, paddingHorizontal: 6, borderBottomWidth: 1, borderColor: C.line },
  meRow: { backgroundColor: C.brandSoft, borderRadius: 10, borderBottomColor: "transparent", paddingHorizontal: 12 },
  rank: { width: 30, fontSize: 18, fontWeight: "700", textAlign: "center", color: C.ink2 },
  name: { flex: 1, fontSize: 15, fontWeight: "700", color: C.ink },
  score: { fontSize: 15, fontWeight: "700", color: C.ink },
});
