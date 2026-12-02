// 둘러보기 서버 피드 (S15P31E109-912): 보내고 받는 부분. 무엇을 보내고 받은 것을 어떻게 읽는지는 explorelist.ts(순수, 단위 시험)에 있다.
// 설계와 API 계약: design_proposals/explore-server-feed-design-20261117.md 4절.
//
//   feedPage        GET /feed/videos?limit=20&sort=…&q=…&cursor=…  (로그인 필요, Bearer). 받은 카드는 key로 찾을 수 있게 모듈 보관함에 둔다
//   savedFirstPage  오프라인일 때 보여 줄 마지막 첫 쪽(올린 순·검색어 없음). 계정별로 하나, 영상·표지 주소 없이 보관한다
//   refreshCard     서명 주소(15분)가 만료된 카드: 그 카드를 받은 쪽을 다시 받아 새 주소를 얻는다
//   afterRecordDeleted  내 기록을 지웠다(S15P31E109-974): 둘러보기 화면의 목록은 비워 다시 받고, 오프라인 보관본(내 카드가 든 것)은 지운다
//   feedVisibility / setFeedVisible   GET·PUT /records/{clientId}/feed: 내 기록을 둘러보기에 보일지(본인 숨김, 기본은 보임)
//   sampleFromFeed  홈의 "샘플로 먼저 해 보기": 앱에 담긴 영상이 없어져서 서버 피드의 팀 영상 한 편을 쓴다(인터넷 필요)
import AsyncStorage from "@react-native-async-storage/async-storage";
import { call, cashAccountKey, serviceRoot } from "./appsvc";
import {
  cacheText, cachesFirstPage, FEED_CACHE_KEY, FEED_WAIT_MS, feedPath, keepCards, keptCard, keptOrigin, mineDeleted, originOf, parsePage, readCache, savedHasMine,
  type FeedCard, type FeedPage, type SortKey,
} from "./explorelist";
import { withTimeout } from "./ranking";

/** 한 쪽 받기. 응답 없는 연결은 15초 뒤 "연결 끊김"(status 0)으로 실패한다 */
export async function feedPage(sort: SortKey, q: string, cursor: string | null): Promise<FeedPage> {
  const origin = originOf(await serviceRoot());
  const json = await withTimeout(call(feedPath(sort, q, cursor)), FEED_WAIT_MS);
  const page = parsePage(json, origin);
  keepCards(page.cards, { sort, q, cursor });
  if (!cursor && cachesFirstPage(sort, q)) void saveFirstPage(page.cards);
  return page;
}

async function saveFirstPage(rows: FeedCard[]) {
  try {
    const account = await cashAccountKey();
    if (!account) return;
    await AsyncStorage.setItem(FEED_CACHE_KEY, cacheText(account, Date.now(), rows));
  } catch { /* storage blocked: there is just no saved list */ }
}

/** 이 계정이 마지막으로 받은 첫 쪽(없거나 다른 계정 것이면 null). 다른 계정의 보관본은 지운다 */
export async function savedFirstPage(): Promise<{ at: number; rows: FeedCard[] } | null> {
  try {
    const [text, account] = await Promise.all([AsyncStorage.getItem(FEED_CACHE_KEY), cashAccountKey()]);
    const saved = readCache(text, account);
    if (!saved && text) await AsyncStorage.removeItem(FEED_CACHE_KEY);
    if (saved) keepCards(saved.rows, { sort: "base", q: "", cursor: null });
    return saved;
  } catch { return null; }
}

/**
 * S15P31E109-974: 보관한 첫 쪽에 내 기록 카드가 있으면 그 보관본을 지운다. 지운 기록이 오프라인 목록에 다시 나오지 않게 하려는 것이고, 다음에 받는 첫 쪽이
 * 새로 보관된다. 계정은 가리지 않는다(다른 계정 것은 어차피 쓰이지 않고 savedFirstPage가 지운다). 저장소를 못 쓰면 지울 보관본도 없다.
 */
export async function forgetSavedMine(): Promise<void> {
  try {
    if (savedHasMine(await AsyncStorage.getItem(FEED_CACHE_KEY))) await AsyncStorage.removeItem(FEED_CACHE_KEY);
  } catch { /* storage blocked: there is no saved list to forget */ }
}

/**
 * S15P31E109-974 (state.tsx deleteRecord): 내 기록을 지웠다. 둘러보기가 그 카드를 그대로 가지지 않게 한다. 화면의 목록은 비워 첫 쪽을 다시 받고(서버가 지웠다는 말을
 * 들은 뒤에 나간다, waitForDeletes), 오프라인 보관본은 지운다. 기다리지 않고 끝나며, 지우는 일을 실패하게 하지 않는다.
 */
export function afterRecordDeleted(): void {
  void forgetSavedMine();
  mineDeleted();
}

/** 주소가 만료된 카드의 새 모습(그 카드를 받은 쪽을 다시 받는다). 찾지 못하면 null */
export async function refreshCard(key: string): Promise<FeedCard | null> {
  const from = keptOrigin(key);
  if (!from) return null;
  try {
    const page = await feedPage(from.sort, from.q, from.cursor);
    return page.cards.find((c) => c.key === key) ?? null;
  } catch { return null; }
}

export type FeedVisibility = { visible: boolean; state?: "ready" | "pending" | "none" };
export const feedVisibility = async (clientId: string): Promise<FeedVisibility> => {
  const r = (await withTimeout(call(`/records/${encodeURIComponent(clientId)}/feed`), FEED_WAIT_MS)) as Partial<FeedVisibility> | null;
  return { visible: r?.visible !== false, ...(r?.state ? { state: r.state } : {}) };
};
export const setFeedVisible = async (clientId: string, visible: boolean): Promise<boolean> => {
  const r = (await withTimeout(call(`/records/${encodeURIComponent(clientId)}/feed`, { method: "PUT", body: JSON.stringify({ visible }) }), FEED_WAIT_MS)) as { visible?: unknown } | null;
  return typeof r?.visible === "boolean" ? r.visible : visible;
};

// ---- 샘플 체험 ----
/** 샘플로 쓰던 팀 영상(청경채 볶음, 216초). 서버 피드에도 같은 key로 들어간다(설계 3.2절) */
export const SAMPLE_KEY = "f03c4a9ca";
const fitsSample = (c: FeedCard) => !!c.video && !c.mine && c.duration >= 60 && c.duration <= 300 && c.steps.length >= 3;

/** 샘플로 쓸 서버 피드 카드 한 편: 정해 둔 팀 영상, 없으면 올린 순 첫 쪽에서 5분 이하·3단계 이상인 영상. 실패하면 throw(오프라인 등) */
export async function sampleFromFeed(): Promise<FeedCard | null> {
  const known = keptCard(SAMPLE_KEY);
  if (known?.video && !known.offline && !(known.expires !== undefined && known.expires - 60_000 <= Date.now())) return known;
  const page = await feedPage("base", "", null);
  let pick = page.cards.find((c) => c.key === SAMPLE_KEY && !!c.video) ?? page.cards.find(fitsSample);
  if (!pick) pick = (await feedPage("short", "", null)).cards.find(fitsSample);
  return pick ?? null;
}
