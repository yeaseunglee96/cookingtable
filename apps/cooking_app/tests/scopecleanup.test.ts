// S15P31E109-889 (11/16 결정): 친구 기능을 앱에서 뺐고, 공유 채널을 유튜브 숏폼·인스타그램 릴스·블로그로 줄였고, 둘러보기의 '오늘의 영상' 고정을
// 없앴고, 주간 미션을 홈에서 포인트 화면으로 옮겼다. 채널 규칙(lib/channels.ts)은 값으로 확인하고, 화면은 기기 없이 그려지지 않으므로
// 소스 글자로 확인한다(tests/loginroute.test.ts, tests/largefont.test.ts 와 같은 방식).
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { isShownKind, SHOW_INSTAGRAM_STORY, SHOW_NAVER_CAFE_LINK, SHOWN_SHARE_KINDS, shownKind } from "../src/lib/channels";

const root = join(__dirname, "..", "src");
const src = (...p: string[]) => readFileSync(join(root, ...p), "utf8");
const walk = (dir: string): string[] => readdirSync(dir).flatMap((f) => { const q = join(dir, f); return statSync(q).isDirectory() ? walk(q) : /\.tsx?$/.test(f) ? [q] : []; });
const rel = (file: string) => file.slice(root.length + 1).split(String.fromCharCode(92)).join("/");
const exists = (...p: string[]) => { try { statSync(join(root, ...p)); return true; } catch { return false; } };
const code = (text: string) => text.replace(/^\s*\/\/.*$/gm, "");   // the notes that explain a removal still name the removed thing

test("공유 채널은 블로그 글과 숏폼(유튜브 숏츠·인스타그램 릴스)만 보이고, 카페·SNS 카드·스토리·네이버 연결 줄은 꺼져 있다", () => {
  assert.deepEqual([...SHOWN_SHARE_KINDS], ["blog", "video"]);
  assert.equal(isShownKind("blog"), true);
  assert.equal(isShownKind("video"), true);
  for (const hidden of ["sns", "cafe", "", "x", undefined, null, 3]) assert.equal(isShownKind(hidden), false, String(hidden));
  assert.equal(SHOW_INSTAGRAM_STORY, false);
  assert.equal(SHOW_NAVER_CAFE_LINK, false);
});

test("숨긴 종류나 모르는 값으로 연 공유 주소는 블로그 탭이 되고, 보이는 종류는 그대로 열린다", () => {
  assert.equal(shownKind("blog"), "blog");
  assert.equal(shownKind("video"), "video");
  for (const old of ["cafe", "sns", "", "x", undefined, null, ["cafe"]]) assert.equal(shownKind(old), "blog", String(old));
});

test("친구 기능: 앱 코드가 /friends 를 부르거나 친구 순위·초대 코드를 그리지 않고, 말도 남기지 않는다", () => {
  const hits = walk(root).filter((f) => /\/friends|scope=friends|addFriend|removeFriend|친구 코드|초대 코드/.test(code(readFileSync(f, "utf8")))).map(rel);
  assert.deepEqual(hits, []);
  // 목소리 이름("차분한 친구")은 친구 기능이 아니므로 화면 세 곳만 본다
  for (const f of [["app", "ranking.tsx"], ["app", "login.tsx"], ["app", "(tabs)", "settings.tsx"]]) assert.ok(!src(...f).includes("친구"), f.join("/"));
  // 서버의 순위는 전체 순위 한 가지로만 부른다
  assert.match(src("lib", "appsvc.ts"), /serverRanking = \(\): Promise<ServerRanking> => cachedSummary\("\/ranking\/weekly\?scope=all"\)/);
});

test("공유 채널: 카드의 공유 버튼·공유 화면의 탭·스토리 버튼·설정의 네이버 줄이 lib/channels.ts 를 거치고, 만드는 코드는 남아 있다", () => {
  // 0.4.17: the card has one 공유 글 만들기 button that opens the first shown tab (the kinds are the tabs of the share screen)
  assert.match(src("app", "card.tsx"), /const firstKind = SHOWN_SHARE_KINDS\[0\] \?\? "blog";/);
  const share = src("app", "share", "[kind].tsx");
  assert.ok(share.includes("const kind = shownKind(asked)"), "an old /share/cafe link opens a shown tab");
  assert.ok(share.includes("SHOWN_SHARE_KINDS.map((k) => <Chip"), "the tabs are the shown kinds");
  assert.ok(!share.includes("Object.keys(TITLES)"), "the tabs are not every kind");
  assert.ok(share.includes("<CafePublish") && share.includes("<SnsCards") && share.includes("<CafePreview"), "the code that makes them stays, so they can come back");
  // the Instagram story button sits next to the reel in both short panels (browser and phone) and follows its switch
  const reels = share.split("\n").filter((l) => l.includes("<InstagramPublish") && l.includes("reel="));
  assert.equal(reels.length, 2);
  for (const l of reels) assert.ok(l.includes("story={SHOW_INSTAGRAM_STORY ?"), l.trim());
  // 설정 › 자동 게시: the group and the 네이버 카페 line both wait for the switch, and Instagram no longer promises photo cards or stories
  const settings = src("app", "(tabs)", "settings.tsx");
  assert.equal(settings.split("SHOW_NAVER_CAFE_LINK && ").length - 1, 3, "the status request, the group and the line");
  assert.ok(!settings.includes("사진·릴스·스토리"));
});

test("둘러보기: 위에 고정하는 '오늘의 영상' 카드가 없고 모든 영상이 고른 정렬 순서를 따른다", () => {
  const explore = code(src("app", "(tabs)", "explore.tsx"));
  assert.ok(!explore.includes("오늘의 영상"));
  assert.ok(!/st\.feature|const top\b/.test(explore));
  // S15P31E109-912: the order is the server feed's (the chosen sort goes with each page request)
  assert.match(explore, /feedPage\(srt, query, cursor\)/);
  // the search box stays as it was (tests/largefont.test.ts reads it)
  assert.ok(explore.includes('placeholder="요리 이름 찾기"'));
});

test("S15P31E109-922: 요리 점수·이번 주 미션·배지·매일 알림이 화면에 없다(홈·내 요리·포인트·카드·설정)", () => {
  const home = code(src("app", "(tabs)", "index.tsx"));
  assert.ok(!/thisWeek|serverMissions|이번 주 미션|st\.mission|요리 점수|data\.points|POINTS|RemindSheet|remindInApp|nudge/.test(home));
  assert.match(home, /const RECENT_SHOWN = 5;/);
  const me = code(src("app", "(tabs)", "me.tsx"));
  assert.ok(!/WeeklyMissions|BadgeSheet|BADGES|요리 점수|data\.points/.test(me));
  assert.ok(!/WeeklyMissions/.test(code(src("app", "points.tsx"))));
  const card = code(src("app", "card.tsx"));
  assert.ok(!/켜면 \+|\+\{gain\}점|저장하면 \+/.test(card));   // the points are still counted (saveRecord), only no longer shown
  const settings = code(src("app", "(tabs)", "settings.tsx"));
  assert.ok(!/매일 요리 기록 알림|요리 점수/.test(settings));
  assert.ok(!exists("components", "WeeklyMissions.tsx") && !exists("components", "BadgeSheet.tsx") && !exists("components", "RemindSheet.tsx"));
  // a phone that had the reminder on: the old schedule is cancelled at every start
  assert.match(code(src("app", "_layout.tsx")), /stopDailyReminder\(\);/);
});
