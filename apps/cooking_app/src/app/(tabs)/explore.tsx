// 둘러보기: the search box, then one big row per video in the chosen order (5060, S15P31E109-507 D7-B).
// S15P31E109-889: the fixed "오늘의 영상" card on top is gone; every video, the first one too, follows the sort order.
// S15P31E109-892: the list is a FlatList, a 맨 위로 button shows after two screens, and the list is where it was left when a video is opened and closed.
// S15P31E109-902: the category chips are off the screen until there are enough videos to sort into them; lib/dishkind.ts and its test stay.
// S15P31E109-922: no sort menu any more; the list is always the newest first (the server's "base" order, then id), 20 at a time by cursor.
// S15P31E109-912: the videos are the server's feed now (other participants' AI-split cooking videos and the team videos that left the app), 20 at a
// time by cursor: the next 20 are asked for when the end is near (onEndReached). Login is needed; a signed-out phone gets a login prompt instead of
// the list. States: first load (skeleton rows), empty, failure with retry, a "더 불러오지 못했어요 · 다시" row at the end, pull to refresh, and offline the
// last first page kept on the phone (without its videos). My own records are in 내 요리 (a link at the top); a feed item of mine says "내 기록".
// The rules (pages, merging, failures, the saved page) are in lib/explorelist.ts; the requests in lib/feedsvc.ts.
// S15P31E109-974: deleting a record of mine used to leave its card here until pull to refresh (the list is kept in this module and not asked for again).
// Now a list that shows a card of mine is emptied and its first page asked for again, after the server has been told of the deletion.
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, FlatList, Keyboard, Platform, Pressable, RefreshControl, StyleSheet, Text, TextInput, useWindowDimensions, View, type ListRenderItemInfo, type NativeScrollEvent, type NativeSyntheticEvent } from "react-native";
import { Image } from "expo-image";
import { SafeAreaView } from "react-native-safe-area-context";
import { ClampText } from "../../components/ClampText";
import { Button, Chef, Icon, toast } from "../../components/ui";
import * as Auth from "../../lib/auth";
import { isNoLogin } from "../../lib/authcore";
import { mmss } from "../../lib/domain";
import { canRestore, emptyList, feedFailure, forgetMine, freshView, gotPage, isRestored, onMineDeleted, pageFailed, pageKey, savedLine, searchSaved, shouldLoad, showToTop, waitForDeletes, type FeedCard, type FeedList, type SortKey } from "../../lib/explorelist";
import { feedPage, savedFirstPage } from "../../lib/feedsvc";
import { C, s } from "../../lib/theme";
import { useTabSpace } from "../../lib/tabspace";
import { useTabBack } from "../../lib/useTabBack";

// S15P31E109-886: a name longer than DISH_SHOWN characters is cut there and opened by 더보기 (a dish name takes up to 30; in the two-column
// layout the text column is only about 100 wide, so it is cut sooner); the search box takes SEARCH_MAX
const DISH_SHOWN = 22, DISH_SHOWN_WIDE = 10, SEARCH_MAX = 30;
// the search is sent this long after the last key press
const SEARCH_WAIT_MS = 300;

// S15P31E109-892: where the list was left. The tab screen stays mounted while a video is open on top of it, but a browser may forget how far a
// hidden list was scrolled, and a screen that is mounted again starts empty: so the place, and (-912) the pages already had, are kept here.
const left = freshView();

// a cover from the server: its signed address expires and the internet may be gone, so a cover that cannot be drawn is the icon, never an empty box.
// S15P31E109-916: the signed address changes every 15 minutes (-912) while the picture does not, so the picture is kept on the phone under the
// video's id: a list loaded again with new addresses draws the kept pictures instead of downloading every cover again.
function Thumb({ id, uri }: { id: string; uri: string | undefined }) {
  const [bad, setBad] = useState<string | null>(null);
  if (!uri || bad === uri) return <View style={st.noCover}><Icon name="restaurant-outline" size={26} color={C.ink3} /></View>;
  return <Image source={{ uri, cacheKey: `feed-cover:${id}` }} style={st.fill} contentFit="cover" cachePolicy="memory-disk" transition={120} onError={() => setBad(uri)} />;
}

// 5060 D7-B (S15P31E109-507): one big row per video so the dish name and length read at a glance;
// two rows side by side from 600 wide (Fold inner)
function VideoRow({ c, wide, onOpen }: { c: FeedCard; wide: boolean; onOpen: (c: FeedCard) => void }) {
  const by = c.mine ? "내 기록" : c.by;
  return (
    <Pressable style={({ pressed }) => [st.row, wide && st.rowWide, pressed && s.pressed]} onPress={() => onOpen(c)} accessibilityRole="button"
      accessibilityLabel={`${c.dish}, ${by}, ${c.steps.length}단계, ${mmss(c.duration)}`}>
      <View style={st.thumb}>
        <Thumb id={c.key} uri={typeof c.cover === "string" ? c.cover : undefined} />
        <Text style={st.dur}>{mmss(c.duration)}</Text>
      </View>
      <View style={{ flex: 1, gap: 3 }}>
        {/* S15P31E109-886 (진미리: 글자 수 제한·더보기): a long name is cut after a few characters, 더보기 opens the rest */}
        <ClampText style={st.dish} text={c.dish} limit={wide ? DISH_SHOWN_WIDE : DISH_SHOWN} lines={2} />
        <Text style={st.sub}>{by} · {c.steps.length}단계 · {mmss(c.duration)}{c.follows ? ` · ${c.follows}명 따라 함` : ""}</Text>
      </View>
    </Pressable>
  );
}

// the first load: three grey rows where the videos will be (no spinner that could turn for ever; the request gives up after 15 s)
const Skeleton = () => (
  <View style={{ width: "100%" }} accessibilityLabel="영상 목록을 불러오는 중" accessible>
    {[0, 1, 2].map((i) => (
      <View key={i} style={st.row}>
        <View style={st.thumb} />
        <View style={{ flex: 1, gap: 8 }}><View style={[st.bone, { width: "70%" }]} /><View style={[st.bone, { width: "45%" }]} /></View>
      </View>
    ))}
  </View>
);

export default function Explore() {
  const tabSpace = useTabSpace();   // -510: clear the floating tab bar on phones with a navigation bar
  const router = useRouter();
  useTabBack("explore");   // S15P31E109-891: the back key goes to 홈 (not to the tab visited before)
  // -912: the feed needs a login. null while that is being looked up (the phone keeps it in secure storage)
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  useFocusEffect(useCallback(() => { Auth.hasLogin().then(setSignedIn, () => setSignedIn(false)); }, []));
  const [q, setQ] = useState(left.q);
  // the search goes to the server a moment after the last key press (spaces are ignored: "김치 우동" = "김치우동")
  const [asked, setAsked] = useState(left.q);
  useEffect(() => { const t = setTimeout(() => setAsked(q), SEARCH_WAIT_MS); return () => clearTimeout(t); }, [q]);
  const [focus, setFocus] = useState(false);
  // S15P31E109-922: one order only, the server's newest first ("base"); the other sorts stay in lib/explorelist.ts for the server API
  const sort: SortKey = "base";
  const { width } = useWindowDimensions();
  const wide = width >= 600;
  const watch = (c: FeedCard) => { Keyboard.dismiss(); router.push({ pathname: "/watch/[key]", params: { key: c.key } }); };

  // ---- the server's pages (S15P31E109-912) ----
  const [list, setListState] = useState<FeedList>(left.list);
  const setList = (f: (l: FeedList) => FeedList) => { left.list = f(left.list); setListState(left.list); };
  const gen = useRef(0);   // a newer first page makes the answers to older requests worthless
  const load = async (first: boolean, srt: SortKey, query: string) => {
    if (!first && !shouldLoad(left.list)) return;
    const key = pageKey(srt, query);
    const refreshing = first && left.list.key === key && left.list.rows.length > 0 && left.list.savedAt === undefined;
    const n = first ? ++gen.current : gen.current;
    const cursor = first ? null : left.list.cursor;
    setList((l) => (first && l.key !== key ? { ...emptyList(key), loading: "first" } : { ...l, loading: first ? "first" : "more", moreFailed: false }));
    try {
      // S15P31E109-974: a deletion made here reaches the server first (at most a few seconds), or this answer could still list the deleted record
      await waitForDeletes();
      if (n !== gen.current || left.list.key !== key) return;
      const page = await feedPage(srt, query, cursor);
      if (n !== gen.current || left.list.key !== key) return;
      setList((l) => gotPage(l, page, first));
    } catch (e) {
      if (n !== gen.current || left.list.key !== key) return;
      // no login token: a signed-out phone gets the login prompt; a signed-in one is offline (its token cannot be renewed without a connection)
      if (isNoLogin(e) && !(await Auth.hasLogin().catch(() => false))) { setList((l) => ({ ...l, loading: null })); setSignedIn(false); return; }
      const f = feedFailure(e);
      // pulled to refresh and it failed: the rows already had stay, the reason is told
      if (refreshing) { setList((l) => ({ ...l, loading: null })); toast(f.title, { sub: f.hint, tone: "error" }); return; }
      const saved = first && f.kind === "offline" ? await savedFirstPage() : null;
      if (n !== gen.current) return;
      setList((l) => pageFailed(l, f, first, saved ? { at: saved.at, rows: searchSaved(saved.rows, query) } : null));
    }
  };
  // S15P31E109-974: how many times a deleted record of mine emptied the list (the effect after `toTop`); the effect below asks for the first page again each time
  const [forgot, setForgot] = useState(0);
  // a different search or sort is a different list: its first page, at the top. The same list (a screen mounted again) is not asked for again.
  useEffect(() => {
    if (!signedIn) return;
    const l = left.list;
    const fresh = l.key !== pageKey(sort, asked) || (!l.rows.length && !l.done && !l.failed && !l.loading);
    if (fresh) void load(true, sort, asked);
  }, [signedIn, sort, asked, forgot]); // eslint-disable-line react-hooks/exhaustive-deps
  const loadMore = () => { void load(false, sort, asked); };
  const retry = () => { void load(true, sort, asked); };
  const rows = list.rows;
  const offline = list.savedAt !== undefined;

  // ---- the place in the list (S15P31E109-892) ----
  const listRef = useRef<FlatList<FeedCard>>(null);
  const focused = useRef(true);
  // a place left before this screen was mounted again, still to be put back (asked for again as the list grows; given up at the first drag or after 4 s)
  const waiting = useRef(left.offset > 0);
  const size = useRef({ view: 0, content: 0 });
  const [toTop, setToTop] = useState(false);
  // S15P31E109-974: a record of mine was deleted (lib/feedsvc.ts afterRecordDeleted). The list kept in `left` may show its card, which the server has already
  // dropped, so a list that shows a card of mine (or is being asked for) is forgotten and the effect above asks for its first page again. A list with none of
  // mine is left alone: a deleted record is always mine. The place in the list goes too, and an answer still on its way was asked for before the deletion.
  useEffect(() => onMineDeleted(() => {
    const next = forgetMine(left.list);
    if (!next) return;
    gen.current++;
    left.offset = 0;
    setToTop(false);
    setList(() => next);
    setForgot((n) => n + 1);
  }), []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { Object.assign(left, { q, sort }); }, [q, sort]);
  useEffect(() => { const t = setTimeout(() => { waiting.current = false; }, 4000); return () => clearTimeout(t); }, []);
  // two columns and one column are different lists (numColumns cannot change in place, so the list is made again): the old place means nothing
  const wasWide = useRef(wide);
  useEffect(() => { if (wasWide.current !== wide) { wasWide.current = wide; left.offset = 0; setToTop(false); } }, [wide]);
  // A list made again knows only the rows it has drawn (the rest of its height is an estimate), so the first ask may fall short; the place is asked
  // for again each time the content grows, and counts as put back when the list is there (track below)
  const settle = () => {
    if (waiting.current && canRestore(left.offset, size.current.content, size.current.view)) listRef.current?.scrollToOffset({ offset: left.offset, animated: false });
  };
  // the web hides a screen that is not in view (display: none) and some browsers forget how far a hidden list was scrolled (Chrome keeps it):
  // when the tab is in view again, the list goes back to where it was left. The phone keeps the offset itself; the same offset sets nothing there.
  // The place is taken as the tab comes back, so an offset a browser reports for a list it has just shown again cannot replace it.
  useFocusEffect(useCallback(() => {
    focused.current = true;
    const at = left.offset;
    const frame = requestAnimationFrame(() => { if (at > 0 && !waiting.current) { left.offset = at; listRef.current?.scrollToOffset({ offset: at, animated: false }); } });
    return () => { focused.current = false; cancelAnimationFrame(frame); };
  }, []));
  const track = (e: NativeSyntheticEvent<NativeScrollEvent>) => {
    // a hidden tab may report the offset the browser reset, and a place still to be put back must not be written over before the list is there
    if (!focused.current) return;
    const { contentOffset, layoutMeasurement } = e.nativeEvent;
    if (waiting.current) { if (!isRestored(left.offset, contentOffset.y)) return; waiting.current = false; }
    left.offset = contentOffset.y;
    setToTop(showToTop(contentOffset.y, layoutMeasurement.height));
  };
  // a different search or sort is a different list: back to the top (its first page is asked for by the effect above)
  const refine = () => { left.offset = 0; listRef.current?.scrollToOffset({ offset: 0, animated: false }); };


  // an element, not a component made on the spot: the search box keeps its focus (and the keyboard) while the list under it changes
  const header = (
    <View style={{ gap: 14, paddingBottom: 10 }}>
      <Text style={s.title}>둘러보기</Text>
      <View style={[s.input, s.row, { gap: 8 }, focus && { borderColor: C.brand }]}>
        <Icon name="search" size={18} color={C.ink3} />
        <TextInput value={q} onChangeText={(t) => { setQ(t); refine(); }} onSubmitEditing={() => { setAsked(q); Keyboard.dismiss(); }} placeholderTextColor={C.hint} placeholder="요리 이름 찾기" style={[{ flex: 1, fontSize: 15, color: C.ink, minHeight: 44, paddingVertical: 0, textAlignVertical: "center" }, Platform.OS === "web" && ({ outlineStyle: "none" } as object)]} accessibilityLabel="요리 이름 찾기" maxLength={SEARCH_MAX} returnKeyType="search" onFocus={() => setFocus(true)} onBlur={() => setFocus(false)} />
        {q ? <Pressable style={({ pressed }) => [pressed && s.pressed]} onPress={() => { setQ(""); refine(); }} accessibilityLabel="지우기" hitSlop={8}><Icon name="close-circle" size={18} color={C.ink3} /></Pressable> : null}
      </View>

      {q !== asked || list.loading === "first" ? <View style={s.row} accessibilityRole="progressbar" accessibilityLabel="검색 결과를 불러오는 중"><ActivityIndicator size="small" color={C.brand} /><Text style={s.small}>검색 결과를 불러오고 있어요</Text></View> : null}

      {/* -912: my own records are in 내 요리 (the feed shows the ones the AI split, to everyone, marked 내 기록) */}
      <Text style={st.mine} onPress={() => router.navigate("/me")} accessibilityRole="link">내 기록은 내 요리 탭에서 볼 수 있어요 ›</Text>

      {/* -912: offline, the last list kept on this phone, said plainly (not shown as if it were the server's list now) */}
      {offline ? (
        <View style={st.notice} accessibilityRole="alert">
          <Icon name="cloud-offline-outline" size={18} color={C.brandInk} />
          <Text style={st.noticeText}>{savedLine(list.savedAt!)}</Text>
          <Text style={st.noticeRetry} onPress={retry} accessibilityRole="button">다시 시도</Text>
        </View>
      ) : null}

      <Text style={[s.h2, { marginTop: 4 }]}>모두의 요리 영상</Text>
    </View>
  );

  // no rows: still asking (grey rows), why it failed (with a retry), the search found nothing, or there is no video yet. The header stays.
  const failed = list.failed;
  const empty = list.loading === "first" || (!list.done && !failed) ? <Skeleton /> : failed ? (
    <View style={st.center}>
      <Chef mood="worried" size={64} ground />
      <Text style={st.centerTitle}>{failed.title}</Text>
      <Text style={[s.small, { textAlign: "center" }]}>{failed.hint}</Text>
      {failed.kind === "login" && Auth.loginSupported ? <Button small title="로그인하기" icon="log-in-outline" onPress={() => router.push({ pathname: "/login", params: { next: "/explore" } })} />
        : <Button small title="다시 시도" icon="refresh" onPress={retry} />}
    </View>
  ) : q.trim() ? (
    <View style={st.center}>
      <Chef mood="worried" size={64} ground />
      <Text style={st.centerTitle}>검색한 요리 영상은 아직 없어요</Text>
      <Text style={[s.small, { textAlign: "center" }]}>{offline ? "오프라인이라 받아 둔 목록 안에서만 찾았어요." : "다른 이름으로 검색하거나 직접 요리를 찍어 보세요."}</Text>
      <Button small title="요리 찍기" icon="play" onPress={() => router.push("/capture")} />
    </View>
  ) : (
    <View style={st.center}>
      <Text style={[s.body, { textAlign: "center" }]}>아직 올라온 요리 영상이 없어요.</Text>
      <Text style={[s.small, { textAlign: "center" }]}>AI로 나눈 요리 영상이 둘러보기에 보여요.</Text>
      <Button small title="요리 찍기" icon="play" onPress={() => router.push("/capture")} />
    </View>
  );

  // the end of the list: the next page on its way, a failed next page (the rows had stay, one tap asks again), or everything seen
  const endLine = !rows.length ? null : list.loading === "more" ? <Text style={st.end}>더 불러오는 중…</Text>
    : list.moreFailed ? (
      <Pressable onPress={() => { setList((l) => ({ ...l, moreFailed: false })); loadMore(); }} accessibilityRole="button" style={({ pressed }) => [st.moreFail, pressed && s.pressed]}>
        <Text style={st.moreFailText}>더 불러오지 못했어요 · <Text style={{ color: C.brandInk, fontWeight: "700" }}>다시</Text></Text>
      </Pressable>
    ) : list.done && !offline ? <Text style={st.end}>모든 영상을 다 봤어요</Text> : null;
  // S15P31E109-925 (SM-F971N, vc3): at the bottom the last video sat half under the floating tab bar and "모든 영상을 다 봤어요" never showed.
  // The room for the bar is a real cell at the end of the list now (not the content padding, which the pull-to-refresh wrapper on Android
  // did not leave below the rows), and the list is held to the screen's height (flex: 1).
  const end = <View>{endLine}<View style={{ height: tabSpace }} /></View>;

  // -912: signed out (or not yet known): no list, the reason and the way in
  if (signedIn !== true) {
    return (
      <SafeAreaView style={s.screen} edges={["top"]}>
        <View style={[st.page, { gap: 14 }]}>
          <Text style={s.title}>둘러보기</Text>
          {signedIn === null ? <Skeleton /> : (
            <View style={[s.card, st.center]}>
              <Chef mood="joy" size={78} ground />
              <Text style={st.centerTitle}>로그인하면 다른 참여자의{"\n"}요리 영상을 볼 수 있어요</Text>
              <Text style={[s.small, { textAlign: "center" }]}>참여자들이 AI로 단계를 나눈 요리 영상이 모여 있어요.</Text>
              {Auth.loginSupported ? <Button title="로그인하기" icon="log-in-outline" onPress={() => router.push({ pathname: "/login", params: { next: "/explore" } })} /> : null}
              <Text style={st.mine} onPress={() => router.navigate("/me")} accessibilityRole="link">내 기록은 내 요리 탭에서 볼 수 있어요 ›</Text>
            </View>
          )}
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={s.screen} edges={["top"]}>
      <FlatList
        ref={listRef}
        // numColumns cannot change while a list is up, so the two layouts are two lists
        key={wide ? "wide" : "narrow"}
        data={rows}
        keyExtractor={(c) => c.key}
        renderItem={({ item }: ListRenderItemInfo<FeedCard>) => <VideoRow c={item} wide={wide} onOpen={watch} />}
        numColumns={wide ? 2 : 1}
        columnWrapperStyle={wide ? st.cols : undefined}
        ListHeaderComponent={header}
        ListHeaderComponentStyle={st.headerCell}
        ListEmptyComponent={empty}
        ListFooterComponent={end}
        style={st.list}
        contentContainerStyle={st.page}
        // the search box stays usable: one tap on a row even while the keyboard is up
        keyboardShouldPersistTaps="handled"
        // the next 20 from the server when the end is a screen away (shouldLoad lets one request go at a time)
        onEndReached={loadMore}
        onEndReachedThreshold={1}
        // pull down to ask for the first page again
        refreshControl={<RefreshControl refreshing={list.loading === "first" && rows.length > 0} onRefresh={retry} tintColor={C.brand} colors={[C.brand]} />}
        // only a screen or two of rows is drawn at a time: the list can grow long without every thumbnail being kept
        initialNumToRender={10}
        windowSize={7}
        maxToRenderPerBatch={8}
        onScroll={track}
        onScrollEndDrag={track}
        onMomentumScrollEnd={track}
        onScrollBeginDrag={() => { waiting.current = false; }}
        onLayout={(e) => { size.current.view = e.nativeEvent.layout.height; settle(); }}
        onContentSizeChange={(_w, h) => { size.current.content = h; settle(); }}
      />
      {/* S15P31E109-892: after about two screens down, one tap goes back to the search box */}
      {toTop ? (
        <View pointerEvents="box-none" style={[st.toTopWrap, { bottom: tabSpace - 18 }]}>
          <Pressable onPress={() => listRef.current?.scrollToOffset({ offset: 0, animated: true })} accessibilityRole="button" accessibilityLabel="맨 위로" style={({ pressed }) => [st.toTop, pressed && s.pressedCard]}>
            <Icon name="arrow-up" size={18} color={C.brandInk} />
            <Text style={st.toTopText}>맨 위로</Text>
          </Pressable>
        </View>
      ) : null}
    </SafeAreaView>
  );
}

const st = StyleSheet.create({
  // the page column of the other tabs (theme s.page) without its gap: a gap between a list's rows would also open between its parts
  page: { paddingHorizontal: 20, paddingTop: 8, width: "100%", maxWidth: 520, alignSelf: "center" },
  // the sort menu hangs down over the first rows: the header cell is drawn after them (a later row would otherwise cover the menu and take its taps)
  headerCell: { zIndex: 10 },
  // S15P31E109-925: the list is as tall as the screen under the status bar, so its end can be scrolled into view
  list: { flex: 1 },
  cols: { justifyContent: "space-between" },
  // the bottom room keeps the last line clear of the 맨 위로 button when the list is scrolled to its end
  end: { fontSize: 15, lineHeight: 22, color: C.ink2, textAlign: "center", paddingTop: 24, paddingBottom: 56 },
  moreFail: { alignItems: "center", minHeight: 44, justifyContent: "center", paddingTop: 16, paddingBottom: 56 },
  moreFailText: { fontSize: 15, lineHeight: 22, color: C.ink2, textAlign: "center" },
  center: { width: "100%", alignItems: "center", gap: 8, paddingVertical: 16 },
  centerTitle: { fontSize: 16, fontWeight: "700", color: C.ink, textAlign: "center" },
  mine: { fontSize: 14, fontWeight: "600", color: C.brandInk },
  notice: { flexDirection: "row", alignItems: "center", gap: 8, padding: 12, borderRadius: 14, backgroundColor: C.brandSoft },
  noticeText: { flex: 1, fontSize: 14, lineHeight: 20, color: C.brandInk },
  noticeRetry: { fontSize: 14, fontWeight: "700", color: C.brandInk, paddingVertical: 8 },
  bone: { height: 14, borderRadius: 7, backgroundColor: C.sunk },
  toTopWrap: { position: "absolute", left: 0, right: 0, alignItems: "center", zIndex: 20 },
  toTop: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 44, paddingHorizontal: 18, borderRadius: 999, backgroundColor: C.card, borderWidth: 1, borderColor: C.line,
    shadowColor: "#2b1d14", shadowOpacity: 0.14, shadowRadius: 10, shadowOffset: { width: 0, height: 4 }, elevation: 4 },
  toTopText: { fontSize: 15, fontWeight: "700", color: C.brandInk },
  // RN web kept an Image at its file size unless width/height were set, which left the picture half black (kept for expo-image too)
  fill: { position: "absolute", left: 0, top: 0, width: "100%", height: "100%" },
  noCover: { position: "absolute", left: 0, top: 0, width: "100%", height: "100%", alignItems: "center", justifyContent: "center" },
  row: { width: "100%", flexDirection: "row", alignItems: "center", gap: 14, minHeight: 112, paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: C.line },
  rowWide: { width: "48.5%" },
  thumb: { width: 120, height: 92, borderRadius: 14, overflow: "hidden", backgroundColor: C.sunk },
  sub: { fontSize: 16, lineHeight: 22, color: C.ink2 },
  dur: { position: "absolute", right: 7, bottom: 7, backgroundColor: "rgba(0,0,0,.66)", color: "#fff", fontSize: 14, fontWeight: "700", paddingHorizontal: 6, paddingVertical: 2, borderRadius: 6, overflow: "hidden" },
  dish: { fontSize: 19, lineHeight: 25, fontWeight: "700", color: C.ink },
  menu: { position: "absolute", right: 0, top: 26, width: 168, paddingVertical: 6, borderRadius: 14, borderWidth: 1, borderColor: C.line, backgroundColor: C.card,
    shadowColor: "#2b1d14", shadowOpacity: 0.08, shadowRadius: 16, shadowOffset: { width: 0, height: 6 }, elevation: 4 },
  menuItem: { flexDirection: "row", alignItems: "center", minHeight: 44, paddingHorizontal: 14 },
});
