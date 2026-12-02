// S15P31E109-974 (S22, 0.4.13, 2026-11-20 09:56): 미미 계정에서 starttest·flowtest 기록을 지운 뒤(서버 DELETE 204, feed_item removed/record_deleted) 둘러보기에 두 항목이
// 그대로 보였다. 아래로 당겨 새로고침하면 사라졌다.
// 원인: 둘러보기는 받은 목록을 화면 모듈에 기억해 두고(explore.tsx left.list) 탭이 다시 보여도 서버를 다시 부르지 않는다(S15P31E109-912). 첫 쪽은 검색이 바뀌었을 때,
// 목록이 비었을 때, 당겨서 새로고침할 때만 다시 받는다. 오프라인용 보관본(recipick-feed-v1)도 있다. 기록을 지워도(state.tsx deleteRecord) 이 둘은 그대로였다.
// 서버는 원인이 아니다: 지운 기록은 다음 요청부터 목록에서 빠진다(FeedApi VISIBLE, record_tombstone).
// 고침: 내 기록을 지우면 (1) 목록에 내 카드가 있을 때만 비우고 첫 쪽을 다시 받고(forgetMine·mineDeleted), (2) 그 요청은 서버가 지웠다는 말을 들은 뒤에 나가고
// (waitForDeletes), (3) 내 카드가 든 오프라인 보관본은 지운다(forgetSavedMine).
// 규칙은 값으로 확인하고, feedsvc.ts는 저장소와 서버를 가짜로 바꿔 실제로 실행하고(tests/restoreedits972.test.ts와 같은 방식), 화면(explore.tsx)과 state.tsx는
// 기기 없이 그려지지 않으므로 소스 글자로 확인한다(tests/explorelist.test.ts와 같은 방식).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import Module from "node:module";
import path from "node:path";
import { test } from "node:test";
import { build } from "esbuild";
import {
  cacheText, emptyList, FEED_CACHE_KEY, FEED_HOLD_MS, forgetMine, gotPage, mayShowMine, mineDeleted, onMineDeleted, parsePage, savedHasMine, shouldLoad,
  tellDeletesFirst, waitForDeletes, type FeedCard, type FeedList,
} from "../src/lib/explorelist";

const ORIGIN = "https://k15e109.p.ssafy.io";
const item = (id: string, more: Record<string, unknown> = {}) => ({
  id, dish: `요리 ${id}`, by: "요리하는곰", duration: 216, portrait: false, letterbox: false,
  steps: [{ label: "웍 달구기", start: 0, end: 12 }, { label: "볶기", start: 12, end: 216 }], step_count: 2, follow_count: 0,
  cover_url: `/api/app/v1/feed/media/${id}.jpg?exp=1&sig=a`, video_url: `/api/app/v1/feed/media/${id}.mp4?exp=1&sig=a`, mine: false, ...more,
});
type Item = ReturnType<typeof item>;
const answer = (items: Item[], next: string | null = null) => ({ items, next_cursor: next, url_expires_at: "2026-11-20T01:15:00Z" });
const cards = (...items: Item[]): FeedCard[] => parsePage(answer(items), ORIGIN).cards;
const shown = (rows: FeedCard[], more: Partial<FeedList> = {}): FeedList => ({ ...emptyList(), rows, ...more });
const dishes = (rows: readonly FeedCard[]) => rows.map((r) => r.dish);
const tick = (ms = 10) => new Promise<void>((resolve) => setTimeout(resolve, ms));

// ---------------------------------------------------------------------------------------------------------------------------------------------
// 규칙: 어떤 목록을 비우는가
test("내 카드가 보이거나 목록을 받는 중일 때만 지운 기록의 카드가 있을 수 있어서, 그때만 목록을 비운다", () => {
  const mine = item("u1", { mine: true }), other = item("u2");
  // 다른 사람 영상만 보이고 받는 중도 아니다: 지운 기록(언제나 내 것)의 카드는 이 목록에 없다 → 그대로 둔다
  assert.equal(mayShowMine(shown(cards(other))), false);
  assert.equal(forgetMine(shown(cards(other), { done: true })), null);
  assert.equal(forgetMine(emptyList()), null, "비어 있으면 잊을 것이 없다");
  // 내 카드가 있다 → 같은 검색의 빈 목록(첫 쪽을 다시 받는다). 커서·실패 줄도 함께 사라진다
  const list = shown(cards(other, mine), { key: "base|김치", cursor: "c1", moreFailed: true });
  assert.equal(mayShowMine(list), true);
  assert.deepEqual(forgetMine(list), emptyList("base|김치"));
  assert.equal(list.rows.length, 2, "받은 목록은 바뀌지 않는다");
  // 받는 중이면(첫 쪽이든 다음 쪽이든) 그 응답이 지운 기록을 가졌을 수 있다
  assert.equal(mayShowMine(shown([], { loading: "first" })), true);
  assert.equal(mayShowMine(shown(cards(other), { loading: "more" })), true);
  assert.deepEqual(forgetMine(shown(cards(other), { loading: "more" })), emptyList());
  // 오프라인 보관본을 보이는 중에도 내 카드가 있으면 비운다(받은 시각 표시도 함께)
  const saved = forgetMine(shown(cards(mine), { savedAt: 123, done: true }))!;
  assert.equal(saved.savedAt, undefined);
  assert.deepEqual(saved.rows, []);
  assert.equal(saved.done, false);
});

test("비운 목록은 첫 쪽을 아직 받지 않은 목록이라 화면의 불러오기 조건에 그대로 들어가고, 다시 받은 첫 쪽이 목록을 채운다", () => {
  const next = forgetMine(shown(cards(item("u1", { mine: true })), { key: "base|", cursor: "c9" }))!;
  assert.equal(!next.rows.length && !next.done && !next.failed && !next.loading, true, "explore.tsx의 fresh 식과 같다");
  assert.equal(shouldLoad(next), false, "빈 목록은 다음 쪽이 아니라 첫 쪽을 부른다");
  const after = gotPage(next, parsePage(answer([item("u2")]), ORIGIN), true);
  assert.deepEqual(after.rows.map((r) => r.key), ["u2"]);
  assert.equal(after.done, true);
});

// ---------------------------------------------------------------------------------------------------------------------------------------------
// 규칙: 오프라인 보관본
test("보관한 첫 쪽에 내 기록 카드가 있는지 글자만 보고 가리고, 없거나 깨졌으면 지우지 않는다", () => {
  const text = (...items: Item[]) => cacheText("acct-1", 1_700_000_000_000, cards(...items));
  assert.equal(savedHasMine(text(item("u1", { mine: true }), item("u2"))), true);
  assert.equal(savedHasMine(text(item("u2"), item("u3"))), false, "남의 영상만 든 보관본은 내 기록을 지워도 그대로다");
  assert.equal(savedHasMine(text()), false);
  assert.equal(savedHasMine("{not json"), false);
  assert.equal(savedHasMine("null"), false);
  assert.equal(savedHasMine(null), false);
  assert.equal(savedHasMine(undefined), false);
  assert.equal(savedHasMine(JSON.stringify({ v: 1, rows: "x" })), false);
  assert.equal(savedHasMine(JSON.stringify({ v: 1, rows: [null, 3, { mine: "yes" }] })), false, "mine: true만 센다");
});

// ---------------------------------------------------------------------------------------------------------------------------------------------
// 알림
test("지웠다는 알림은 등록한 화면마다 한 번씩 가고, 등록을 풀면 더 가지 않으며, 한 화면이 던져도 지우는 일은 끝까지 간다", () => {
  const seen: string[] = [];
  const offA = onMineDeleted(() => { seen.push("a"); });
  const offB = onMineDeleted(() => { seen.push("b"); throw new Error("screen trouble"); });
  const offC = onMineDeleted(() => { seen.push("c"); });
  assert.doesNotThrow(() => mineDeleted());
  assert.deepEqual(seen, ["a", "b", "c"], "던지는 화면이 있어도 다른 화면에 알린다");
  offB();
  mineDeleted();
  assert.deepEqual(seen, ["a", "b", "c", "a", "c"]);
  offA(); offC();
  mineDeleted();
  assert.equal(seen.length, 5, "듣는 화면이 없으면 아무 일도 없다");
});

// ---------------------------------------------------------------------------------------------------------------------------------------------
// 서버가 들은 뒤에 받는다
test("목록 요청 앞의 기다림: 알릴 삭제가 없으면 바로, 있으면 끝날 때까지, 끝나지 않아도 정한 시간까지만", async () => {
  try {
    assert.equal(FEED_HOLD_MS, 3_000);
    tellDeletesFirst(null);
    await waitForDeletes();                     // 등록한 함수가 없다
    tellDeletesFirst(() => null);
    await waitForDeletes();                     // 알릴 삭제가 없다
    // 알리는 중: 끝나야 돌아온다
    let release = () => {};
    tellDeletesFirst(() => new Promise<void>((resolve) => { release = resolve; }));
    let back = false;
    const waiting = waitForDeletes(5_000).then(() => { back = true; });
    await tick(20);
    assert.equal(back, false, "서버가 듣기를 기다린다");
    release();
    await waiting;
    assert.equal(back, true);
    // 서버가 느리다: 정한 시간이 지나면 기다리기를 그만둔다(목록을 못 받는 것보다 낫다)
    tellDeletesFirst(() => new Promise<void>(() => {}));
    const t0 = Date.now();
    await waitForDeletes(40);
    const took = Date.now() - t0;
    assert.ok(took >= 30 && took < 1_000, `기다림이 정해진 시간에 끝났다(${took}ms)`);
    // 알리기가 실패하거나 던져도 목록 요청은 막히지 않는다
    tellDeletesFirst(() => Promise.reject(new Error("offline")));
    await waitForDeletes();
    tellDeletesFirst(() => { throw new Error("boom"); });
    await waitForDeletes();
  } finally { tellDeletesFirst(null); }
});

test("기다리지 않고 바로 받으면 서버는 아직 지운 기록을 가지고 있고, 기다린 뒤에 받으면 빠져 있다", async () => {
  // 서버: 지우라는 요청(DELETE)이 닿기까지 80ms 걸린다. 닿은 뒤의 목록에서야 그 기록이 빠진다(FeedApi VISIBLE이 다음 요청부터 뺀다)
  const server = { dishes: ["starttest", "flowtest", "김치찌개"] };
  const deleting = ["starttest"];               // state.tsx data.deleting: 서버에 아직 알리지 못한 삭제
  const tell = async () => { while (deleting.length) { const gone = deleting[0]; await tick(80); server.dishes = server.dishes.filter((d) => d !== gone); deleting.shift(); } };
  tellDeletesFirst(() => (deleting.length ? tell() : null));
  try {
    assert.deepEqual([...server.dishes], ["starttest", "flowtest", "김치찌개"], "지운 직후 바로 받으면 옛 목록이다");
    await waitForDeletes();
    assert.deepEqual(server.dishes, ["flowtest", "김치찌개"], "서버가 들은 뒤의 목록에는 지운 기록이 없다");
    const t0 = Date.now();
    await waitForDeletes();
    assert.ok(Date.now() - t0 < 50, "알릴 것이 없으면 기다림도 없다");
  } finally { tellDeletesFirst(null); }
});

// ---------------------------------------------------------------------------------------------------------------------------------------------
// feedsvc.ts를 실제로 실행한다: 저장소(AsyncStorage)와 서버 호출만 가짜다
type Svc = typeof import("../src/lib/feedsvc");
type Lst = typeof import("../src/lib/explorelist");
const G = globalThis as any;

async function loadFeed(): Promise<{ svc: Svc; list: Lst }> {
  G.__e974 = { store: new Map<string, string>(), call: async (p: string) => { throw new Error(`서버 호출이 정해지지 않았다: ${p}`); } };
  const mocks: Record<string, string> = {
    "@react-native-async-storage/async-storage": `const m = globalThis.__e974.store; export default { getItem: async (k) => m.get(k) ?? null, setItem: async (k, v) => { m.set(k, v); }, removeItem: async (k) => { m.delete(k); } }`,
    "./appsvc": `export const call = (p) => globalThis.__e974.call(p); export const cashAccountKey = async () => "acct-1"; export const serviceRoot = async () => "https://k15e109.p.ssafy.io/api/app/v1";`,
    "./ranking": `export const withTimeout = (p) => p;`,
  };
  const built = await build({
    // 한 묶음에 둘을 함께 넣어, 화면이 듣는 알림과 feedsvc가 보내는 알림이 같은 모듈(같은 듣는 화면 목록)을 쓰게 한다
    stdin: { contents: `export * as svc from "./src/lib/feedsvc"; export * as list from "./src/lib/explorelist";`, resolveDir: path.resolve(__dirname, ".."), loader: "ts" },
    bundle: true, platform: "node", format: "cjs", write: false, logLevel: "silent",
    plugins: [{ name: "mock", setup(b) {
      b.onResolve({ filter: /.*/ }, (a) => (mocks[a.path] ? { path: a.path, namespace: "mock" } : null));
      b.onLoad({ filter: /.*/, namespace: "mock" }, (a) => ({ contents: mocks[a.path], loader: "js" }));
    } }],
  });
  const file = path.resolve(__dirname, "exploredelete974.bundle.cjs");   // 모듈 이름일 뿐이고 파일은 만들지 않는다
  const mod = new Module(file, module) as NodeModule & { _compile: (s: string, p: string) => void };
  mod.filename = file;
  mod._compile(built.outputFiles[0].text, file);
  return mod.exports as { svc: Svc; list: Lst };
}

test("feedsvc: 내 카드가 든 보관본만 지우고, 남의 영상만 든 보관본과 깨진 글자는 그대로 두며, 던지지 않는다", async () => {
  const { svc } = await loadFeed();
  const store = G.__e974.store as Map<string, string>;
  const mineText = cacheText("acct-1", 1, cards(item("u1", { mine: true }), item("u2")));
  const otherText = cacheText("acct-1", 1, cards(item("u2"), item("u3")));
  store.set(FEED_CACHE_KEY, mineText);
  await svc.forgetSavedMine();
  assert.equal(store.has(FEED_CACHE_KEY), false, "내 카드가 든 보관본은 지운다");
  store.set(FEED_CACHE_KEY, otherText);
  await svc.forgetSavedMine();
  assert.equal(store.get(FEED_CACHE_KEY), otherText, "남의 영상만 든 보관본은 그대로");
  store.delete(FEED_CACHE_KEY);
  await svc.forgetSavedMine();                  // 보관본이 없다
  store.set(FEED_CACHE_KEY, "{not json");
  await svc.forgetSavedMine();
  assert.equal(store.get(FEED_CACHE_KEY), "{not json", "깨진 글자는 savedFirstPage가 다룬다");
});

test("feedsvc: afterRecordDeleted는 기다리지 않고 화면에 알리고 내 카드가 든 보관본을 지운다", async () => {
  const { svc, list } = await loadFeed();
  const store = G.__e974.store as Map<string, string>;
  store.set(FEED_CACHE_KEY, cacheText("acct-1", 1, cards(item("u1", { mine: true }))));
  let heard = 0;
  const off = list.onMineDeleted(() => { heard++; });
  const back = svc.afterRecordDeleted();
  assert.equal(back, undefined, "기다릴 약속을 주지 않는다");
  assert.equal(heard, 1, "화면은 바로 듣는다");
  await tick();
  assert.equal(store.has(FEED_CACHE_KEY), false);
  off();
});

test("feedsvc: 저장소를 못 써도(막힌 브라우저 등) 보관본을 지우려다 던지지 않고, 화면에는 그대로 알린다", async () => {
  const { svc, list } = await loadFeed();
  const store = G.__e974.store as Map<string, string>;
  store.set(FEED_CACHE_KEY, cacheText("acct-1", 1, cards(item("u1", { mine: true }))));
  store.get = () => { throw new Error("storage blocked"); };
  let heard = 0;
  const off = list.onMineDeleted(() => { heard++; });
  await assert.doesNotReject(svc.forgetSavedMine());
  assert.equal(svc.afterRecordDeleted(), undefined);
  assert.equal(heard, 1, "the screen is told whatever the storage does");
  await tick();
  off();
});

test("오프라인: 내 카드가 든 첫 쪽을 보관해 두었다가 기록을 지우면, 오프라인에서도 그 카드는 다시 나오지 않는다", async () => {
  const { svc } = await loadFeed();
  G.__e974.call = async () => answer([item("u1", { dish: "starttest", mine: true }), item("u2", { dish: "flowtest", mine: true }), item("u3", { dish: "김치찌개" })]);
  const first = await svc.feedPage("base", "", null);
  assert.deepEqual(dishes(first.cards), ["starttest", "flowtest", "김치찌개"]);
  await tick();                                 // 첫 쪽 보관은 기다리지 않고 저장된다
  assert.deepEqual(dishes((await svc.savedFirstPage())?.rows ?? []), ["starttest", "flowtest", "김치찌개"], "오프라인이면 이 보관본이 보인다");
  svc.afterRecordDeleted();
  await tick();
  assert.equal(await svc.savedFirstPage(), null, "기록을 지웠으니 그 카드가 든 보관본은 없다");
  // 남의 영상만 든 첫 쪽은 기록을 지워도 그대로 보관한다
  G.__e974.call = async () => answer([item("u3", { dish: "김치찌개" })]);
  await svc.feedPage("base", "", null);
  await tick();
  svc.afterRecordDeleted();
  await tick();
  assert.deepEqual(dishes((await svc.savedFirstPage())?.rows ?? []), ["김치찌개"]);
});

test("미미 계정의 흐름: 내 기록 둘을 차례로 지우면 목록에서 바로 빠지고, 서버가 들은 뒤 다시 받은 첫 쪽에도 없다", async () => {
  const { svc, list } = await loadFeed();
  const store = G.__e974.store as Map<string, string>;
  // 서버 피드: 내 기록 둘과 다른 사람의 영상. 지운 기록은 서버가 그 말을 들은 다음 요청부터 빠진다(FeedApi VISIBLE)
  const feed = new Map<string, Item>([
    ["u1", item("u1", { dish: "starttest", mine: true })], ["u2", item("u2", { dish: "flowtest", mine: true })], ["u3", item("u3", { dish: "김치찌개" })],
  ]);
  G.__e974.call = async (p: string) => {
    if (!p.startsWith("/feed/videos")) throw new Error(`뜻밖의 호출: ${p}`);
    return answer([...feed.values()]);
  };
  // state.tsx: 서버에 아직 알리지 못한 삭제(data.deleting)와 서버에 알리는 일(DELETE /records/{id}가 80ms 걸린다)
  const deleting: string[] = [], heard: string[] = [];
  const tell = async () => { while (deleting.length) { const id = deleting[0]; await tick(80); feed.delete(id); heard.push(id); deleting.shift(); } };
  list.tellDeletesFirst(() => (deleting.length ? tell() : null));
  // 화면(explore.tsx): 받은 목록을 기억하고, 지웠다는 알림에 내 카드가 있을 수 있으면 비우고, 서버가 들은 뒤 첫 쪽을 다시 받는다
  let view: FeedList = gotPage(list.emptyList(), await svc.feedPage("base", "", null), true);
  assert.deepEqual(dishes(view.rows), ["starttest", "flowtest", "김치찌개"]);
  await tick();
  assert.equal(store.has(FEED_CACHE_KEY), true, "받은 첫 쪽은 오프라인용으로 보관돼 있다");
  let reload: Promise<void> = Promise.resolve();
  list.onMineDeleted(() => {
    const next = list.forgetMine(view);
    if (!next) return;
    view = next;
    reload = (async () => { await list.waitForDeletes(); view = gotPage(view, await svc.feedPage("base", "", null), true); })();
  });
  // 첫 번째 기록 지우기: state.tsx deleteRecord가 알릴 목록에 id를 넣고 afterRecordDeleted()를 부른다
  deleting.push("u1");
  svc.afterRecordDeleted();
  assert.deepEqual(view.rows, [], "서버가 답하기 전에 목록에서 바로 빠진다(전에는 새로고침 때까지 남았다)");
  await reload;
  assert.deepEqual(dishes(view.rows), ["flowtest", "김치찌개"], "서버가 들은 뒤 받은 첫 쪽에 starttest가 없다");
  assert.equal(store.has(FEED_CACHE_KEY), true, "다시 받은 첫 쪽(남은 내 기록 포함)이 새로 보관된다");
  // 두 번째 기록 지우기
  deleting.push("u2");
  svc.afterRecordDeleted();
  assert.deepEqual(view.rows, []);
  await reload;
  assert.deepEqual(dishes(view.rows), ["김치찌개"]);
  assert.deepEqual(heard, ["u1", "u2"]);
  // 내 카드가 없는 목록에서 또 지우면(예: 보내다 만 영상을 그만뒀다) 목록은 그대로다
  const before = view;
  svc.afterRecordDeleted();
  assert.equal(view, before);
});

// ---------------------------------------------------------------------------------------------------------------------------------------------
// 화면과 state.tsx의 연결(소스 글자)
const src = (...p: string[]) => readFileSync(path.join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");
const code = (text: string) => text.replace(/\/\*[\s\S]*?\*\//g, "").split("\n").map((l) => l.replace(/(^|\s)\/\/.*$/, "$1")).join("\n");   // 설명 글에 옛 방식도 나온다

test("둘러보기 화면: 지웠다는 알림에 내 카드가 있을 수 있는 목록을 비우고 첫 쪽을 다시 받으며, 요청 앞에서 서버가 듣기를 기다린다", () => {
  const explore = code(src("app", "(tabs)", "explore.tsx"));
  // 알림 구독은 화면이 살아 있는 동안만이다(onMineDeleted가 등록을 푸는 함수를 준다). 응답은 지운 뒤에 온 것만 쓰고, 보던 자리도 처음으로
  assert.match(explore, /useEffect\(\(\) => onMineDeleted\(\(\) => \{\n\s*const next = forgetMine\(left\.list\);\n\s*if \(!next\) return;\n\s*gen\.current\+\+;\n\s*left\.offset = 0;\n\s*setToTop\(false\);\n\s*setList\(\(\) => next\);\n\s*setForgot\(\(n\) => n \+ 1\);\n\s*\}\), \[\]\);/);
  // 비운 목록은 불러오기 효과가 다시 받는다(그 효과의 fresh 식은 그대로다)
  assert.match(explore, /const \[forgot, setForgot\] = useState\(0\);/);
  assert.match(explore, /const fresh = l\.key !== pageKey\(sort, asked\) \|\| \(!l\.rows\.length && !l\.done && !l\.failed && !l\.loading\);\n\s*if \(fresh\) void load\(true, sort, asked\);\n\s*\}, \[signedIn, sort, asked, forgot\]\);/);
  // 요청 앞에서 알릴 삭제가 서버에 닿기를 기다리고, 그 사이 더 새로운 요청이 있었으면 보내지 않는다
  assert.match(explore, /await waitForDeletes\(\);\n\s*if \(n !== gen\.current \|\| left\.list\.key !== key\) return;\n\s*const page = await feedPage\(srt, query, cursor\);\n\s*if \(n !== gen\.current \|\| left\.list\.key !== key\) return;/);
  // 효과와 그 의존성이 읽는 상태는 그 앞에서 선언한다(const를 선언 전에 읽으면 죽은 구간에 걸려 화면이 열리지 않는다)
  assert.ok(explore.indexOf("const [forgot, setForgot]") < explore.indexOf("[signedIn, sort, asked, forgot]"));
  assert.ok(explore.indexOf("const [toTop, setToTop]") < explore.indexOf("onMineDeleted(() =>"));
  assert.ok(explore.indexOf("const gen = useRef(0)") < explore.indexOf("onMineDeleted(() =>"));
  // 화면은 앱의 기록(useApp)을 읽지 않는다. 지운 기록은 모듈 함수로 알려 받는다
  assert.ok(!/useApp\(/.test(explore));
});

test("state.tsx: 기록을 지우면 둘러보기에 알리고, 알릴 삭제가 있으면 목록 요청이 그것을 먼저 기다리게 하며, 서버 기록을 지우지 않는 비우기는 알리지 않는다", () => {
  const state = code(src("lib", "state.tsx"));
  assert.match(state, /import \{ keptCard, tellDeletesFirst \} from "\.\/explorelist";/);
  assert.match(state, /import \{ afterRecordDeleted \} from "\.\/feedsvc";/);
  // deleteRecord: 기록·영상·초안을 지우고 서버에 알린 다음에 둘러보기에 알린다(tests/draftdelete969.test.ts가 앞의 두 줄을 지킨다)
  const del = state.slice(state.indexOf("deleteRecord: async (id) => {"), state.indexOf("setMarkDefault: (v) =>"));
  assert.ok(del.length > 100, "deleteRecord를 찾았다");
  assert.match(del, /commit\(\(d\) => afterDelete\(d, id\)\);\s*await forgetDraftsOf\(\[id\]\);\s*if \(asking\.current\) void asking\.current\.poke\(\); else tellServer\(\)\.catch\(\(\) => \{\}\);\s*afterRecordDeleted\(\);\s*\},/);
  // 이 기기의 기록 모두 지우기·로그아웃 비우기는 서버의 기록을 지우지 않는다: 서버 피드의 내 카드는 그대로다
  const reset = state.slice(state.indexOf("resetAll: async () => {"), state.indexOf("wipeForLogout: async"));
  assert.ok(reset.length > 100, "resetAll을 찾았다");
  assert.ok(!reset.includes("afterRecordDeleted"));
  const wipe = state.slice(state.indexOf("wipeForLogout: async"), state.indexOf("cardByKey: (key) =>"));
  assert.ok(wipe.length > 100, "wipeForLogout을 찾았다");
  assert.ok(!wipe.includes("afterRecordDeleted"));
  // 알릴 삭제가 있으면 서버에 알리는 일을, 없으면 null을 주는 함수를 올려 두고, 앱 상태가 내려갈 때 거둔다
  assert.match(state, /tellDeletesFirst\(\(\) => \(ref\.current\.deleting\.length \? tellServer\(\)\.catch\(\(\) => \{\}\) : null\)\);\n\s*return \(\) => tellDeletesFirst\(null\);/);
});

test("feedsvc.ts: 지운 뒤의 일은 두 가지(화면 알림·보관본 정리)이고 지우는 일을 실패하게 하지 않는다", () => {
  const svc = code(src("lib", "feedsvc.ts"));
  assert.match(svc, /export function afterRecordDeleted\(\): void \{\n\s*void forgetSavedMine\(\);\n\s*mineDeleted\(\);\n\s*\}/);
  assert.match(svc, /if \(savedHasMine\(await AsyncStorage\.getItem\(FEED_CACHE_KEY\)\)\) await AsyncStorage\.removeItem\(FEED_CACHE_KEY\);/);
  // 목록을 받는 호출은 그대로다(기다림은 호출하는 화면이 앞에 둔다)
  assert.match(svc, /call\(feedPath\(sort, q, cursor\)\)/);
});
