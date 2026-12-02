// 둘러보기 목록 (S15P31E109-892): 20개씩 보여 주는 무한 스크롤, "맨 위로"가 나오는 자리, 영상을 보고 돌아왔을 때 보던 자리 되살리기.
// S15P31E109-912부터 목록은 서버 피드가 20개씩 쪽으로 준다(아래 "서버 피드"). rowsShown·nextShown은 내 요리(melist) 등 손에 든 목록용으로 남는다.
// 순수 함수라 React 없이 단위 시험을 한다(tests/explorelist.test.ts). 화면은 app/(tabs)/explore.tsx.
import { isNoLogin } from "./authcore";
import { noAnswer } from "./netfail";
import type { Card } from "./types";

/** 한 번에 그리는 영상 수 (서버 피드 한 쪽의 크기) */
export const PAGE_SIZE = 20;
/** S15P31E109-927: 둘러보기 서버 피드 한 쪽의 크기(10개씩, 장효준 지시 11/17). 내 요리(PAGE_SIZE)는 20개 그대로 */
export const FEED_PAGE_SIZE = 10;
/** "맨 위로"는 화면 높이의 이만큼 내려가면 나온다 */
export const TOP_AFTER_SCREENS = 2;

export type SortKey = "base" | "short" | "steps" | "popular";

/** 지금 그리는 줄: 앞에서부터 shown개(처음엔 20, 끝에 닿을 때마다 20씩 늘어난다). 목록이 더 짧으면 있는 만큼 */
export const rowsShown = <T>(rows: readonly T[], shown: number): T[] => rows.slice(0, Math.max(PAGE_SIZE, Math.floor(shown) || 0));

/** 아직 그리지 않은 영상이 남았는가 (없으면 "모든 영상을 다 봤어요") */
export const hasMore = (shown: number, total: number): boolean => shown < total;

/** 끝에 닿았을 때의 개수: 다음 20개. 더 보여 줄 게 없으면 그대로여서 상태가 바뀌지 않는다 */
export const nextShown = (shown: number, total: number): number => (hasMore(shown, total) ? shown + PAGE_SIZE : shown);

/** "맨 위로"를 보일 때: 화면 높이의 2배 이상 내려갔을 때. 화면 높이를 아직 모르면(0) 보이지 않는다 */
export const showToTop = (offset: number, viewport: number): boolean => viewport > 0 && offset >= viewport * TOP_AFTER_SCREENS;

/**
 * 기억해 둔 자리로 가 달라고 할 수 있는가: 되살릴 자리가 있고 목록이 화면 높이와 내용을 가졌을 때. 새로 만든 긴 목록은 그릴수록 줄 높이를 재서
 * 내용 높이가 어림으로 시작해 자라므로, 한 번에 닿지 못하면 내용이 자랄 때마다 다시 부탁한다(닿을 때까지, 사용자가 만지기 전까지).
 */
export const canRestore = (offset: number, content: number, viewport: number): boolean => offset > 0 && viewport > 0 && content > viewport;

/** 기억해 둔 자리에 닿았는가(1~2px 모자라도 같은 자리) */
export const isRestored = (offset: number, at: number): boolean => at >= offset - 2;

/**
 * 둘러보기 화면이 마지막에 있던 모습. 모듈에 두는 값이다: 탭 화면은 영상 위로 다른 화면이 열려도 그대로 살아 있지만, 어떤 브라우저는 숨겨 둔
 * 목록의 스크롤 자리를 잊고, 화면이 다시 만들어지면 상태가 비어 있다. 그때 검색·정렬·불러온 개수·자리를 여기서 되살린다.
 * S15P31E109-912: 받은 서버 목록(쪽들과 다음 커서)도 여기에 둔다. 다시 만들어진 화면이 서버를 다시 부르지 않고 같은 줄로 돌아온다.
 */
export type ExploreView = { q: string; sort: SortKey; offset: number; list: FeedList };
export const freshView = (): ExploreView => ({ q: "", sort: "base", offset: 0, list: emptyList() });

// ---------------------------------------------------------------------------------------------------------------------------------------------
// S15P31E109-912: 둘러보기 서버 피드. 목록은 이제 서버(GET /feed/videos)가 20개씩 커서로 나눠 준다(설계 design_proposals/explore-server-feed-design-20261117.md
// 4.1절). 아래는 그 쪽(page)을 받아 카드로 바꾸고, 이어 붙이고, 끝·실패·오프라인을 가르는 순수 함수다. 앱에 담겨 있던 팀 영상 9편은 앱에서 빠지고
// 서버 피드 항목이 됐다(같은 key "f03c4a9ca" 등을 써서 따라 한 수가 이어진다). 보내고 받는 부분은 lib/feedsvc.ts, 화면은 app/(tabs)/explore.tsx.

/** 서버가 받는 정렬 이름(4.1절). 화면의 정렬 키와 같다: base=올린 순, popular=인기순, short=짧은 영상, steps=단계 많은 순 */
export const FEED_SORTS: readonly SortKey[] = ["base", "popular", "short", "steps"];
/** 검색어 최대 길이(서버 1~30자) */
export const FEED_Q_MAX = 30;
/** 피드 요청 제한 시간: 응답 없는 와이파이에서 무한 스피너 대신 "인터넷 연결" 실패로 본다 */
export const FEED_WAIT_MS = 15_000;

/** 서버 피드 항목(4.1절 응답의 items[]) */
export type FeedItem = {
  id: string; dish: string; by: string; duration: number; portrait?: boolean; letterbox?: boolean;
  steps: { label: string; start: number; end: number }[]; step_count?: number; follow_count?: number;
  cover_url?: string | null; video_url?: string | null; mine?: boolean; team?: boolean;
};
/** 서버 피드에서 온 카드: Card에 따라 한 수, 내 기록 여부, 주소 만료 시각(ms), 오프라인 보관본 표시를 더한다 */
// team (-912): the server marks the team videos that left the app; their `by` keeps the team member's name, so the app does not guess from it
export type FeedCard = Card & { feed: true; follows: number; mine: boolean; team?: boolean; expires?: number; offline?: boolean };
export type FeedPage = { cards: FeedCard[]; next: string | null; expires?: number };

/** 검색어를 서버에 보낼 모양으로: 공백을 무시하는 검색이라 공백을 지우고 30자에서 자른다. 비면 "" (보내지 않는다) */
export const feedQuery = (q: string): string => q.replace(/\s+/g, "").slice(0, FEED_Q_MAX);

/** 한 목록(정렬+검색어)의 이름. 정렬이나 검색어가 바뀌면 커서를 버린다(서버도 다른 커서는 400 cursor_mismatch) */
export const pageKey = (sort: SortKey, q: string): string => `${sort}|${feedQuery(q)}`;

/** GET 주소: /feed/videos?limit=20&sort=…[&q=…][&cursor=…] */
export function feedPath(sort: SortKey, q: string, cursor?: string | null, limit = FEED_PAGE_SIZE): string {
  const p = [`limit=${limit}`, `sort=${encodeURIComponent(FEED_SORTS.includes(sort) ? sort : "base")}`];
  const qq = feedQuery(q);
  if (qq) p.push(`q=${encodeURIComponent(qq)}`);
  if (cursor) p.push(`cursor=${encodeURIComponent(cursor)}`);
  return `/feed/videos?${p.join("&")}`;
}

/** 서버가 준 상대 주소("/api/app/v1/feed/media/…")를 서버 주소(origin) 기준 절대 주소로. 이미 절대면 그대로, 없으면 undefined */
export function absolute(origin: string, url: unknown): string | undefined {
  if (typeof url !== "string" || !url) return undefined;
  if (/^https?:\/\//i.test(url)) return url;
  return origin.replace(/\/+$/, "") + (url.startsWith("/") ? url : `/${url}`);
}

/** 앱 서비스 주소(…/api/app/v1)에서 origin(https://host)만 */
export const originOf = (root: string): string => /^(https?:\/\/[^/]+)/i.exec(root)?.[1] ?? "";

const num = (v: unknown, d = 0) => (typeof v === "number" && Number.isFinite(v) ? v : d);

/** 항목 하나를 카드로. 모양이 틀린 항목(id·dish 없음, 길이 0)은 null로 버린다 */
export function feedCard(x: unknown, origin: string, expires?: number): FeedCard | null {
  const i = (x ?? {}) as Partial<FeedItem>;
  if (typeof i.id !== "string" || !i.id || typeof i.dish !== "string" || !i.dish) return null;
  const duration = num(i.duration);
  if (!(duration > 0)) return null;
  const steps = Array.isArray(i.steps) ? i.steps.filter((s) => s && typeof s.label === "string").map((s) => ({ label: s.label, start: num(s.start), end: num(s.end) })) : [];
  const video = absolute(origin, i.video_url), cover = absolute(origin, i.cover_url);
  return {
    key: i.id, dish: i.dish, by: typeof i.by === "string" && i.by ? i.by : "참여자", duration, steps, portrait: !!i.portrait, letterbox: !!i.letterbox,
    ...(video ? { video: { uri: video } } : {}), ...(cover ? { cover } : {}),
    feed: true, follows: Math.max(0, Math.floor(num(i.follow_count))), mine: !!i.mine, team: i.team === true, ...(expires ? { expires } : {}),
  };
}

/** 응답 전체를 쪽으로. items가 배열이 아니면 빈 쪽이고 끝이다 */
export function parsePage(json: unknown, origin: string): FeedPage {
  const j = (json ?? {}) as { items?: unknown; next_cursor?: unknown; url_expires_at?: unknown };
  const at = typeof j.url_expires_at === "string" ? Date.parse(j.url_expires_at) : NaN;
  const expires = Number.isFinite(at) ? at : undefined;
  const cards = Array.isArray(j.items) ? j.items.map((x) => feedCard(x, origin, expires)).filter((c): c is FeedCard => !!c) : [];
  return { cards, next: typeof j.next_cursor === "string" && j.next_cursor ? j.next_cursor : null, ...(expires ? { expires } : {}) };
}

/** 받은 쪽을 이어 붙인다. 인기순은 쪽 사이에 순서가 흔들릴 수 있어서 이미 있는 id는 버린다(먼저 받은 자리를 지킨다) */
export function mergePage<T extends { key: string }>(rows: readonly T[], page: readonly T[]): T[] {
  const seen = new Set(rows.map((r) => r.key));
  const out = rows.slice();
  for (const r of page) if (!seen.has(r.key)) { seen.add(r.key); out.push(r); }
  return out;
}

export type FeedFailure = { kind: "offline" | "login" | "busy" | "other"; title: string; hint: string };

/** 서버 목록의 상태. 화면(explore.tsx)은 모듈에 하나 두고(보던 자리 되살리기) 이 함수들로만 바꾼다 */
export type FeedList = {
  key: string;                 // pageKey(sort, q)
  rows: FeedCard[];
  cursor: string | null;       // 다음 쪽 커서
  done: boolean;               // 서버가 next_cursor=null을 줬다: "모든 영상을 다 봤어요"
  loading: "first" | "more" | null;
  failed: FeedFailure | null;  // 첫 쪽 실패(목록 대신 이유와 다시 시도)
  moreFailed: boolean;         // 다음 쪽 실패(받은 줄은 두고 끝에 "더 불러오지 못했어요 · 다시")
  savedAt?: number;            // 오프라인이라 보관한 첫 쪽을 보여 주는 중: 그 목록을 받은 시각(ms)
};
export const emptyList = (key = pageKey("base", "")): FeedList => ({ key, rows: [], cursor: null, done: false, loading: null, failed: null, moreFailed: false });

/** 다음 쪽을 부를 때인가: onEndReachedThreshold가 연달아 불러도 읽는 중이면 한 번만, 끝났거나 실패 줄이 떠 있거나 보관본이면 부르지 않는다 */
export const shouldLoad = (l: FeedList): boolean => !l.loading && !l.done && !l.failed && !l.moreFailed && l.savedAt === undefined && l.rows.length > 0 && !!l.cursor;

/** 쪽이 왔다: 첫 쪽이면 목록을 새로, 다음 쪽이면 이어 붙인다 */
export function gotPage(l: FeedList, page: FeedPage, first: boolean): FeedList {
  return { ...l, rows: first ? mergePage([], page.cards) : mergePage(l.rows, page.cards), cursor: page.next, done: !page.next, loading: null, failed: null, moreFailed: false, savedAt: undefined };
}

/** 실패했다: 첫 쪽이면 이유를, 다음 쪽이면 실패 줄을. 오프라인 첫 쪽에 보관본이 있으면 그것을 보여 준다(savedAt) */
export function pageFailed(l: FeedList, failure: FeedFailure, first: boolean, saved?: { at: number; rows: FeedCard[] } | null): FeedList {
  if (!first) return { ...l, loading: null, moreFailed: true };
  if (failure.kind === "offline" && saved && saved.rows.length) return { ...l, rows: saved.rows, cursor: null, done: true, loading: null, failed: null, moreFailed: false, savedAt: saved.at };
  return { ...l, rows: [], cursor: null, done: false, loading: null, failed: failure, moreFailed: false, savedAt: undefined };
}

/** 왜 목록을 못 받았는지 한 줄로(순위 화면 rankingFailure와 같은 기준). 로그인 토큰이 없는 것은 로그인한 휴대폰이면 오프라인이다(토큰은 연결이 있어야 갱신된다).
 *  로그인하지 않은 휴대폰은 화면이 먼저 hasLogin()으로 걸러 로그인 안내를 보여 준다. */
export function feedFailure(e: unknown): FeedFailure {
  const status = ((e ?? {}) as { status?: unknown }).status;
  const st = typeof status === "number" ? status : undefined;
  if (noAnswer(e) || (st === undefined && isNoLogin(e))) return { kind: "offline", title: "인터넷에 연결되지 않아 영상 목록을 불러오지 못했어요", hint: "연결을 확인한 뒤 다시 시도해 주세요." };
  if (st === 401 || st === 403) return { kind: "login", title: "로그인이 끝나서 영상 목록을 불러오지 못했어요", hint: "다시 로그인하면 다른 참여자의 요리 영상을 볼 수 있어요." };
  if (st === 429 || (st !== undefined && st >= 500)) return { kind: "busy", title: "서버가 잠시 바빠서 영상 목록을 불러오지 못했어요", hint: "잠시 뒤 다시 시도해 주세요." };
  return { kind: "other", title: "영상 목록을 불러오지 못했어요", hint: "잠시 뒤 다시 시도해 주세요." };
}

// ---- 오프라인 보관(첫 쪽만) ----
// 올린 순·검색어 없는 첫 쪽을 계정 이름과 받은 시각과 함께 보관한다. 서명 주소는 15분 뒤 만료되므로 보관본에는 영상·표지 주소를 남기지 않는다
// (영상 보기는 "인터넷이 연결되어야 볼 수 있어요"), 단계 글자는 그대로다. 계정이 다르면 보관본을 쓰지 않는다.
export const FEED_CACHE_KEY = "recipick-feed-v1";
export const cachesFirstPage = (sort: SortKey, q: string): boolean => sort === "base" && !feedQuery(q);

/** 보관할 카드: 영상·표지 주소와 만료 시각을 뺀다 */
export const offlineCard = (c: FeedCard): FeedCard => {
  const { video: _v, cover: _c, expires: _e, ...rest } = c;
  return { ...rest, offline: true };
};
export const cacheText = (account: string, at: number, rows: readonly FeedCard[]): string => JSON.stringify({ v: 1, account, at, rows: rows.map(offlineCard) });

/** 보관본 읽기: 계정이 같고 모양이 맞을 때만 */
export function readCache(text: string | null | undefined, account: string | null): { at: number; rows: FeedCard[] } | null {
  if (!text || !account) return null;
  try {
    const j = JSON.parse(text) as { v?: unknown; account?: unknown; at?: unknown; rows?: unknown };
    if (j.v !== 1 || j.account !== account || typeof j.at !== "number" || !Array.isArray(j.rows)) return null;
    const rows = (j.rows as FeedCard[]).filter((r) => !!r && typeof r.key === "string" && typeof r.dish === "string" && Array.isArray(r.steps))
      .map((r) => offlineCard({ ...r, feed: true, follows: num(r.follows), mine: !!r.mine, team: r.team === true }));
    return { at: j.at, rows };
  } catch { return null; }
}

/** 보관본 안에서 검색: 오프라인일 때는 받은 목록 안에서만 거른다 */
export const searchSaved = (rows: readonly FeedCard[], q: string): FeedCard[] => {
  const qq = feedQuery(q);
  return qq ? rows.filter((r) => r.dish.replace(/\s+/g, "").includes(qq)) : rows.slice();
};

/** "HH:MM에 받은 목록이에요" */
export const savedLine = (at: number): string => {
  const d = new Date(at);
  return `오프라인 · ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}에 받은 목록이에요. 인터넷에 연결하면 새 영상을 볼 수 있어요.`;
};

/** 서명 주소가 곧(1분 안에) 만료되거나 이미 만료됐는가: 영상 보기가 열기 전에 새 주소를 받는다 */
export const urlStale = (c: { expires?: number }, now = Date.now()): boolean => c.expires !== undefined && c.expires - 60_000 <= now;

// ---- 서버 카드 보관함(모듈) ----
// 영상 보기·단계별 보기·샘플 체험은 key로 카드를 찾는다(state.tsx cardByKey). 서버 항목은 내 기록이 아니므로 여기에 둔다. 카드마다 그 카드를 받은
// 요청(정렬·검색어·커서)을 함께 두어, 주소가 만료되면 같은 쪽을 다시 받아 새 주소를 얻는다.
export type FeedOrigin = { sort: SortKey; q: string; cursor: string | null };
const kept = new Map<string, { card: FeedCard; from: FeedOrigin }>();
export function keepCards(cards: readonly FeedCard[], from: FeedOrigin): void {
  for (const card of cards) { const old = kept.get(card.key); if (!card.offline || !old || old.card.offline) kept.set(card.key, { card, from }); }
}
export const keptCard = (key: string): FeedCard | undefined => kept.get(key)?.card;
export const keptOrigin = (key: string): FeedOrigin | undefined => kept.get(key)?.from;
export const forgetKept = (): void => kept.clear();

// ---------------------------------------------------------------------------------------------------------------------------------------------
// S15P31E109-974: 내 기록을 지웠을 때. 위의 ExploreView는 받은 쪽들을 화면 모듈에 두고, 탭이 다시 보여도 서버를 다시 부르지 않는다. 그래서 기록을 지워도
// 그 기록의 카드(서버가 mine으로 표시하는 내 영상)가 새로 고침 전까지 목록에 남았다. 서버는 지운 기록을 다음 요청부터 목록에서 뺀다(FeedApi VISIBLE).
// 앱이 할 일은 셋이다: 지웠다고 화면에 알려 목록을 비우고 첫 쪽을 다시 받게 하고(mineDeleted), 그 요청이 서버가 지웠다는 말을 들은 뒤에 나가게 하고
// (waitForDeletes), 오프라인 보관본에서도 뺀다(savedHasMine으로 가리고, 지우는 일은 feedsvc.ts forgetSavedMine).

/** 이 목록이 내 카드를 보이고 있거나 받는 중이라 곧 보일 수 있는가. 아니면 지운 기록의 카드는 이 목록에 없다(서버는 내 영상만 mine으로 표시한다) */
export const mayShowMine = (l: FeedList): boolean => l.loading !== null || l.rows.some((r) => r.mine);

/** 내 기록을 지웠을 때 화면이 기억하는 목록: 내 카드가 있을 수 있으면 같은 검색의 빈 목록(첫 쪽을 다시 받는다), 아니면 null(그대로 둔다) */
export const forgetMine = (l: FeedList): FeedList | null => (mayShowMine(l) ? emptyList(l.key) : null);

/** 보관한 첫 쪽(FEED_CACHE_KEY에 둔 글자)에 내 기록 카드가 있는가. 없거나 깨졌으면 false */
export function savedHasMine(text: string | null | undefined): boolean {
  if (!text) return false;
  try {
    const rows = (JSON.parse(text) as { rows?: unknown } | null)?.rows;
    return Array.isArray(rows) && rows.some((r) => (r as { mine?: unknown } | null)?.mine === true);
  } catch { return false; }
}

// 화면이 등록해 두면 내 기록을 지울 때마다 불린다(이 모듈이 화면을 알지 못하게 함수로 받는다). 하나가 던져도 지우는 일과 다른 화면은 그대로 간다
const deletedListeners = new Set<() => void>();
export function onMineDeleted(f: () => void): () => void {
  deletedListeners.add(f);
  return () => { deletedListeners.delete(f); };
}
export function mineDeleted(): void {
  for (const f of [...deletedListeners]) { try { f(); } catch { /* the screen's own trouble must not undo a deletion */ } }
}

// 목록 요청 앞에 둔다. 지운 기록은 서버가 지웠다는 말을 들은 뒤의 목록에서야 빠지므로, 알리는 중인 삭제가 있으면 그것이 끝나기를 기다린다
// (state.tsx가 "알리지 못한 삭제가 있으면 알리고 그 약속을, 없으면 null을" 주는 함수를 등록한다). 서버가 느리거나 오프라인이어도 FEED_HOLD_MS를 넘기지 않는다.
export type DeletesTold = () => Promise<unknown> | null | undefined;
export const FEED_HOLD_MS = 3_000;
let toldFirst: DeletesTold | null = null;
export const tellDeletesFirst = (f: DeletesTold | null): void => { toldFirst = f; };
export function waitForDeletes(ms = FEED_HOLD_MS): Promise<void> {
  let told: Promise<unknown> | null | undefined = null;
  try { told = toldFirst?.(); } catch { /* nothing to wait for */ }
  if (!told) return Promise.resolve();
  const pending = told;
  return new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, ms);
    const done = () => { clearTimeout(timer); resolve(); };
    pending.then(done, done);
  });
}
