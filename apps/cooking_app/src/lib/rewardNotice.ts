// 지급 알림 (S15P31E109-932): 운영자가 [지급]을 누른 영상을 앱이 처음 알게 되면 휴대폰 알림 "10,000원이 들어왔어요"를 띄운다.
// 판독 끝남 알림(splitJobStore.ts noticeSplitEnd)과 같은 방식: expo-notifications를 필요할 때 불러 이 휴대폰 안에서만 띄우고(서버 푸시 아님),
// 권한을 여기서 새로 묻지 않는다. 권한이 없으면 알림만 없고, 포인트 화면의 "방금" 배지와 내 요리 칩은 그대로 보인다.
// 무엇을 알릴지는 participationrewards.ts paidNoticePlan(순수, 시험 있음)이 정하고, 여기서는 알린 id를 계정마다 휴대폰에 적고 알림을 띄운다.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { Platform } from "react-native";
import { won } from "./cashpoints";
import { paidNoticePlan, REWARD_NOTICE_KIND, type ParticipationRewards } from "./participationrewards";

// { [계정 열쇠]: 이미 알린 지급[] }. S15P31E109-938부터 한 칸은 "기록 id@지급 결정 시각"(participationrewards.paidKey)이다.
// 그 전 앱이 적은 칸(기록 id만)도 같은 이름 아래 그대로 읽힌다: 처음 읽을 때 새 형식으로 바꿔 적고 다시 알리지 않는다
const KEY = "cooking-reward-paid-noticed-v1";
type Notifications = typeof import("expo-notifications");
function native(): Notifications | null {
  if (Platform.OS === "web") return null;
  try { return require("expo-notifications") as Notifications; } catch { return null; }
}

async function readAll(): Promise<Record<string, string[]>> {
  try {
    const v: unknown = JSON.parse((await AsyncStorage.getItem(KEY)) ?? "{}");
    if (!v || typeof v !== "object" || Array.isArray(v)) return {};
    return Object.fromEntries(Object.entries(v).filter(([, ids]) => Array.isArray(ids))
      .map(([k, ids]) => [k, (ids as unknown[]).filter((x): x is string => typeof x === "string")]));
  } catch { return {}; }
}

// 홈·내 요리·포인트가 거의 동시에 물어도 같은 지급을 두 번 알리지 않게 한 번에 하나씩
let tail: Promise<unknown> = Promise.resolve();
/** account: appsvc.cashAccountKey(서버 주소 + 로그인 계정). dish: 기록 id → 요리 이름 */
export function noticeNewPaid(account: string, r: ParticipationRewards, dish: (clientId: string) => string): Promise<void> {
  const run = tail.then(async () => {
    const all = await readAll();
    const known = Object.prototype.hasOwnProperty.call(all, account) ? all[account] : null;
    const plan = paidNoticePlan(r, known, dish, won);
    if (!plan.changed) return;
    // 먼저 적고 나서 띄운다: 적기 전에 앱이 꺼져도 같은 알림이 두 번 뜨지 않는 쪽을 고른다
    await AsyncStorage.setItem(KEY, JSON.stringify({ ...all, [account]: plan.seen }));
    if (!plan.notice) return;
    const n = native(); if (!n) return;
    if (!(await n.getPermissionsAsync()).granted) return;
    await n.scheduleNotificationAsync({ content: { title: plan.notice.title, body: plan.notice.body, data: { kind: REWARD_NOTICE_KIND } }, trigger: null });
  }).catch(() => { /* 알림은 덤: 화면의 칩·금액이 같은 소식을 보인다 */ });
  tail = run;
  return run;
}
