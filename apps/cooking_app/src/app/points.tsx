// 내 포인트 (S15P31E109-507 D9-B, D10-B): the reward server's money in three steps — 심사 중 → 확정 대기 (with its date) →
// 받을 수 있음 — and how far the amount is from the smallest payout, so people can trust when the money arrives.
// Opens from the 포인트 button on 내 요리 (기록장 until S15P31E109-892), which only shows while the server's rewards are on (S15P31E109-484).
// -510 (handed over by 모진성): bonus rewards in the 내역, 리워드 신청 for saved records, the payout account and 받기.
// S15P31E109-932: 모집 참여자(GET /participation/me/rewards enrolled:true)에게는 이 모집의 "받을 포인트"(지급 + 보냄), 방금 지급된 것,
// 확인 중 / 보내 드릴 것 / 받음 편 수와 영상별 상태만 보인다. 운영자가 네이버페이로 직접 보내므로 계좌 등록·받기·리워드 신청 버튼은 이 모집에서 보이지 않는다.
// S15P31E109-889: 이번 주 미션 moved here from the home screen; it is drawn with or without the server's rewards (components/WeeklyMissions.tsx).
import * as Crypto from "expo-crypto";
import { useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useConfirmSheet } from "../components/ConfirmSheet";
import { RewardApply } from "../components/RewardApply";
import { ConversionNote, TimePointRow, TimePointSummary } from "../components/TimePoints";
import { BackBar, Button, Chef, toast } from "../components/ui";
import { fetchCashPoints, requestPayout, rewardsAreClosed } from "../lib/appsvc";
import { bankName, history, monthDay, rewardError, summarize, won, type RewardsMe } from "../lib/cashpoints";
import { useApp } from "../lib/state";
import { C, s } from "../lib/theme";
import { TIME_POINTS_DESIGN, isTimeSubmission, showsTimePoints, showsWon, summarizeTime, timeHistory } from "../lib/timepoints";
import { useCashPoints } from "../lib/usecash";
import { justPaidLine, receivableWon, rewardChip, rewardCounts, rewardDish, type ParticipationRewards } from "../lib/participationrewards";
import { useParticipationRewards } from "../lib/userewards";
import { RewardChip } from "../components/RewardChip";

export default function Points() {
  const router = useRouter();
  const { data } = useApp();
  const loaded = useCashPoints();
  const recruit = useParticipationRewards();
  // after applying or taking money the page reads the server again instead of guessing the new numbers
  const [fresh, setFresh] = useState<RewardsMe | null>(null);
  useEffect(() => { setFresh(null); }, [loaded]);
  const me = fresh ?? loaded;
  const reload = () => fetchCashPoints().then((v) => { if (v) setFresh(v); });
  // S15P31E109-839: points by video length (no won value yet) are shown apart from the won reward. Someone who only has
  // the new points sees no 원 and no 받기; a person with won from the earlier campaign keeps that card as it was.
  const timeOn = showsTimePoints(me), wonOn = showsWon(me);
  const tsum = me && timeOn ? summarizeTime(me) : null;
  const cashMe = me && timeOn ? { ...me, submissions: me.submissions.filter((x) => !isTimeSubmission(x)) } : me;
  const sum = cashMe ? summarize(cashMe) : null;
  // -556: the 503 that closes rewards comes back after the first draw (and leaves `loaded` null, so nothing re-renders): ask once more
  const [closed, setClosed] = useState(rewardsAreClosed());
  useEffect(() => { fetchCashPoints().then((v) => { if (v) setFresh(v); setClosed(rewardsAreClosed()); }); }, []);
  // S15P31E109-938: a record this phone does not have (a new phone, after a logout) is named by the server's answer, not "요리"
  const dish = rewardDish(recruit, (clientId) => data.records.find((r) => r.id === clientId)?.dish);
  const when = (iso: string) => { const d = new Date(iso); return `${d.getMonth() + 1}월 ${d.getDate()}일`; };
  const [sheet, ask] = useConfirmSheet();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  // one key per press: a retry after a lost answer sends the same key, so the server makes one payout (Idempotency-Key)
  const key = useRef<string | null>(null);
  const pm = me?.payout_method ?? null;
  const verified = !!pm?.account_verified && !!pm?.adult_verified;
  async function take() {
    if (!sum || busy) return;
    const amount = sum.available;
    if (!(await ask({ title: `${won(amount)}을 받을까요?`, body: `${pm ? bankName(pm.bank_code) : ""} 계좌로 보내요.\n담당자가 승인하면 들어가요.\n보내지 못하면 포인트는 돌아와요.`, confirm: "받기", icon: "cash-outline", tone: "brand" }))) return;
    key.current ??= `payout-${Crypto.randomUUID()}`;
    setBusy(true); setMsg("");
    try {
      await requestPayout(amount, key.current);
      key.current = null;
      toast("받기를 신청했어요", { sub: "승인되면 계좌로 들어가요" });
      await reload();
    } catch (e) {
      const code = (e as { code?: string; status?: number }).code;
      // a definite refusal ends this attempt; no answer at all (network) keeps the key for the next press
      if (code) key.current = null;
      setMsg(rewardError(code, sum.min));
    } finally { setBusy(false); }
  }
  return (
    <SafeAreaView style={s.screen} edges={["top", "bottom"]}>
      <ScrollView contentContainerStyle={[s.page, { paddingTop: 8 }]}>
        {/* S15P31E109-894 (K스타일 점검): every pushed screen starts with the same "← 화면 이름" bar, not its own ‹ copy */}
        <BackBar title="내 포인트" onBack={() => (router.canGoBack() ? router.back() : router.replace("/me"))} />
        {recruit ? (
          <RecruitRewards r={recruit} dish={dish} when={when} />
        ) : !sum || !me ? (
          <>
          <View style={{ alignItems: "center", gap: 10, paddingVertical: 40 }}>
            <Chef mood="worried" size={72} ground />
            {/* -556 QA: rewards switched off on the server (503) is not a network problem */}
            <Text style={{ fontSize: 18, fontWeight: "700", color: C.ink, textAlign: "center" }}>{closed ? "포인트 받기는 아직 준비 중이에요" : "포인트를 불러오지 못했어요"}</Text>
            <Text style={{ fontSize: 16, color: C.ink2, textAlign: "center", lineHeight: 23 }}>{closed ? "열리면 여기서 모은 포인트를 보고\n받을 수 있어요." : "로그인하고 인터넷이 연결되어 있는지\n확인해 주세요."}</Text>
          </View>
          </>
        ) : (
          <>
            {tsum ? <TimePointSummary sum={tsum} /> : null}
            {tsum && TIME_POINTS_DESIGN.note !== "C" ? <ConversionNote /> : null}
            {wonOn ? <>
            {timeOn ? <Text style={st.h2}>모집 리워드</Text> : null}
            <View style={[s.card, { padding: 18, gap: 8, borderRadius: 20 }]}>
              <Text style={st.label}>받을 수 있는 포인트</Text>
              <Text style={st.amt}>{won(sum.available)}</Text>
              <View style={st.bar}><View style={[st.barIn, { width: `${sum.min ? Math.min(100, (100 * sum.available) / sum.min) : 100}%` }]} /></View>
              <Text style={st.sub}>{won(sum.min)}부터 받을 수 있어요{sum.left ? <> · <Text style={{ fontWeight: "700", color: C.ink }}>{won(sum.left)}</Text> 남음</> : null}</Text>
              {/* 받기: needs the minimum, a registered account and the operator's 본인·성인 확인 */}
              {sum.left ? (
                <View style={[st.go, st.goOff]}><Text style={[st.goText, { color: C.ink2 }]}>{won(sum.min)} 모이면 받기</Text></View>
              ) : !pm ? (
                <Button big title="받을 계좌 등록하기" icon="card-outline" onPress={() => router.push("/account")} style={{ marginTop: 6 }} />
              ) : !verified ? (
                <View style={[st.go, st.goOff]}><Text style={[st.goText, { color: C.ink2 }]}>계좌 확인 중이에요</Text></View>
              ) : (
                <Button big title={busy ? "신청하는 중…" : `${won(sum.available)} 받기`} icon="cash-outline" onPress={take} disabled={busy} style={{ marginTop: 6 }} />
              )}
              {msg ? <Text style={st.err} accessibilityRole="alert">{msg}</Text> : null}
              {pm ? (
                <View style={[s.row, { justifyContent: "space-between", minHeight: 44 }]}>
                  <Text style={st.sub}>{bankName(pm.bank_code)} 계좌 · {verified ? "확인 끝" : !pm.account_verified && !pm.adult_verified ? "계좌·본인 확인 중" : !pm.account_verified ? "계좌 확인 중" : "본인 확인 중"}</Text>
                  <Text style={st.link} onPress={() => router.push("/account")} accessibilityRole="link">계좌 바꾸기 ›</Text>
                </View>
              ) : sum.left ? <Text style={st.link} onPress={() => router.push("/account")} accessibilityRole="link">받을 계좌 미리 등록하기 ›</Text> : null}
            </View>
            <View style={st.steps}>
              {([["심사 중", sum.reviewCount ? `${sum.reviewCount}건` : "없음", "심사 후 결정"],
                 ["확정 대기", won(sum.waiting), sum.waitingUntil ? `${monthDay(sum.waitingUntil)} 확정` : "기다리는 금액 없음"],
                 ["받을 수 있음", won(sum.available), "1P = 1원"]] as const).map(([k, v, note], i) => (
                <View key={k} style={st.step} accessibilityLabel={`${i + 1}단계 ${k}, ${v}, ${note}`}>
                  <Text style={st.stepK}>{k}</Text>
                  <Text style={st.stepV}>{v}</Text>
                  <Text style={st.stepNote}>{note}</Text>
                </View>
              ))}
            </View>
            </> : null}
            <Text style={st.h2}>리워드 신청</Text>
            <RewardApply records={data.records} campaign={me.campaign} submitted={new Set(me.submissions.filter((x) => x.state !== "screened_out").map((x) => x.client_id))} screenedOut={new Set(me.submissions.filter(x=>x.state==="screened_out").map(x=>x.client_id))} onDone={reload} />
            <Text style={st.h2}>내역</Text>
            {timeOn ? timeHistory(me, dish).map((x) => <TimePointRow key={`time-${x.id}`} x={x} />) : null}
            {(() => {
              const rows = wonOn && cashMe ? history(cashMe, dish) : [];
              if (!rows.length && timeOn && timeHistory(me, dish).length) return null;
              return rows.length ? rows.map((x) => (
                <View key={`${x.kind}-${x.id}`} style={st.row}>
                  <View style={{ flex: 1, gap: 3 }}>
                    <View style={[s.row, { gap: 6, flexWrap: "wrap" }]}>
                      <Text style={st.rowTitle}>{x.title}</Text>
                      <Text style={st.tag}>{x.tag}</Text>
                    </View>
                    <Text style={st.sub}>{when(x.at)}{x.until ? ` · ${when(x.until)} 확정` : ""}</Text>
                  </View>
                  <Text style={[st.rowV, x.sign < 0 && { color: C.ink }]}>{x.amount ? `${x.sign < 0 ? "-" : "+"}${won(x.amount)}` : "-"}</Text>
                </View>
              )) : <Text style={[st.sub, { textAlign: "center", paddingVertical: 20 }]}>아직 낸 영상이 없어요.</Text>;
            })()}
            {tsum && TIME_POINTS_DESIGN.note === "C" ? <ConversionNote /> : null}
          </>
        )}
      </ScrollView>
      {sheet}
    </SafeAreaView>
  );
}

// S15P31E109-932 A안: 큰 금액 하나(받을 포인트)를 가장 크게, 그 아래 세 칸과 안내, 영상별 상태
function RecruitRewards({ r, dish, when }: { r: ParticipationRewards; dish: (clientId: string) => string; when: (iso: string) => string }) {
  const n = rewardCounts(r);
  const fresh = justPaidLine(r, Date.now(), dish, won);
  const total = receivableWon(r);
  return (
    <>
      <View style={[s.card, { padding: 20, gap: 8, borderRadius: 20 }]} accessible accessibilityLabel={`받을 포인트 ${won(total)}${fresh ? `, ${fresh}` : ""}`}>
        <Text style={st.label}>받을 포인트</Text>
        <Text style={st.amt}>{won(total)}</Text>
        {fresh ? <Text style={st.fresh}>{fresh}</Text> : null}
      </View>
      <View style={st.steps}>
        {([["확인 중", n.reviewing], ["보내 드릴 것", n.toSend], ["받음", n.received]] as const).map(([k, v]) => (
          <View key={k} style={st.step} accessible accessibilityLabel={`${k} ${v}편`}>
            <Text style={st.stepK}>{k}</Text>
            <Text style={st.stepV}>{v}편</Text>
          </View>
        ))}
      </View>
      <Text style={st.sub}>운영자가 네이버페이로 보내 드려요. 보내면 '받음'으로 바뀌어요. 1편 {r.amount_won === 10000 ? "1만 원" : won(r.amount_won)}, 최대 {r.max_per_person}편이에요.</Text>
      {r.items.length ? <>
        <Text style={st.h2}>영상별 상태</Text>
        {r.items.map((x) => (
          <View key={x.client_id} style={st.row} accessible accessibilityLabel={`${dish(x.client_id)} 영상, ${rewardChip(x.state).label}`}>
            <View style={{ flex: 1, gap: 3 }}>
              <Text style={st.rowTitle} numberOfLines={2}>{dish(x.client_id)} 영상</Text>
              {x.sent_at || x.decided_at ? <Text style={st.sub}>{x.sent_at ? `${when(x.sent_at)} 보냄` : `${when(x.decided_at!)} 확인`}</Text> : null}
            </View>
            <RewardChip chip={rewardChip(x.state)} />
          </View>
        ))}
      </> : null}
    </>
  );
}

const st = StyleSheet.create({
  fresh: { alignSelf: "flex-start", fontSize: 15, fontWeight: "700", color: C.green, backgroundColor: C.greenSoft, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4, overflow: "hidden" },
  label: { fontSize: 16, fontWeight: "600", color: C.ink2 },
  amt: { fontSize: 36, fontWeight: "700", color: C.ink, letterSpacing: -0.8 },
  bar: { height: 14, borderRadius: 7, backgroundColor: C.sunk, overflow: "hidden" },
  barIn: { height: 14, borderRadius: 7, backgroundColor: C.brand },
  sub: { fontSize: 16, color: C.ink2, lineHeight: 23 },
  link: { fontSize: 16, fontWeight: "700", color: C.brandInk, paddingVertical: 12 },
  err: { fontSize: 16, fontWeight: "700", color: "#c8443a" },
  h2: { fontSize: 20, fontWeight: "700", color: C.ink, marginTop: 6 },
  go: { height: 60, borderRadius: 16, alignItems: "center", justifyContent: "center", marginTop: 6 },
  goOff: { backgroundColor: "#e9ddd3" },
  goText: { fontSize: 19, fontWeight: "700" },
  steps: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  step: { flexGrow: 1, flexBasis: 100, backgroundColor: C.card, borderWidth: 1, borderColor: C.line, borderRadius: 16, paddingVertical: 12, paddingHorizontal: 10, alignItems: "center", gap: 2 },
  stepK: { fontSize: 15, color: C.ink2, fontWeight: "600" },
  stepV: { fontSize: 20, fontWeight: "700", color: C.ink },
  stepNote: { fontSize: 14, color: C.ink2, textAlign: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 10, minHeight: 64, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: C.line },
  rowTitle: { fontSize: 18, fontWeight: "700", color: C.ink },
  rowV: { fontSize: 19, fontWeight: "700", color: C.green },
  tag: { fontSize: 14, fontWeight: "700", color: C.ink2, backgroundColor: C.sunk, borderRadius: 99, paddingHorizontal: 9, paddingVertical: 2, overflow: "hidden" },
});
