import { PAPER_TEST_MODE } from "../../lib/paperTestPolicy";
import type React from "react";
// 내 요리 (called 기록장 until S15P31E109-892; the route stays /me): dishes, streak, points, this month's calendar, and every saved record.
import { useFocusEffect, useRouter } from "expo-router";
import * as MediaLibrary from "expo-media-library/legacy";
import { useCallback, useRef, useState } from "react";
import { FlatList, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, useWindowDimensions, View } from "react-native";
import { Image } from "expo-image";
import { SafeAreaView } from "react-native-safe-area-context";
import { useConfirmSheet } from "../../components/ConfirmSheet";
import { RenameSheet } from "../../components/RenameSheet";
import { Sheet } from "../../components/Sheet";
import { Chef, Icon, Section, Tag, toast } from "../../components/ui";
import { reportError, serverRanking, svcConfig, syncConsent } from "../../lib/appsvc";
import { beforeDelete } from "../../lib/delivery";
import { coverThumb, dayLabel, markedDays, matchRecord, mmss, streak } from "../../lib/domain";
import { followLine } from "../../lib/followrec";
import { phoneSaveAvailable, phoneSaveNote, savePhoneVideo } from "../../lib/phonesave";
import * as Store from "../../lib/store";
import { useTabBack } from "../../lib/useTabBack";
import { hasMore, nearEnd, nextShown, PAGE_SIZE, rowsShown } from "../../lib/melist";
import type { Rec } from "../../lib/types";
import { level } from "../../lib/rewards";
import { won } from "../../lib/cashpoints";
import { useCashPoints } from "../../lib/usecash";
import { chipsByRecord, receivableWon, type Chip } from "../../lib/participationrewards";
import { useParticipationRewards } from "../../lib/userewards";
import { useReadingRows, type ReadingRow } from "../../lib/usereading";
import { RewardChip } from "../../components/RewardChip";
import { useWeekPlace } from "../../lib/useplace";
import { useApp } from "../../lib/state";
import { C, s } from "../../lib/theme";
import { useTabSpace } from "../../lib/tabspace";
import { keepIn, Photo, usePhoto } from "../../components/Photo";

export default function Me() {
  const tabSpace = useTabSpace();   // -510: clear the floating tab bar on phones with a navigation bar
  const router = useRouter();
  useTabBack("records");   // S15P31E109-891: the back key goes to 홈 (not to the tab visited before); 설정 keeps the tab history, so its back is still 기록장
  const { data, deleteRecord } = useApp();
  const recs = data.records;
  const now = new Date();
  // ‹ › moves the calendar by month (0 = this month, never into the future)
  const [back, setBack] = useState(0);
  // S15P31E109-434 (진미리): a day with "+1" opened only its last record; now it lists them all. The month title opens a
  // year and month picker, so last year is one tap away instead of twelve ‹ presses.
  const [day, setDay] = useState<string | null>(null);
  const [pick, setPick] = useState(false);
  // D8-B: the calendar stays folded on a phone until asked for
  const [calOpen, setCalOpen] = useState(false);
  const [pickY, setPickY] = useState(now.getFullYear());
  const firstY = Math.min(now.getFullYear(), ...recs.map((r) => Number(r.date.slice(0, 4))).filter((n) => n > 2000));
  // 모든 기록: search by dish / ingredient / step, and a ⋯ menu per row (이름 바꾸기, 지우기)
  const [q, setQ] = useState("");
  const [menu, setMenu] = useState<Rec | null>(null);
  const [renaming, setRenaming] = useState<Rec | null>(null);
  const [confirm, ask] = useConfirmSheet();
  const found = recs.slice().reverse().filter((r) => matchRecord(r, q));
  // S15P31E109-904: 모든 기록 draws 20 rows at a time and the next 20 when the end is near (as 둘러보기, lib/explorelist.ts). Every row has a
  // photo, and a long history drawn at once made this tab slow to open and to scroll. A different search starts again from the first 20.
  const [drawn, setDrawn] = useState(PAGE_SIZE);
  const rows = rowsShown(found, drawn);
  const loadMore = () => { if (hasMore(drawn, found.length)) setDrawn((n) => nextShown(n, found.length)); };
  const search = (t: string) => { setQ(t); setDrawn(PAGE_SIZE); };
  async function remove(r: Rec) {
    setMenu(null);
    if (!(await ask({ title: `'${r.dish}' 기록을 지울까요?`, body: "영상과 레시피 카드가 지워져요.\n같은 계정의 다른 휴대폰에서도 지워져요.\n지운 기록은 되돌릴 수 없어요.", confirm: "지우기", icon: "trash-outline" }))) return;
    // -562: a video of this record on the team server is taken back first (the server deletes it); without a connection the record stays
    const blocked = await beforeDelete(r, syncConsent);
    if (blocked) { toast(blocked, { tone: "error" }); return; }
    await deleteRecord(r.id);
    toast("기록을 지웠어요");
  }
  // S15P31E109-891: 휴대폰에 저장. A record's video is only inside the app until the person asks; this copies it into the phone's gallery
  // (the same permission and call the SNS cards and the 숏폼 save use). The sheet stays open, saying so, until the copy is done.
  const [phoneBusy, setPhoneBusy] = useState(false);
  async function saveToPhone(r: Rec) {
    if (phoneBusy) return;
    setPhoneBusy(true);
    const out = await savePhoneVideo({
      video: () => Store.videoUri(r.id),
      allow: async () => (await MediaLibrary.requestPermissionsAsync(true, ["photo"])).granted,   // S15P31E109-686: write-only; audio is not declared
      save: (uri) => MediaLibrary.saveToLibraryAsync(uri),
    });
    setPhoneBusy(false);
    setMenu(null);
    const note = phoneSaveNote(out);
    toast(note.text, { sub: note.sub, tone: note.tone });
    if (out.kind === "failed") reportError("record.phonesave", out.why);
  }
  const shown = new Date(now.getFullYear(), now.getMonth() - back, 1);
  const y = shown.getFullYear(), m = shown.getMonth();
  const lv = level(recs);
  const days = new Date(y, m + 1, 0).getDate(), first = new Date(y, m, 1).getDay();
  const cooked = new Set(recs.map((r) => r.date));
  // the photo of the last thing I cooked that day, shown on the calendar
  const photoOn = new Map(recs.filter((r) => coverThumb(r)).map((r) => [r.date, coverThumb(r)!]));
  // -385: a cooked day opens that day's (last) record, like tapping a photo in an Instagram photo calendar
  const recOn = new Map(recs.map((r) => [r.date, r.id]));
  const countOn = new Map<string, number>();
  recs.forEach((r) => countOn.set(r.date, (countOn.get(r.date) || 0) + 1));
  const iso = (d: number) => `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
  // S15P31E109-965: only today and the day whose list is open get the ring (lib/domain.ts markedDays); a day with a dish but no photo used to be filled
  // pale orange, which read as "today" or "picked" on a day the person did not remember cooking
  const marked = markedDays(y, m, now, day);

  // 5060 (S15P31E109-507): D3-B 설정 is the gear here; D2-A this week's rank sits with the level; D8-B the points come first,
  // then the records, with the month calendar folded behind one button (always open beside the list from 600 wide, D5-B);
  // D9-B/D10-B 요리 점수 (in 점) and the reward server's 포인트 (in 원, only when it is on) are named apart
  const { width } = useWindowDimensions();
  const wide = width >= 600;
  const cash = useCashPoints();
  // S15P31E109-932: 모집 참여자에게는 영상마다 리워드 상태 칩과 받을 포인트(지급 + 보냄). 신청 안 함·서버 없음이면 null이라 칩도 금액도 없다
  const rewards = useParticipationRewards();
  const chips = chipsByRecord(rewards);
  // 아직 저장 안 된 영상(AI 판독 중 등)은 모든 기록 맨 위에 한 줄씩. 홈 진행 카드와 같은 출처, 누르면 같은 곳으로
  const reading = useReadingRows(new Set(recs.map((r) => r.id)));
  // S15P31E109-681: the same rank as the ranking screen. Connected, that is the server's real weekly rank (the header said 2nd
  // while the ranking said 1st, because this line ranked my phone's score against the example players).
  // S15P31E109-733: a signed-in phone that cannot have the server's rank (offline, an error, still asking) shows "-" instead of a rank among
  // example players, as the ranking screen says why it cannot; only a phone not connected to the team server keeps the example rank (useplace.ts)
  const place = useWeekPlace(recs);
  const weekRank = place.rank;
  const calendar = (
    <View style={s.card}>
      <View style={[s.row, { justifyContent: "space-between" }]}>
        <Pressable onPress={() => setBack(back + 1)} accessibilityRole="button" accessibilityLabel="이전 달" hitSlop={10} style={({ pressed }) => [{ padding: 10, margin: -10 }, pressed && s.pressed]}><Icon name="chevron-back" color={C.ink2} /></Pressable>
        <Pressable onPress={() => { setPickY(y); setPick(true); }} accessibilityRole="button" accessibilityLabel={`${y}년 ${m + 1}월, 다른 달로 가기`} hitSlop={8}
          style={({ pressed }) => [s.row, { gap: 4, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 10 }, pressed && s.pressed]}>
          <Text style={s.h2}>{y}년 {m + 1}월</Text><Icon name="chevron-down" size={16} color={C.ink2} />
        </Pressable>
        <Pressable onPress={() => setBack(Math.max(0, back - 1))} disabled={!back} accessibilityRole="button" accessibilityLabel="다음 달" hitSlop={10} style={({ pressed }) => [{ padding: 10, margin: -10 }, !back && { opacity: 0.3 }, pressed && s.pressed]}><Icon name="chevron-forward" color={C.ink2} /></Pressable>
      </View>
      <Text style={[s.small, { textAlign: "center" }]}>{back ? `${m + 1}월에` : "이번 달"} {recs.filter((r) => r.date.startsWith(iso(1).slice(0, 7))).length}번 요리했어요</Text>
      <View style={st.cal}>
        {/* textAlign: a Text ignores alignItems, so the weekday letters sat ~20px left of their date columns */}
        {["일", "월", "화", "수", "목", "금", "토"].map((d) => <Text key={d} style={[st.day, s.small, { textAlign: "center" }]}>{d}</Text>)}
        {Array.from({ length: first }, (_, i) => <View key={`b${i}`} style={st.day} />)}
        {Array.from({ length: days }, (_, i) => {
          const d = iso(i + 1), photo = photoOn.get(d), n = countOn.get(d) || 0, ring = marked.has(i + 1);
          return (
            <View key={i} style={st.day}>
              {/* -385 (진미리, 왓챠피디아 movie calendar): the day's dish photo fills the whole cell (square since -390), the
                  date sits small in the top-left corner and a second dish that day shows as "+1" */}
              {/* -389: a day with nothing cooked is just a number, not a button that cannot be pressed */}
              {n ? (
                <CookedDay day={i + 1} photo={photo} n={n} ring={ring} onPress={() => (n > 1 ? setDay(d) : router.push({ pathname: "/card", params: { id: recOn.get(d)! } }))} />
              ) : <View style={[st.cell, ring && st.ring]}><Text style={[st.date, ring && st.dateNow]}>{i + 1}</Text></View>}
            </View>
          );
        })}
      </View>
    </View>
  );
  // -556 phone QA: on Android (edge-to-edge) the keyboard covered the search box near the bottom; bring it up to the top
  // a phone has the one list (FlatList); the wide two-column layout keeps its ScrollView. Only one of the two is on screen.
  const scroller = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const flat = useRef<FlatList<Rec>>(null);
  const searchBox = useRef<React.ComponentRef<typeof View>>(null);
  const scrollY = useRef(0);
  const liftSearch = () => setTimeout(() => searchBox.current?.measureInWindow((_x: number, y: number) => {
    const to = Math.max(0, scrollY.current + y - 120);
    scroller.current?.scrollTo({ y: to, animated: true });
    flat.current?.scrollToOffset({ offset: to, animated: true });
  }), 50);
  // the head of 모든 기록 (title, count, search box); its rows follow it, one by one in the phone's FlatList
  const listHead = (
    <Section title="모든 기록" aside={q.trim() ? `${found.length} / ${recs.length}개` : `${recs.length}개`}>
      {recs.length ? (
        <View ref={searchBox} style={[s.row, st.search]}>
          <Icon name="search" size={18} color={C.ink3} />
          <TextInput style={st.searchInput} value={q} onChangeText={search} placeholder="요리 이름·재료로 찾기 (예: 김치)" placeholderTextColor={C.hint}
            maxLength={30} returnKeyType="search" accessibilityLabel="기록 검색" onFocus={liftSearch} />
          {q ? <Pressable onPress={() => search("")} accessibilityRole="button" accessibilityLabel="검색어 지우기" hitSlop={10}><Icon name="close-circle" size={18} color={C.ink3} /></Pressable> : null}
        </View>
      ) : null}
    </Section>
  );
  const recRow = (r: Rec) => <RecRow key={r.id} r={r} chip={chips.get(r.id)} onOpen={() => router.push({ pathname: "/card", params: { id: r.id } })} onMenu={() => setMenu(r)} />;
  // S15P31E109-932: 검색 중이 아닐 때만, 저장된 기록 위에
  const readingRows = q.trim() || !reading.length ? null : (
    <View style={{ gap: 10 }}>{reading.map((x) => <ReadingLine key={x.key} x={x} onOpen={() => router.push(x.open)} />)}</View>
  );
  // no record yet, or none matching the search (the header stays, so the search can be changed)
  const noRows = recs.length
    ? <Text style={[s.body, { textAlign: "center", paddingVertical: 20 }]}>'{q.trim()}'이(가) 들어간 기록이 없어요.</Text>
    : <Text style={[s.body, { textAlign: "center", paddingVertical: 20 }]}>요리를 찍으면 여기에 모여요.</Text>;

  const titleRow = (
        <View style={[s.row, { justifyContent: "space-between" }]}>
          <Text style={s.title}>내 요리</Text>
          <Pressable onPress={() => router.push("/settings")} accessibilityRole="button" accessibilityLabel="설정" style={({ pressed }) => [st.gear, pressed && s.pressed]}>
            <Icon name="settings-outline" size={26} color={C.ink} />
          </Pressable>
        </View>
  );
  // the score, the numbers, the level and the calendar: the left column when wide, above 모든 기록 on a phone
  const scores = (
        <>
        {/* S15P31E109-922: the cooking score is gone; the reward 포인트 (원) stays, as a link to its history, only while the rewards are on */}
        {/* S15P31E109-932: 모집 참여자는 이 모집의 받을 포인트(지급 + 보냄)를 보인다 */}
        {rewards || cash ? (
          <Pressable onPress={() => router.push("/points")} accessibilityRole="link" accessibilityLabel={rewards ? `받을 포인트 ${won(receivableWon(rewards))}, 내역 보기` : `포인트 ${won(cash!.available)}, 내역 보기`} style={({ pressed }) => [st.pts, pressed && s.pressed]}>
            <Text style={[st.ptsLabel, { flex: 1 }]}>포인트</Text>
            <Text style={{ fontSize: 20, fontWeight: "700", color: C.ink }}>{won(rewards ? receivableWon(rewards) : cash!.available)} ›</Text>
          </Pressable>
        ) : null}
        {/* one line between thin rules, a divider between the numbers (wireframe v3); the rank opens the ranking */}
        <View style={st.stats}>
          {([["요리", `${recs.length}`], ["연속", `${streak(recs)}일`]] as const).map(([k, v], i) => (
            <View key={k} style={[st.stat, i > 0 && st.statLine]} accessibilityLabel={`${k} ${v}`}>
              <Text style={st.statV}>{v}</Text><Text style={st.statK}>{k}</Text>
            </View>
          ))}
          {/* only the rank is a button: the two numbers before it are just numbers (dead-taps flagged them as look-alike buttons) */}
          <Pressable onPress={() => router.push("/ranking")} accessibilityRole="link" accessibilityLabel={`이번 주 순위 ${weekRank ? `${weekRank}위` : place.view === "failed" ? "불러오지 못함" : "없음"}, 주간 랭킹 보기`}
            style={({ pressed }) => [st.stat, st.statLine, pressed && s.pressed]}>
            <Text style={st.statV}>{weekRank ? `${weekRank}위` : "-"}</Text><Text style={st.statK}>이번 주 ›</Text>
          </Pressable>
        </View>
        <View style={[s.card, s.row, { backgroundColor: C.brandSoft, borderColor: C.brandSoft }]}>
          <Chef size={58} ground />
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={{ fontSize: 18, fontWeight: "700", color: C.ink }}>Lv.{lv.lv} {lv.title}</Text>
            <View style={st.lvbar}><View style={[st.lvfill, { width: `${Math.round(100 * (lv.toNext ? recs.length / (recs.length + lv.toNext) : 1))}%` }]} /></View>
            <Text style={{ fontSize: 15, lineHeight: 21, color: C.brandInk }}>{lv.toNext ? `Lv.${lv.lv + 1}까지 ${lv.toNext}편 남았어요` : "최고 레벨이에요"}</Text>
          </View>
          {/* -378: the ranking link lives here instead of a full-width button between the calendar and the badges */}
          <Pressable onPress={() => router.push("/ranking")} accessibilityRole="link" accessibilityLabel="주간 랭킹 보기" hitSlop={8} style={({ pressed }) => [st.rank, pressed && s.pressed]}>
            <Icon name="podium-outline" size={22} color={C.brand} /><Text style={{ fontSize: 14, fontWeight: "700", color: C.brandInk }}>주간 랭킹</Text>
          </Pressable>
        </View>
        {wide ? calendar : (
          <>
            <Pressable onPress={() => setCalOpen(!calOpen)} accessibilityRole="button" accessibilityLabel={calOpen ? "달력 접기" : "달력으로 보기"} accessibilityState={{ expanded: calOpen }} {...(Platform.OS === "web" ? { "aria-expanded": calOpen } : {})} style={({ pressed }) => [st.fold, pressed && s.pressed]}>
              <Text style={{ fontSize: 17, fontWeight: "600", color: C.ink }}>{calOpen ? "달력 접기" : "달력으로 보기"}</Text>
              <Icon name={calOpen ? "chevron-up" : "chevron-down"} size={20} color={C.ink2} />
            </Pressable>
            {calOpen ? calendar : null}
          </>
        )}
        </>
  );
  // the wide layout cannot be one list (two columns side by side), so it keeps its ScrollView and draws 20 more when its end is near
  const wideView = useRef({ view: 0, content: 0 });
  const wideMore = () => { const w = wideView.current; if (nearEnd(scrollY.current, w.content, w.view)) loadMore(); };

  return (
    <SafeAreaView style={s.screen} edges={["top"]}>
      {wide ? (
      <ScrollView ref={scroller} onScroll={(e) => { scrollY.current = e.nativeEvent.contentOffset.y; wideMore(); }} scrollEventThrottle={64}
        onLayout={(e) => { wideView.current.view = e.nativeEvent.layout.height; wideMore(); }}
        onContentSizeChange={(_w, h) => { wideView.current.content = h; wideMore(); }}
        keyboardShouldPersistTaps="handled" contentContainerStyle={[s.page, { paddingBottom: tabSpace }, { paddingTop: 8 }, { maxWidth: 1000, paddingHorizontal: 28 }]}>
        {titleRow}
        <View style={{ flexDirection: "row", gap: 24, alignItems: "flex-start" }}>
          <View style={{ gap: 14, flex: 1 }}>{scores}</View>
          <View style={{ gap: 14, flex: 1 }}>
            <View style={{ gap: 10 }}>{listHead}{readingRows}{rows.length ? rows.map(recRow) : noRows}</View>
          </View>
        </View>
      </ScrollView>
      ) : (
      // S15P31E109-904: on a phone the whole screen is one FlatList: the score, the calendar and the search box above, 20 records at a time
      // (the next 20 as the end comes near), the badges and missions below. Only a screen or two of rows is kept drawn.
      <FlatList
        ref={flat}
        data={rows}
        keyExtractor={(r) => r.id}
        renderItem={({ item }) => recRow(item)}
        ItemSeparatorComponent={RowGap}
        // an element, not a component made on the spot: the search box keeps its focus (and the keyboard) while the rows under it change
        ListHeaderComponent={<View style={{ gap: 14, paddingBottom: 10 }}>{titleRow}{scores}{listHead}{readingRows}</View>}
        ListEmptyComponent={noRows}
        onScroll={(e) => { scrollY.current = e.nativeEvent.contentOffset.y; }} scrollEventThrottle={64}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={[st.page, { paddingBottom: tabSpace }]}
        onEndReached={loadMore}
        onEndReachedThreshold={1}
        initialNumToRender={10}
        windowSize={7}
        maxToRenderPerBatch={8}
      />
      )}
      {/* a day with two or more dishes: all of them, newest last like the list order of that day */}
      <Sheet open={!!day} title={day ? `${dayLabel(day)} 요리 ${recs.filter((r) => r.date === day).length}개` : ""} onClose={() => setDay(null)}>
        {recs.filter((r) => r.date === day).map((r) => <RecRow key={r.id} r={r} chip={chips.get(r.id)} onOpen={() => { setDay(null); router.push({ pathname: "/card", params: { id: r.id } }); }} />)}
      </Sheet>
      {/* jump straight to a month: ‹ year › and twelve months; months after this one are not there yet */}
      <Sheet open={pick} title="달 고르기" onClose={() => setPick(false)}>
        <View style={[s.row, { justifyContent: "center", gap: 24 }]}>
          <Pressable onPress={() => setPickY(pickY - 1)} disabled={pickY <= firstY} accessibilityRole="button" accessibilityLabel="이전 해" hitSlop={10} style={({ pressed }) => [st.yearBtn, pickY <= firstY && { opacity: 0.3 }, pressed && s.pressed]}><Icon name="chevron-back" color={C.ink2} /></Pressable>
          <Text style={[s.h2, { minWidth: 80, textAlign: "center" }]}>{pickY}년</Text>
          <Pressable onPress={() => setPickY(pickY + 1)} disabled={pickY >= now.getFullYear()} accessibilityRole="button" accessibilityLabel="다음 해" hitSlop={10} style={({ pressed }) => [st.yearBtn, pickY >= now.getFullYear() && { opacity: 0.3 }, pressed && s.pressed]}><Icon name="chevron-forward" color={C.ink2} /></Pressable>
        </View>
        <View style={st.months}>
          {Array.from({ length: 12 }, (_, i) => {
            const ago = (now.getFullYear() - pickY) * 12 + (now.getMonth() - i);
            const key = `${pickY}-${String(i + 1).padStart(2, "0")}`, cnt = recs.filter((r) => r.date.startsWith(key)).length;
            const on = ago === back, future = ago < 0;
            return (
              <View key={i} style={st.monthCell}>
                <Pressable onPress={() => { setBack(ago); setPick(false); }} disabled={future} accessibilityRole="button" accessibilityState={{ selected: on, disabled: future }}
                  accessibilityLabel={`${pickY}년 ${i + 1}월${cnt ? `, 요리 ${cnt}번` : ""}`}
                  style={({ pressed }) => [st.month, on && { backgroundColor: C.brand }, future && { opacity: 0.3 }, pressed && s.pressed]}>
                  <Text style={{ fontSize: 15, fontWeight: "700", color: on ? "#fff" : C.ink }}>{i + 1}월</Text>
                  <Text style={{ fontSize: 11, color: on ? "#fff" : cnt ? C.brand : C.ink3 }}>{cnt ? `${cnt}번` : " "}</Text>
                </Pressable>
              </View>
            );
          })}
        </View>
      </Sheet>
      <Sheet open={!!menu} title={menu?.dish ?? ""} onClose={() => setMenu(null)}>
        <Pressable onPress={() => { setRenaming(menu); setMenu(null); }} accessibilityRole="button" style={({ pressed }) => [s.row, st.menuRow, pressed && s.pressed]}>
          <Icon name="create-outline" size={20} color={C.ink} /><Text style={st.menuText}>이름 바꾸기</Text>
        </Pressable>
        {/* S15P31E109-891: only on the phone, and only for a record whose video is on this phone */}
        {phoneSaveAvailable(menu, Platform.OS) ? (
          <>
            <Pressable onPress={() => menu && saveToPhone(menu)} disabled={phoneBusy} accessibilityRole="button" style={({ pressed }) => [s.row, st.menuRow, (pressed || phoneBusy) && s.pressed]}>
              <Icon name="download-outline" size={20} color={C.ink} /><Text style={st.menuText}>{phoneBusy ? "저장하는 중…" : "휴대폰에 저장"}</Text>
            </Pressable>
            <Text style={s.small}>영상은 기본으로 앱 안에만 있어요. 저장하면 휴대폰 갤러리에 복사본이 생겨요.</Text>
          </>
        ) : null}
        <Pressable onPress={() => menu && remove(menu)} disabled={phoneBusy} accessibilityRole="button" style={({ pressed }) => [s.row, st.menuRow, pressed && s.pressed]}>
          <Icon name="trash-outline" size={20} color="#c8443a" /><Text style={[st.menuText, { color: "#c8443a" }]}>기록 지우기</Text>
        </Pressable>
      </Sheet>
      <RenameSheet rec={renaming} open={!!renaming} onClose={() => setRenaming(null)} />
      {confirm}
    </SafeAreaView>
  );
}

// the space between two records (the 10 of the old Section's gap)
const RowGap = () => <View style={{ height: 10 }} />;

// one cooked day on the calendar. -692: when the day's photo file is gone the cell is plain (and the date stays readable), not an empty white square.
// S15P31E109-965: plain = the grey plate cell of the record list (a record restored from the server, or from another phone, has no photo here), no
// longer pale orange; the orange ring is for today and the open day only (ring)
function CookedDay({ day, photo, n, ring, onPress }: { day: number; photo: string | undefined; n: number; ring: boolean; onPress: () => void }) {
  const p = usePhoto(photo);
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={`${day}일 요리 ${n}개 보기`}
      style={({ pressed }) => [st.cell, !p.uri && st.plain, ring && st.ring, pressed && s.pressedCard]}>
      {p.uri ? <Image source={{ uri: p.uri }} style={StyleSheet.absoluteFill} contentFit="cover" cachePolicy={keepIn(p.uri)} onError={p.onError} /> : <Icon name="restaurant-outline" size={20} color={C.ink3} />}
      {p.uri ? <View style={st.shadeTop} /> : null}
      <Text style={[st.date, { fontWeight: "700", color: C.brandInk }, p.uri ? st.onPhoto : null]}>{day}</Text>
      {n > 1 ? <Text style={st.more}>+{n - 1}</Text> : null}
    </Pressable>
  );
}

// one record in 모든 기록 and in a day's sheet. The ⋯ is its own button so the row still opens the card.
// S15P31E109-932: chip = 모집 리워드 상태(모집 참여자에게만). 줄이 좁아지지 않게 오른쪽이 아니라 날짜 줄 아래에 둔다
function RecRow({ r, onOpen, onMenu, chip }: { r: Rec; onOpen: () => void; onMenu?: () => void; chip?: Chip }) {
  return (
    <View style={[s.card, s.row, { paddingRight: onMenu ? 6 : 16 }]}>
      <Pressable style={({ pressed }) => [s.row, { flex: 1 }, pressed && s.pressed]} onPress={onOpen} accessibilityRole="button" accessibilityLabel={`${r.dish} 레시피 카드 열기${chip ? `, ${chip.label}` : ""}${followLine(r) ? `, ${followLine(r)}` : ""}`}>
        {/* -692: a photo whose file is gone shows the placeholder, not an empty square */}
        <Photo uri={coverThumb(r)} style={st.thumb} placeholder={<View style={[st.thumb, st.noThumb]}><Icon name="restaurant-outline" size={20} color={C.ink3} /></View>} />
        <View style={{ flex: 1, gap: 3 }}><Text style={{ fontSize: 19, lineHeight: 25, fontWeight: "700", color: C.ink }} numberOfLines={2}>{r.dish}</Text><Text style={{ fontSize: 16, color: C.ink2 }}>{r.steps.length}단계 · {dayLabel(r.date)} · {mmss(r.duration)}</Text>
          {/* S15P31E109-891: a record made with 따라 찍기 says which card it followed */}
          {followLine(r) ? <Text style={st.follow} numberOfLines={1}>{followLine(r)}</Text> : null}
          {chip ? <RewardChip chip={chip} /> : null}</View>
        {/* -385: a › says the row opens something, like list rows in Toss and Instagram settings */}
        {onMenu ? null : <Icon name="chevron-forward" size={18} color={C.ink3} />}
      </Pressable>
      {onMenu ? (
        <Pressable onPress={onMenu} accessibilityRole="button" accessibilityLabel={`${r.dish} 기록 메뉴 (이름 바꾸기, ${phoneSaveAvailable(r, Platform.OS) ? "휴대폰에 저장, " : ""}지우기)`} hitSlop={6} style={({ pressed }) => [st.more3, pressed && s.pressed]}>
          <Icon name="ellipsis-vertical" size={18} color={C.ink2} />
        </Pressable>
      ) : null}
    </View>
  );
}

// S15P31E109-932: 아직 저장 안 된 영상 한 줄(AI 판독 중 / 단계 확인하기 / 요리 영상 아님). 홈 진행 카드와 같은 곳을 연다
function ReadingLine({ x, onOpen }: { x: ReadingRow; onOpen: () => void }) {
  return (
    <Pressable onPress={onOpen} accessibilityRole="button" accessibilityLabel={`${x.dish}, ${x.chip.label}, ${x.sub}`}
      style={({ pressed }) => [s.card, s.row, pressed && s.pressed]}>
      <View style={[st.thumb, st.noThumb]}><Icon name="hourglass-outline" size={20} color={C.ink3} /></View>
      <View style={{ flex: 1, gap: 3 }}>
        <Text style={{ fontSize: 19, lineHeight: 25, fontWeight: "700", color: C.ink }} numberOfLines={2}>{x.dish}</Text>
        <Text style={{ fontSize: 16, color: C.ink2 }} numberOfLines={2}>{x.sub}</Text>
        <RewardChip chip={x.chip} />
      </View>
      <Icon name="chevron-forward" size={18} color={C.ink3} />
    </Pressable>
  );
}

const st = StyleSheet.create({
  // the phone's list: the page column (theme s.page) without its gap, which would also open between the rows and their header
  page: { paddingHorizontal: 20, paddingTop: 8, width: "100%", maxWidth: 520, alignSelf: "center" },
  stat: { flex: 1, alignItems: "center", gap: 2 },
  statLine: { borderLeftWidth: 1, borderLeftColor: C.line },
  statV: { fontSize: 24, fontWeight: "700", color: C.ink },
  statK: { fontSize: 15, color: C.ink2 },
  gear: { width: 48, height: 48, alignItems: "center", justifyContent: "center", marginRight: -8 },
  pts: { flexDirection: "row", alignItems: "center", gap: 12, backgroundColor: C.brandSoft, borderRadius: 18, paddingVertical: 16, paddingHorizontal: 18 },
  ptsLabel: { fontSize: 15, fontWeight: "600", color: C.ink2 },
  ptsAmt: { fontSize: 30, fontWeight: "700", color: C.brandInk, letterSpacing: -0.5 },
  ptsBtn: { minHeight: 56, borderRadius: 14, backgroundColor: C.card, paddingHorizontal: 14, paddingVertical: 6, justifyContent: "center" },
  fold: { minHeight: 56, borderWidth: 1, borderColor: C.line, borderRadius: 14, backgroundColor: C.card, flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 16 },
  search: { backgroundColor: C.card, borderWidth: 1, borderColor: C.line, borderRadius: 14, paddingHorizontal: 12, height: 46, gap: 8 },
  searchInput: { flex: 1, fontSize: 15, color: C.ink, height: 44, outlineStyle: "none" } as object,
  more3: { width: 48, height: 48, alignItems: "center", justifyContent: "center" },
  yearBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  months: { flexDirection: "row", flexWrap: "wrap" },
  monthCell: { width: "25%", padding: 4 },
  month: { height: 56, borderRadius: 12, backgroundColor: C.sunk, alignItems: "center", justifyContent: "center", gap: 2 },
  menuRow: { height: 52, gap: 12, paddingHorizontal: 4, borderRadius: 10 },
  menuText: { fontSize: 16, fontWeight: "600", color: C.ink },
  // a white track on the pale orange card read as a stray white line when empty (진미리 -378): a tinted track instead
  lvbar: { height: 8, borderRadius: 4, backgroundColor: "rgba(201,68,13,0.14)", overflow: "hidden", marginVertical: 4 },
  lvfill: { height: 8, borderRadius: 4, backgroundColor: C.brand },
  onPhoto: { fontWeight: "700", color: "#fff", textShadowColor: "rgba(0,0,0,.6)", textShadowRadius: 3 },
  // same tinted track as the level bar: an empty pale line read as a stray rule (진미리 -378)
  pbar: { height: 6, borderRadius: 3, backgroundColor: "rgba(201,68,13,0.14)", overflow: "hidden" },
  pfill: { height: 6, borderRadius: 3, backgroundColor: C.brand },
  badge: { width: 100, alignItems: "center", gap: 3, paddingVertical: 4 },
  rank: { alignItems: "center", gap: 2, paddingLeft: 8 },
  stats: { flexDirection: "row", paddingVertical: 12, borderTopWidth: 1, borderBottomWidth: 1, borderColor: C.line },
  cal: { flexDirection: "row", flexWrap: "wrap" },
  day: { width: `${100 / 7}%`, alignItems: "center", paddingVertical: 4 },
  // square day cell: the dish photos are landscape, and a 3:4 poster cut away more than half of each (진미리, -390);
  // empty days keep only the number
  cell: { width: "92%", aspectRatio: 1, borderRadius: 8, overflow: "hidden" },
  date: { position: "absolute", top: 4, left: 6, fontSize: 12, color: C.ink2 },
  // S15P31E109-965: today / the open day; a cooked day with no photo is the plate cell (same look as a record with no photo in the list)
  ring: { borderWidth: 2, borderColor: C.brand },
  dateNow: { fontWeight: "700", color: C.brandInk },
  plain: { backgroundColor: C.sunk, alignItems: "center", justifyContent: "center" },
  shadeTop: { position: "absolute", left: 0, right: 0, top: 0, height: 24, backgroundColor: "rgba(0,0,0,.22)" },
  more: { position: "absolute", right: 3, bottom: 3, fontSize: 11, fontWeight: "700", color: "#fff", backgroundColor: "rgba(0,0,0,.55)", borderRadius: 6, paddingHorizontal: 4, overflow: "hidden" },
  follow: { fontSize: 15, lineHeight: 21, fontWeight: "700", color: C.brandInk },
  thumb: { width: 56, height: 56, borderRadius: 10 },
  noThumb: { backgroundColor: C.sunk, alignItems: "center", justifyContent: "center" },
  medal: { width: 52, height: 52, borderRadius: 26, alignItems: "center", justifyContent: "center" },
  lock: { position: "absolute", right: -2, bottom: -2, width: 20, height: 20, borderRadius: 10, backgroundColor: C.ink3, borderWidth: 2, borderColor: C.card, alignItems: "center", justifyContent: "center" },
});
