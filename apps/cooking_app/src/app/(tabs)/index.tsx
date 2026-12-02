// 홈: start recording, pick a video from the gallery, recent records (5060 layout, S15P31E109-507).
// S15P31E109-889: this week's mission is not here any more; it is on the 포인트 screen (app/points.tsx).
// S15P31E109-922: no 요리 점수 line, no bell (daily reminder) and no "not recorded today" strip; up to 5 recent records.
import { useRouter } from "expo-router";
import { useEffect } from "react";
import { Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { Photo } from "../../components/Photo";
import { AnalysisCards } from "../../components/AnalysisCards";
import { ShortJobCard } from "../../components/ShortJobCard";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, Chef, Icon, toast } from "../../components/ui";
import { coverThumb, dayLabel, streak } from "../../lib/domain";
import { won } from "../../lib/cashpoints";
import { useCashPoints } from "../../lib/usecash";
import { useParticipationRewards } from "../../lib/userewards";
import { usePickVideo } from "../../lib/pick";
import { onboarded } from "../../lib/onboard";
import { followLine } from "../../lib/followrec";
import { useTrySample } from "../../lib/sample";
import { useApp } from "../../lib/state";
import { C, s } from "../../lib/theme";
import { useTabSpace } from "../../lib/tabspace";
import { useTabBack } from "../../lib/useTabBack";
import { useNavigation } from "expo-router";
import { Loading } from "../../components/Loading";
import { askWelcome, openWelcome } from "../../lib/backplan";
import { homeDraftCard, savedToMine } from "../../lib/reviewsave";
import { alreadySaved } from "../../lib/draftkeep";

// S15P31E109-888: the welcome pages are asked about once per run of the app (see the effect in Home)
let welcomeAsked = false;

export default function Home() {
  const tabSpace = useTabSpace();   // -510: clear the floating tab bar on phones with a navigation bar
  const router = useRouter();
  useTabBack("home");   // S15P31E109-891: the back key on 홈 leaves the app (it opened the tab visited before, e.g. 둘러보기)
  const { data, ready, draft, draftUri, unavailableDraft, resumeDraft } = useApp();   // data.records: is the draft already saved (-938)
  // first visit on this device: the welcome pages first (people who already have records skip them)
  // S15P31E109-888: asked once per run of the app, and opened only if home is still in front when the answer comes. The answer is read from storage, so
  // the person could already have opened the camera, and the welcome pages used to replace it ("갑자기 다른 화면으로 이동")
  // (isFocused() is asked when the answer comes: a subscription such as useIsFocused would draw home again at every focus change)
  const navigation = useNavigation();
  useEffect(() => {
    if (!askWelcome({ ready, hasRecords: data.records.length > 0, asked: welcomeAsked })) return;
    welcomeAsked = true;
    onboarded().then((ok) => { if (openWelcome({ onboarded: ok, focused: navigation.isFocused() })) router.replace("/welcome"); });
  }, [ready]); // eslint-disable-line react-hooks/exhaustive-deps
  const pick = usePickVideo();
  const trySample = useTrySample();
  // 5060 (S15P31E109-507): D1-B the home holds the score line and one big record button (its one mission went to 포인트, -889); D2-A the weekly rank
  // moved to the 기록장 level card; D5-B from 600 wide (Fold inner) the page splits: things to do left, records right
  const { width } = useWindowDimensions();
  const wide = width >= 600 && data.records.length > 0;
  const cash = useCashPoints();
  useParticipationRewards();   // S15P31E109-932: 홈에 올 때도 새 지급을 물어 휴대폰 알림을 띄운다(홈에는 금액을 그리지 않는다)
  const shown = data.records.slice().reverse().slice(0, RECENT_SHOWN);
  const draftCard = draft && !draft.sample ? homeDraftCard({ dish: draft.dish, confirmed: !!draft.confirmMode, saved: savedToMine(data.records, draft.id),
    alreadySavedCopy: alreadySaved(draft, data.records) }) : null;
  const left = (
    <View style={{ gap: 14 }}>
      {/* -792: a split or a server analysis that goes on while the person is elsewhere, first on home */}
      <AnalysisCards />
      <ShortJobCard />
      {unavailableDraft ? <Text style={s.body}>이전 영상을 열 수 없어 작성 중인 단계를 이어 볼 수 없어요. 새로운 영상을 시작하면 이전 내용이 바뀔 수 있어요.</Text> : null}
      {/* S15P31E109-938: a draft whose record is saved and whose review is done has nothing left to do, so no card (QA 0.4.4); a review done but
          not saved says the save is what is left (QA d6, reviewsave.homeDraftCard) */}
      {draftCard ? <View style={[s.card, { gap: 8 }]}>
        <Text style={s.body}>{draftCard.line}</Text>
        {draftCard.note ? <Text style={[s.body, { fontWeight: "700" }]}>{draftCard.note}</Text> : null}
        {draftUri?.startsWith("blob:") ? <Text style={s.body}>브라우저를 닫거나 새로고침하면 작성 중인 단계를 이어 볼 수 없어요.</Text> : null}
        <Button title={draftCard.button} kind="soft" onPress={async () => {
          if (await resumeDraft()) router.push("/result"); else toast("이어 볼 내용을 열지 못했어요. 다시 시도해 주세요.");
        }} />
      </View> : null}
      <View style={{ gap: 6 }}>
        <Text style={st.h1}>오늘은 무엇을{"\n"}만드세요?</Text>
        {/* S15P31E109-922: the cooking score is gone; the reward server's money (포인트 in 원) still shows when it is on */}
        {cash ? <Text style={st.pts}>포인트 <Text style={st.ptsNum}>{won(cash.available)}</Text></Text> : null}
      </View>
      {!data.records.length ? (
        <View style={[s.card, st.cta]}>
          <View style={[s.row, { alignItems: "flex-start" }]}>
            <View style={{ flex: 1, gap: 6 }}>
              <Text style={st.ctaText}>반가워요!{"\n"}첫 요리를 찍어 볼까요?</Text>
              <Text style={st.ctaSub}>라면 하나도 좋아요. 찍으면 단계별 레시피가 만들어져요.</Text>
            </View>
            <Chef mood="joy" size={78} ground />
          </View>
          <Button big title="첫 요리 찍기" icon="play" onPress={() => router.push("/capture")} />
          <Text style={st.alt} onPress={trySample} accessibilityRole="button">샘플로 먼저 해 보기 ›</Text>
        </View>
      ) : (
        <View style={[s.card, st.cta]}>
          <View style={[s.row, { alignItems: "flex-start" }]}>
            <Text style={[st.ctaText, { flex: 1 }]}>휴대폰을 세워 두고{"\n"}평소처럼 요리하세요</Text>
            <Chef size={78} ground />
          </View>
          <Button big title="요리 찍기 시작" icon="play" onPress={() => router.push("/capture")} />
        </View>
      )}
      <Text style={st.alt} onPress={pick} accessibilityRole="button">찍어 둔 영상 고르기 ›</Text>
    </View>
  );
  const right = shown.length ? (
    <View>
      <View style={[s.row, { justifyContent: "space-between" }]}>
        <Text style={st.h2}>최근 기록</Text>
        <Pressable onPress={() => router.push("/me")} accessibilityRole="link" style={({ pressed }) => [{ minHeight: 48, justifyContent: "center" }, pressed && s.pressed]}>
          <Text style={st.more}>전체 보기 ›</Text>
        </Pressable>
      </View>
      {shown.map((r) => (
        <Pressable key={r.id} style={({ pressed }) => [st.rec, pressed && s.pressed]} onPress={() => router.push({ pathname: "/card", params: { id: r.id } })} accessibilityRole="button" accessibilityLabel={`${r.dish}, ${r.steps.length}단계, ${dayLabel(r.date)}${followLine(r) ? `, ${followLine(r)}` : ""}`}>
          <View style={st.recThumb}>
            {/* -692: a photo whose file is gone shows the same icon as a record with no photo, not an empty square */}
            <Photo uri={coverThumb(r)} style={StyleSheet.absoluteFill} placeholder={<Icon name="restaurant-outline" size={24} color={C.ink3} />} />
          </View>
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={st.recDish} numberOfLines={2}>{r.dish}</Text>
            <Text style={st.recSub}>{r.steps.length}단계 · {dayLabel(r.date)}</Text>
            {/* S15P31E109-891: a record made with 따라 찍기 says which card it followed */}
            {followLine(r) ? <Text style={st.recFollow} numberOfLines={1}>{followLine(r)}</Text> : null}
          </View>
          <Icon name="chevron-forward" size={20} color={C.ink3} />
        </Pressable>
      ))}
    </View>
  ) : null;
  // S15P31E109-888: the records are still being read from the phone. Drawing home now showed the first-visit card ("첫 요리를 찍어 볼까요?") to people who
  // have records, for as long as the read took, and a button that could be pressed before anything was loaded; a spinner says what is going on
  if (!ready) return <Loading label="기록을 불러오는 중이에요" />;
  return (
    <SafeAreaView style={s.screen} edges={["top"]}>
      <ScrollView contentContainerStyle={[s.page, { paddingBottom: tabSpace }, wide && { maxWidth: 1040, paddingHorizontal: 28 }]}>
        <View style={[s.row, { justifyContent: "space-between", paddingTop: 8, minHeight: 56 }]}>
          <Text style={st.eyebrow}>오늘의 요리 기록</Text>
          <View style={[s.row, { gap: 8 }]}>
            {streak(data.records) > 0 ? <View style={st.streak}><Icon name="flame" size={17} color={C.brand} /><Text style={{ color: C.brandInk, fontWeight: "700", fontSize: 16 }}>{streak(data.records)}일 연속</Text></View> : null}
          </View>
        </View>
        {wide ? (
          <View style={{ flexDirection: "row", gap: 28, alignItems: "flex-start" }}>
            <View style={{ flex: 1.05 }}>{left}</View>
            <View style={{ flex: 1 }}>{right}</View>
          </View>
        ) : <>{left}{right}</>}
      </ScrollView>
    </SafeAreaView>
  );
}

// S15P31E109-922: the newest records on home, phone and wide alike (was 2 and 3)
const RECENT_SHOWN = 5;
// 5060 sizes from the -507 mock: reading text 16px and up, titles 19-29px, everything you press at least 48px tall
const st = StyleSheet.create({
  eyebrow: { fontSize: 16, fontWeight: "600", color: C.ink2 },
  h1: { fontSize: 29, lineHeight: 38, fontWeight: "700", color: C.ink, letterSpacing: -0.6 },
  pts: { fontSize: 18, lineHeight: 26, fontWeight: "600", color: C.ink2 },
  ptsNum: { color: C.brandInk, fontWeight: "700" },
  cta: { padding: 20, gap: 14, borderRadius: 22 },
  ctaText: { fontSize: 19, lineHeight: 28, fontWeight: "600", color: C.ink },
  ctaSub: { fontSize: 16, lineHeight: 23, color: C.ink2 },
  alt: { fontSize: 17, fontWeight: "600", color: C.ink2, textAlign: "center", paddingVertical: 13 },
  h2: { fontSize: 20, fontWeight: "700", color: C.ink },
  more: { fontSize: 16, fontWeight: "600", color: C.ink2 },
  rec: { flexDirection: "row", alignItems: "center", gap: 14, minHeight: 76, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: C.line },
  recThumb: { width: 56, height: 56, borderRadius: 14, backgroundColor: C.sunk, overflow: "hidden", alignItems: "center", justifyContent: "center" },
  recDish: { fontSize: 19, lineHeight: 25, fontWeight: "700", color: C.ink },
  recSub: { fontSize: 16, color: C.ink2 },
  recFollow: { fontSize: 16, lineHeight: 22, fontWeight: "600", color: C.brandInk },
  streak: { flexDirection: "row", alignItems: "center", gap: 4, borderWidth: 1, borderColor: C.line, borderRadius: 999, paddingHorizontal: 12, minHeight: 36 },
});
