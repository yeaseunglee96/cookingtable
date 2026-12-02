// S15P31E109-892·912: 둘러보기 목록. 서버 피드를 20개씩 받는 무한 스크롤, "맨 위로"가 나오는 자리, 영상을 보고 돌아왔을 때 보던 자리 되살리기(lib/explorelist.ts).
// 숫자 규칙은 값으로 확인하고, 화면(app/(tabs)/explore.tsx)은 기기 없이 그려지지 않으므로 소스 글자로 확인한다
// (tests/scopecleanup.test.ts, tests/editscreen883.test.ts 와 같은 방식).
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import {
  absolute, cachesFirstPage, cacheText, canRestore, emptyList, FEED_CACHE_KEY, FEED_Q_MAX, FEED_SORTS, feedFailure, feedPath, forgetKept, freshView, gotPage, hasMore,
  isRestored, keepCards, keptCard, keptOrigin, FEED_PAGE_SIZE, mergePage, nextShown, offlineCard, originOf, PAGE_SIZE, pageFailed, pageKey, parsePage, readCache, rowsShown, savedLine,
  searchSaved, shouldLoad, showToTop, TOP_AFTER_SCREENS, urlStale, type FeedList, type SortKey,
} from "../src/lib/explorelist";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
const code = (text: string) => text.replace(/\/\*[\s\S]*?\*\//g, "").split("\n").map((l) => l.replace(/(^|\s)\/\/.*$/, "$1")).join("\n");   // the notes name the old way too

test("20개씩: 처음 20개, 끝에 닿을 때마다 20개씩 더, 목록이 끝나면 멈춘다", () => {
  assert.equal(PAGE_SIZE, 20);
  assert.equal(FEED_PAGE_SIZE, 10, "S15P31E109-927: 둘러보기는 10개씩");
  const rows = Array.from({ length: 45 }, (_, i) => i);
  let shown = PAGE_SIZE;
  assert.deepEqual(rowsShown(rows, shown), rows.slice(0, 20));
  assert.equal(hasMore(shown, rows.length), true);
  shown = nextShown(shown, rows.length);
  assert.equal(shown, 40);
  assert.deepEqual(rowsShown(rows, shown), rows.slice(0, 40));
  assert.equal(hasMore(shown, rows.length), true);
  shown = nextShown(shown, rows.length);
  assert.equal(shown, 60);
  assert.deepEqual(rowsShown(rows, shown), rows, "the last page has the 5 left");
  assert.equal(hasMore(shown, rows.length), false, "everything is drawn: 모든 영상을 다 봤어요");
  assert.equal(nextShown(shown, rows.length), shown, "nothing more to add leaves the number alone, so the screen does not draw again");
});

test("짧은 목록·빈 목록·딱 20개는 더 그릴 것이 없다", () => {
  assert.deepEqual(rowsShown([], 20), []);
  assert.equal(hasMore(20, 0), false);
  const nine = Array.from({ length: 9 }, (_, i) => i);
  assert.deepEqual(rowsShown(nine, 20), nine);
  assert.equal(hasMore(20, 9), false);
  assert.equal(nextShown(20, 9), 20);
  const twenty = Array.from({ length: 20 }, (_, i) => i);
  assert.equal(rowsShown(twenty, 20).length, 20);
  assert.equal(hasMore(20, 20), false, "exactly 20: the end message shows at once");
  assert.equal(hasMore(20, 21), true);
  assert.equal(nextShown(20, 21), 40);
});

test("개수가 이상한 값이어도 처음 20개부터 그린다", () => {
  const rows = Array.from({ length: 50 }, (_, i) => i);
  for (const bad of [0, -5, NaN, Infinity * 0, 7.9]) assert.equal(rowsShown(rows, bad).length, 20, String(bad));
  assert.equal(rowsShown(rows, 33.7).length, 33);
});

test("맨 위로: 화면 높이의 2배 넘게 내려가면 나오고, 화면 높이를 아직 모르면 나오지 않는다", () => {
  assert.equal(TOP_AFTER_SCREENS, 2);
  assert.equal(showToTop(0, 800), false);
  assert.equal(showToTop(799, 800), false, "one screen down");
  assert.equal(showToTop(1599, 800), false);
  assert.equal(showToTop(1600, 800), true, "two screens down");
  assert.equal(showToTop(9000, 800), true);
  assert.equal(showToTop(9000, 0), false, "no screen height yet");
});

test("보던 자리 되살리기: 자리가 있고 목록이 화면 높이와 내용을 가졌을 때 부탁하고, 그 자리에 닿으면 끝난다", () => {
  assert.equal(canRestore(0, 5000, 800), false, "nothing to put back");
  assert.equal(canRestore(3000, 0, 800), false, "no content yet");
  assert.equal(canRestore(3000, 800, 800), false, "nothing to scroll in yet");
  assert.equal(canRestore(3000, 3500, 800), true, "a list made again is an estimate that grows: ask now, ask again as it grows");
  assert.equal(canRestore(3000, 9000, 800), true);
  assert.equal(canRestore(3000, 9000, 0), false, "no screen height yet");
  // the ask is repeated until the list is at the place: a short fall (the content was shorter than the place) is not the place
  assert.equal(isRestored(3100, 0), false);
  assert.equal(isRestored(3100, 2972), false, "clamped to the end of an estimate that was too short");
  assert.equal(isRestored(3100, 3098), true, "a pixel or two short is the same place");
  assert.equal(isRestored(3100, 3100), true);
  assert.equal(isRestored(3100, 3500), true);
});

test("되살리는 동안 목록이 자라는 모습: 어림이 짧아도 자랄 때마다 다시 부탁해 결국 그 자리에 닿는다", () => {
  // the content of a list made again with 60 rows: the first sizes are estimates (too short for the place), the real height comes as rows are drawn
  const place = 3100, view = 844;
  let at = 0, asked = 0;
  for (const content of [1798, 3364, 3816, 5200, 7093]) {
    if (isRestored(place, at)) break;
    if (!canRestore(place, content, view)) continue;
    asked++;
    at = Math.min(place, content - view);   // what the list does with scrollToOffset: it goes as far as its content allows
  }
  assert.equal(at, place);
  assert.ok(asked >= 2, "one ask was not enough, as seen on the web build");
});

test("기억하는 모습은 처음엔 빈 검색·올린 순·맨 위·빈 서버 목록이고, 부를 때마다 새 값이다", () => {
  assert.deepEqual(freshView(), { q: "", sort: "base", offset: 0, list: emptyList() });
  assert.notEqual(freshView(), freshView(), "the screen writes into its own copy");
  assert.notEqual(freshView().list, freshView().list);
});

// ---- 서버 피드 (S15P31E109-912) ----
const ORIGIN = "https://k15e109.p.ssafy.io";
const item = (id: string, more: Record<string, unknown> = {}) => ({
  id, dish: `요리 ${id}`, by: "요리하는곰", duration: 216.0, portrait: false, letterbox: false,
  steps: [{ label: "웍 달구기", start: 0.0, end: 12.0 }, { label: "볶기", start: 12, end: 216 }], step_count: 2, follow_count: 3,
  cover_url: `/api/app/v1/feed/media/${id}.jpg?exp=1&sig=a`, video_url: `/api/app/v1/feed/media/${id}.mp4?exp=1&sig=a`, mine: false, ...more,
});
const page = (ids: string[], next: string | null, more: Record<string, unknown> = {}) => ({ items: ids.map((i) => item(i, more)), next_cursor: next, url_expires_at: "2026-11-17T06:15:00Z" });

test("피드 요청 주소: 20개씩, 정렬, 공백을 뺀 검색어(30자까지), 커서를 붙이고 빈 검색어·첫 쪽 커서는 보내지 않는다", () => {
  assert.equal(feedPath("base", "", null), "/feed/videos?limit=10&sort=base");
  assert.equal(feedPath("popular", " 김치 우동 ", "eyJ+/="), "/feed/videos?limit=10&sort=popular&q=%EA%B9%80%EC%B9%98%EC%9A%B0%EB%8F%99&cursor=eyJ%2B%2F%3D");
  assert.equal(feedPath("steps", "a".repeat(40), null), `/feed/videos?limit=10&sort=steps&q=${"a".repeat(FEED_Q_MAX)}`);
  assert.equal(feedPath("nope" as SortKey, "", null), "/feed/videos?limit=10&sort=base", "an unknown sort is sent as base");
  assert.deepEqual([...FEED_SORTS], ["base", "popular", "short", "steps"]);
  assert.equal(pageKey("short", "김치 우동"), pageKey("short", "김치우동"), "spaces do not make another list");
  assert.notEqual(pageKey("short", "김치"), pageKey("base", "김치"), "another sort is another list (its cursor is dropped)");
});

test("응답을 카드로: 상대 주소는 서버 주소 기준 절대 주소, 따라 한 수·내 기록·만료 시각을 담고 모양이 틀린 항목은 버린다", () => {
  assert.equal(originOf("https://k15e109.p.ssafy.io/api/app/v1"), ORIGIN);
  assert.equal(originOf("http://10.0.2.2:8080/api/app/v1/"), "http://10.0.2.2:8080");
  assert.equal(absolute(ORIGIN, "/api/x.mp4"), `${ORIGIN}/api/x.mp4`);
  assert.equal(absolute(ORIGIN + "/", "api/x.mp4"), `${ORIGIN}/api/x.mp4`);
  assert.equal(absolute(ORIGIN, "https://cdn.example/x.mp4"), "https://cdn.example/x.mp4");
  assert.equal(absolute(ORIGIN, null), undefined);
  const p = parsePage({ ...page(["f03c4a9ca", "u1"], "eyJ"), items: [item("f03c4a9ca", { by: "박재현", team: true }), item("u1", { mine: true, follow_count: undefined }), { id: "bad" }, item("", {}), item("z", { duration: 0 })] }, ORIGIN);
  assert.equal(p.next, "eyJ");
  assert.equal(p.expires, Date.parse("2026-11-17T06:15:00Z"));
  assert.deepEqual(p.cards.map((c) => c.key), ["f03c4a9ca", "u1"], "items without id, dish or length are dropped");
  assert.deepEqual(p.cards.map((c) => c.team), [true, false], "-912: the server marks team videos; the name (박재현) is not read for it");
  const [team, mine] = p.cards;
  assert.deepEqual(team.video, { uri: `${ORIGIN}/api/app/v1/feed/media/f03c4a9ca.mp4?exp=1&sig=a` });
  assert.equal(team.cover, `${ORIGIN}/api/app/v1/feed/media/f03c4a9ca.jpg?exp=1&sig=a`);
  assert.equal(team.by, "박재현", "the team member name stays as the server sends it");
  assert.equal(team.follows, 3);
  assert.deepEqual(team.steps, [{ label: "웍 달구기", start: 0, end: 12 }, { label: "볶기", start: 12, end: 216 }]);
  assert.equal(team.feed, true);
  assert.equal(mine.mine, true);
  assert.equal(mine.follows, 0);
  assert.equal(parsePage({ items: [], next_cursor: null }, ORIGIN).next, null);
  assert.deepEqual(parsePage(null, ORIGIN), { cards: [], next: null });
});

test("쪽 이어 붙이기: 같은 id는 먼저 받은 자리를 지키고, 끝(next_cursor=null)이면 더 부르지 않는다", () => {
  let l: FeedList = { ...emptyList(pageKey("popular", "")), loading: "first" };
  assert.equal(shouldLoad(l), false, "nothing yet: the first page is asked for by the screen, not by the end of the list");
  l = gotPage(l, parsePage(page(["a", "b", "c"], "c1"), ORIGIN), true);
  assert.deepEqual(l.rows.map((r) => r.key), ["a", "b", "c"]);
  assert.equal(l.cursor, "c1");
  assert.equal(l.done, false);
  assert.equal(shouldLoad(l), true);
  assert.equal(shouldLoad({ ...l, loading: "more" }), false, "onEndReached fired twice: one request");
  // popular: a video that moved between pages comes again; it stays where it was first seen
  l = gotPage({ ...l, loading: "more" }, parsePage(page(["c", "d", "a", "e"], null), ORIGIN), false);
  assert.deepEqual(l.rows.map((r) => r.key), ["a", "b", "c", "d", "e"]);
  assert.equal(l.done, true, "모든 영상을 다 봤어요");
  assert.equal(shouldLoad(l), false);
  assert.deepEqual(mergePage([{ key: "x" }], [{ key: "x" }, { key: "y" }, { key: "y" }]), [{ key: "x" }, { key: "y" }]);
  // a first page again (pull to refresh) replaces the rows
  l = gotPage(l, parsePage(page(["n"], "c9"), ORIGIN), true);
  assert.deepEqual(l.rows.map((r) => r.key), ["n"]);
  assert.equal(l.done, false);
});

test("실패: 첫 쪽은 이유와 다시 시도, 다음 쪽은 받은 줄을 두고 끝에 실패 줄, 실패 줄이 있으면 저절로 다시 부르지 않는다", () => {
  const offline = feedFailure(new TypeError("Network request failed"));
  assert.equal(offline.kind, "offline");
  assert.equal(feedFailure(new Error("fetch failed: x")).kind, "offline");
  assert.equal(feedFailure(Object.assign(new Error("timeout"), { status: 0 })).kind, "offline", "15 s without an answer");
  assert.equal(feedFailure(Object.assign(new Error("off"), { noLogin: true })).kind, "offline", "a signed-in phone cannot renew its token offline");
  assert.equal(feedFailure(Object.assign(new Error("x"), { status: 401 })).kind, "login");
  assert.equal(feedFailure(Object.assign(new Error("x"), { status: 403 })).kind, "login", "not a member: 가입 안내");
  assert.equal(feedFailure(Object.assign(new Error("x"), { status: 503 })).kind, "busy");
  assert.equal(feedFailure(Object.assign(new Error("x"), { status: 400, code: "cursor_mismatch" })).kind, "other");
  const had = gotPage(emptyList(), parsePage(page(["a", "b"], "c1"), ORIGIN), true);
  const more = pageFailed({ ...had, loading: "more" }, offline, false);
  assert.deepEqual(more.rows.map((r) => r.key), ["a", "b"], "the rows had stay");
  assert.equal(more.moreFailed, true);
  assert.equal(more.loading, null);
  assert.equal(shouldLoad(more), false, "the failed row waits for a tap");
  const first = pageFailed({ ...emptyList(), loading: "first" }, feedFailure(Object.assign(new Error("x"), { status: 500 })), true);
  assert.equal(first.failed?.kind, "busy");
  assert.deepEqual(first.rows, []);
  assert.equal(shouldLoad(first), false);
});

test("오프라인: 계정별로 보관한 첫 쪽을 받은 시각과 함께 보여 주고, 영상·표지 주소는 보관하지 않으며 다른 계정 것은 쓰지 않는다", () => {
  assert.equal(cachesFirstPage("base", ""), true);
  assert.equal(cachesFirstPage("base", "  "), true);
  assert.equal(cachesFirstPage("popular", ""), false);
  assert.equal(cachesFirstPage("base", "김치"), false);
  assert.equal(FEED_CACHE_KEY, "recipick-feed-v1");
  const rows = parsePage(page(["a", "b"], "c1"), ORIGIN).cards;
  const text = cacheText("acct-1", 1_700_000_000_000, rows);
  assert.ok(!text.includes("sig="), "no signed address is kept");
  const saved = readCache(text, "acct-1")!;
  assert.equal(saved.at, 1_700_000_000_000);
  assert.deepEqual(saved.rows.map((r) => r.key), ["a", "b"]);
  assert.equal(saved.rows[0].video, undefined);
  assert.equal(saved.rows[0].cover, undefined);
  assert.equal(saved.rows[0].offline, true);
  assert.deepEqual(saved.rows[0].steps, rows[0].steps, "the steps (text) stay");
  assert.equal(readCache(text, "acct-2"), null, "another account's list is not shown");
  assert.equal(readCache(text, null), null);
  assert.equal(readCache("{not json", "acct-1"), null);
  assert.equal(readCache(null, "acct-1"), null);
  // offline the first page is shown with when it was had; the search looks only inside it
  const shown = pageFailed({ ...emptyList(), loading: "first" }, feedFailure(new TypeError("Failed to fetch")), true, saved);
  assert.equal(shown.savedAt, 1_700_000_000_000);
  assert.equal(shown.failed, null);
  assert.equal(shown.done, true);
  assert.equal(shouldLoad(shown), false, "no next page from a saved list");
  assert.match(savedLine(new Date(2026, 10, 17, 9, 5).getTime()), /^오프라인 · 09:05에 받은 목록이에요\. 인터넷에 연결하면 새 영상을 볼 수 있어요\.$/);
  assert.deepEqual(searchSaved(saved.rows, "요리 a").map((r) => r.key), ["a"]);
  // no saved list, or another failure: the reason, not an empty list
  assert.equal(pageFailed(emptyList(), feedFailure(new TypeError("x")), true, null).failed?.kind, "offline");
  assert.equal(pageFailed(emptyList(), feedFailure(Object.assign(new Error("x"), { status: 401 })), true, saved).failed?.kind, "login");
});

test("서명 주소 만료와 카드 보관함: 1분 안에 만료되면 새 주소를 받고, key로 카드와 그 카드를 받은 요청을 찾는다", () => {
  const now = Date.parse("2026-11-17T06:00:00Z");
  assert.equal(urlStale({ expires: now + 10 * 60_000 }, now), false);
  assert.equal(urlStale({ expires: now + 30_000 }, now), true);
  assert.equal(urlStale({ expires: now - 1 }, now), true);
  assert.equal(urlStale({}, now), false, "a card without an address time (my record) never runs out");
  forgetKept();
  const cards = parsePage(page(["k1"], "c2"), ORIGIN).cards;
  keepCards(cards, { sort: "steps", q: "김치", cursor: "c1" });
  assert.equal(keptCard("k1")?.dish, "요리 k1");
  assert.deepEqual(keptOrigin("k1"), { sort: "steps", q: "김치", cursor: "c1" });
  // a saved offline card does not replace a card that has its addresses
  keepCards([offlineCard(cards[0])], { sort: "base", q: "", cursor: null });
  assert.ok(keptCard("k1")?.video, "the playable card stays");
  assert.equal(keptCard("nope"), undefined);
  forgetKept();
  assert.equal(keptCard("k1"), undefined);
});

// ---- 화면 ----
const explore = code(src("app", "(tabs)", "explore.tsx"));

test("둘러보기는 서버 피드를 FlatList로 그리고, 끝에 가까워지면 다음 쪽을 한 번만 부른다", () => {
  assert.match(explore, /<FlatList\b/);
  assert.ok(!/\bScrollView\b/.test(explore), "the plain ScrollView drew every row at once");
  assert.match(explore, /data=\{rows\}/);
  assert.match(explore, /const rows = list\.rows;/);
  assert.match(explore, /onEndReached=\{loadMore\}/);
  assert.match(explore, /onEndReachedThreshold=\{1\}/);
  assert.match(explore, /if \(!first && !shouldLoad\(left\.list\)\) return;/);
  assert.match(explore, /const page = await feedPage\(srt, query, cursor\);/);
  // answers to an older search or sort are dropped
  assert.match(explore, /if \(n !== gen\.current \|\| left\.list\.key !== key\) return;/);
  // the bundled clips and my records (cards()) are no longer the list; follow counts come with each item
  assert.ok(!/useApp\(|cards\(\)|followCounts|lib\/feed"|rowsShown|nextShown/.test(explore));
  // pull to refresh asks for the first page again
  assert.match(explore, /refreshControl=\{<RefreshControl refreshing=\{list\.loading === "first" && rows\.length > 0\} onRefresh=\{retry\}/);
});

test("로그인하지 않으면 목록 대신 로그인 안내를 보여 준다(피드는 로그인한 사람만)", () => {
  assert.match(explore, /if \(signedIn !== true\) \{/);
  assert.ok(explore.includes("로그인하면 다른 참여자의{\"\\n\"}요리 영상을 볼 수 있어요"));
  assert.match(explore, /router\.push\(\{ pathname: "\/login", params: \{ next: "\/explore" \} \}\)/);
  // the list is asked for only when signed in
  assert.match(explore, /useEffect\(\(\) => \{\n\s*if \(!signedIn\) return;/);
  assert.match(explore, /if \(isNoLogin\(e\) && !\(await Auth\.hasLogin\(\)\.catch\(\(\) => false\)\)\) \{/);
});

test("상태: 처음엔 뼈대 줄, 실패는 이유와 다시 시도, 비면 안내, 다음 쪽 실패는 끝에 '더 불러오지 못했어요 · 다시', 끝이면 '모든 영상을 다 봤어요'", () => {
  assert.match(explore, /const Skeleton = \(\) => \(/);
  assert.match(explore, /ListEmptyComponent=\{empty\}/);
  assert.match(explore, /<Text style=\{st\.centerTitle\}>\{failed\.title\}<\/Text>/);
  assert.match(explore, /<Button small title="다시 시도" icon="refresh" onPress=\{retry\} \/>/);
  assert.ok(explore.includes("검색한 요리 영상은 아직 없어요") && explore.includes("아직 올라온 요리 영상이 없어요."));
  assert.ok(explore.includes("AI로 나눈 요리 영상이 둘러보기에 보여요."));
  assert.match(explore, /더 불러오지 못했어요 · <Text style=\{\{ color: C\.brandInk, fontWeight: "700" \}\}>다시<\/Text>/);
  assert.match(explore, /list\.done && !offline \? <Text style=\{st\.end\}>모든 영상을 다 봤어요<\/Text> : null;/);
  assert.match(explore, /ListFooterComponent=\{end\}/);
  // offline: the saved list says what it is
  assert.match(explore, /<Text style=\{st\.noticeText\}>\{savedLine\(list\.savedAt!\)\}<\/Text>/);
  assert.match(explore, /searchSaved\(saved\.rows, query\)/);
});

test("분류 칩은 화면에 없고(S15P31E109-902), 검색은 잠시 뒤 서버로 가고 검색·정렬이 바뀌면 맨 위에서 다시 시작한다", () => {
  assert.ok(!/KIND_CHIPS|matchKind|KindChip|pickKind|dishkind|<Chip\b/.test(explore), "no category chips on 둘러보기");
  assert.ok(!/\bKINDS\b/.test(explore));
  assert.ok(!/\bKINDS\b/.test(code(src("lib", "domain.ts"))), "one table of categories only");
  assert.match(explore, /useEffect\(\(\) => \{ const t = setTimeout\(\(\) => setAsked\(q\), SEARCH_WAIT_MS\); return \(\) => clearTimeout\(t\); \}, \[q\]\);/);
  assert.match(explore, /const SEARCH_WAIT_MS = 300;/);
  assert.match(explore, /const refine = \(\) => \{ left\.offset = 0; listRef\.current\?\.scrollToOffset\(\{ offset: 0, animated: false \}\); \};/);
  assert.match(explore, /onChangeText=\{\(t\) => \{ setQ\(t\); refine\(\); \}\}/);
  assert.match(explore, /onPress=\{\(\) => \{ setQ\(""\); refine\(\); \}\}/);
  // S15P31E109-922: no sort menu; the list is always the server's newest first
  assert.match(explore, /const sort: SortKey = "base";/);
  assert.ok(!/setSort|sortOpen|인기순|짧은 영상|단계 많은 순|accessibilityRole="menu"/.test(explore), "no sort menu");
  assert.ok(!explore.includes("이 종류의 영상은 아직 없어요"));
});

test("보던 자리: 모듈에 두고, 탭이 다시 보일 때와 화면이 다시 만들어질 때 되살린다(받은 쪽들도 함께)", () => {
  assert.match(explore, /^const left = freshView\(\);$/m);
  assert.match(explore, /const \[q, setQ\] = useState\(left\.q\);/);
  assert.match(explore, /const \[list, setListState\] = useState<FeedList>\(left\.list\);/);
  assert.match(explore, /useEffect\(\(\) => \{ Object\.assign\(left, \{ q, sort \}\); \}, \[q, sort\]\);/);
  // a screen made again with the same list does not ask the server again
  assert.match(explore, /const fresh = l\.key !== pageKey\(sort, asked\) \|\| \(!l\.rows\.length && !l\.done && !l\.failed && !l\.loading\);/);
  assert.match(explore, /useFocusEffect\(useCallback\(\(\) => \{\n\s*focused\.current = true;/);
  assert.match(explore, /const at = left\.offset;\n\s*const frame = requestAnimationFrame\(\(\) => \{ if \(at > 0 && !waiting\.current\) \{ left\.offset = at; listRef\.current\?\.scrollToOffset\(\{ offset: at, animated: false \}\); \} \}\);/);
  assert.match(explore, /if \(!focused\.current\) return;\n\s*const \{ contentOffset, layoutMeasurement \} = e\.nativeEvent;\n\s*if \(waiting\.current\) \{ if \(!isRestored\(left\.offset, contentOffset\.y\)\) return; waiting\.current = false; \}\n\s*left\.offset = contentOffset\.y;/);
  for (const prop of ["onScroll", "onScrollEndDrag", "onMomentumScrollEnd"]) assert.ok(explore.includes(`${prop}={track}`), prop);
  assert.match(explore, /if \(waiting\.current && canRestore\(left\.offset, size\.current\.content, size\.current\.view\)\) listRef\.current\?\.scrollToOffset\(\{ offset: left\.offset, animated: false \}\);/);
  assert.match(explore, /onLayout=\{\(e\) => \{ size\.current\.view = e\.nativeEvent\.layout\.height; settle\(\); \}\}/);
  assert.match(explore, /onContentSizeChange=\{\(_w, h\) => \{ size\.current\.content = h; settle\(\); \}\}/);
  assert.match(explore, /onScrollBeginDrag=\{\(\) => \{ waiting\.current = false; \}\}/);
  assert.match(explore, /setTimeout\(\(\) => \{ waiting\.current = false; \}, 4000\)/);
  assert.match(explore, /key=\{wide \? "wide" : "narrow"\}/);
  assert.match(explore, /numColumns=\{wide \? 2 : 1\}/);
  assert.match(explore, /if \(wasWide\.current !== wide\) \{ wasWide\.current = wide; left\.offset = 0; setToTop\(false\); \}/);
});

test("둘러보기의 기존 모습은 그대로다: 더보기(ClampText), 검색 칸, 정렬 메뉴, 영상 줄의 이름표", () => {
  assert.match(explore, /<ClampText style=\{st\.dish\} text=\{c\.dish\} limit=\{wide \? DISH_SHOWN_WIDE : DISH_SHOWN\} lines=\{2\} \/>/);
  assert.match(explore, /const DISH_SHOWN = 22, DISH_SHOWN_WIDE = 10, SEARCH_MAX = 30;/);
  assert.ok(!explore.includes("오늘의 영상"));
  assert.ok(!/st\.feature|const top\b/.test(explore));
  assert.ok(explore.includes('placeholder="요리 이름 찾기"') && explore.includes("maxLength={SEARCH_MAX}"));
  assert.ok(!explore.includes('accessibilityRole="menu"') && !explore.includes('accessibilityRole="menuitem"'), "S15P31E109-922: no sort menu");
  assert.match(explore, /ListHeaderComponentStyle=\{st\.headerCell\}/);
  assert.match(explore, /headerCell: \{ zIndex: 10 \}/);
  // each row says the dish, who made it (내 기록 for mine), the steps and the length to a screen reader; follows come with the item
  assert.match(explore, /accessibilityLabel=\{`\$\{c\.dish\}, \$\{by\}, \$\{c\.steps\.length\}단계, \$\{mmss\(c\.duration\)\}`\}/);
  assert.match(explore, /const by = c\.mine \? "내 기록" : c\.by;/);
  assert.match(explore, /c\.follows \? ` · \$\{c\.follows\}명 따라 함` : ""/);
  // a cover that cannot be drawn (expired address, offline) is the icon
  assert.match(explore, /onError=\{\(\) => setBad\(uri\)\}/);
});

test("검색 칸은 목록이 바뀌어도 그대로 있다: 머리글은 그 자리에서 만든 컴포넌트가 아니라 요소로 넘긴다", () => {
  assert.match(explore, /const header = \(\n\s*<View style=\{\{ gap: 14, paddingBottom: 10 \}\}>/);
  assert.match(explore, /ListHeaderComponent=\{header\}/);
  assert.ok(!/ListHeaderComponent=\{\(\) =>|ListHeaderComponent=\{function/.test(explore));
  assert.match(explore, /keyboardShouldPersistTaps="handled"/);
  assert.match(explore, /const watch = \(c: FeedCard\) => \{ Keyboard\.dismiss\(\); router\.push\(/);
});

test("앱에 담겨 있던 팀 영상은 빠졌다: feed.ts·feed.web.ts와 assets/feed가 없고, 카드는 서버 보관함에서 찾는다", () => {
  for (const f of ["feed.ts", "feed.web.ts"]) assert.ok(!existsSync(join(__dirname, "..", "src", "lib", f)), f);
  assert.ok(!existsSync(join(__dirname, "..", "assets", "feed")), "assets/feed");
  const state = code(src("lib", "state.tsx"));
  assert.ok(!/\bFEED\b/.test(state));
  assert.match(state, /cardByKey: \(key\) => cards\(\)\.find\(\(c\) => c\.key === key\) \?\? keptCard\(key\),/);
  const sample = code(src("lib", "sample.ts"));
  assert.ok(!/\bFEED\b|expo-asset/.test(sample));
  assert.match(sample, /card = await sampleFromFeed\(\);/);
  assert.ok(sample.includes("인터넷에 연결되어야 샘플 영상을 볼 수 있어요"));
});

test("영상 보기: 만료된 서버 주소는 새로 받고, 재생 실패는 한 번 다시 받은 뒤 이유와 다시 시도를 보여 준다", () => {
  const watch = code(src("app", "watch", "[key].tsx"));
  assert.match(watch, /const card = await refreshCard\(key\);/);
  assert.match(watch, /onError=\{playFailed\}/);
  assert.ok(watch.includes("인터넷이 연결되어야 볼 수 있어요"));
  assert.ok(watch.includes("영상을 재생하지 못했어요"));
  const player = code(src("components", "Player.tsx"));
  assert.match(player, /useEventListener\(player, "statusChange", \(\{ status \}\) => \{ if \(status === "error"\) failed\.current\?\.\(\); \}\);/);
});

test("기록 카드의 '둘러보기에 보이기'는 저장한 기록에만 있고 PUT /records/{id}/feed 로 바꾼다", () => {
  const card = code(src("app", "card.tsx"));
  assert.match(card, /\{saved \? <FeedSwitch clientId=\{rec\.id\} \/> : null\}/);
  const sw = src("components", "FeedSwitch.tsx");
  assert.ok(sw.includes("둘러보기에 보이기") && sw.includes("AI로 나눈 영상은 다른 참여자에게 보여요. 끄면 바로 숨겨져요."));
  assert.match(sw, /disabled=\{!now \|\| busy\}/);
  const svc = src("lib", "feedsvc.ts");
  assert.match(svc, /call\(`\/records\/\$\{encodeURIComponent\(clientId\)\}\/feed`, \{ method: "PUT", body: JSON\.stringify\(\{ visible \}\) \}\)/);
  assert.match(svc, /call\(feedPath\(sort, q, cursor\)\)/);
});


test("맨 위로: 두 화면 넘게 내려가면 나오는 버튼이 목록을 맨 위로 되돌린다", () => {
  assert.match(explore, /setToTop\(showToTop\(contentOffset\.y, layoutMeasurement\.height\)\);/);
  assert.match(explore, /\{toTop \? \(/);
  const button = explore.slice(explore.indexOf("{toTop ? ("));
  assert.match(button, /accessibilityLabel="맨 위로"/);
  assert.match(button, /scrollToOffset\(\{ offset: 0, animated: true \}\)/);
  assert.match(button, /<Text style=\{st\.toTopText\}>맨 위로<\/Text>/);
  // it floats clear of the tab bar and the 찍기 circle, and does not take the touches around it
  assert.match(button, /pointerEvents="box-none"/);
  assert.match(button, /bottom: tabSpace - 18/);
});

// S15P31E109-904: 내 요리의 "모든 기록"도 같은 규칙으로 20개씩 그린다(lib/melist.ts, app/(tabs)/me.tsx)
test("내 요리: 넓은 화면은 남은 아래 길이가 화면 높이 이하일 때 다음 20개를 그린다", async () => {
  const { nearEnd, END_SCREENS, PAGE_SIZE: MP, rowsShown: mr } = await import("../src/lib/melist");
  assert.equal(MP, 20);
  assert.equal(mr, rowsShown, "둘러보기와 같은 규칙을 쓴다");
  assert.equal(END_SCREENS, 1);
  assert.equal(nearEnd(0, 3000, 800), false, "맨 위: 남은 길이 2200 > 800");
  assert.equal(nearEnd(1400, 3000, 800), true, "남은 길이 800 = 화면 높이");
  assert.equal(nearEnd(1399, 3000, 800), false);
  assert.equal(nearEnd(0, 500, 800), true, "내용이 화면보다 짧으면 더 그린다");
  assert.equal(nearEnd(0, 500, 0), false, "화면 높이를 아직 모르면 기다린다");
});

test("내 요리: 휴대폰은 화면 전체가 FlatList 하나이고 기록을 20개씩 그린다", () => {
  const me = code(src("app", "(tabs)", "me.tsx"));
  assert.match(me, /from "\.\.\/\.\.\/lib\/melist"/);
  assert.match(me, /const \[drawn, setDrawn\] = useState\(PAGE_SIZE\);/);
  assert.match(me, /const rows = rowsShown\(found, drawn\);/);
  assert.equal((me.match(/<FlatList\s/g) ?? []).length, 1);
  assert.match(me, /data=\{rows\}/);
  assert.match(me, /onEndReached=\{loadMore\}/);
  // the score/calendar and the search box are the header, the badges and missions the footer, both elements (the search keeps its keyboard)
  // S15P31E109-932: 아직 저장 안 된 영상(AI 판독 중) 줄이 검색 칸 아래, 기록 위에 온다
  assert.match(me, /ListHeaderComponent=\{<View style=\{\{ gap: 14, paddingBottom: 10 \}\}>\{titleRow\}\{scores\}\{listHead\}\{readingRows\}<\/View>\}/);
  assert.ok(!/\{tail\}/.test(me), "S15P31E109-922: no badges or missions under the records");
  assert.match(me, /ListEmptyComponent=\{noRows\}/);
  assert.ok(!/ListHeaderComponent=\{\(\) =>|ListFooterComponent=\{\(\) =>/.test(me));
  assert.match(me, /keyboardShouldPersistTaps="handled"/);
  // a new search starts from the first 20; the search box is still lifted above the keyboard in either layout
  assert.match(me, /const search = \(t: string\) => \{ setQ\(t\); setDrawn\(PAGE_SIZE\); \};/);
  assert.match(me, /onChangeText=\{search\}/);
  assert.match(me, /flat\.current\?\.scrollToOffset\(\{ offset: to, animated: true \}\)/);
  assert.match(me, /scroller\.current\?\.scrollTo\(\{ y: to, animated: true \}\)/);
  // the wide two-column layout draws the same rows, 20 more when its end is near; nothing maps every found record any more
  assert.match(me, /rows\.map\(recRow\)/);
  assert.ok(!/found\.map\(/.test(me));
});

test("S15P31E109-925: 목록 끝에 탭 바만큼 실제 칸이 있고 끝 안내가 그 위에 있으며, 목록은 화면 높이에 맞춘다", () => {
  assert.match(explore, /const end = <View>\{endLine\}<View style=\{\{ height: tabSpace \}\} \/><\/View>;/);
  assert.match(explore, /list\.done && !offline \? <Text style=\{st\.end\}>모든 영상을 다 봤어요<\/Text> : null;/);
  assert.match(explore, /ListFooterComponent=\{end\}\s*style=\{st\.list\}\s*contentContainerStyle=\{st\.page\}/);
  assert.match(explore, /list: \{ flex: 1 \}/);
  assert.doesNotMatch(explore, /paddingBottom: tabSpace/);
});
