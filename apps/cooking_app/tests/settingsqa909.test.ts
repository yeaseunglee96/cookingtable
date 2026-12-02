// 설정 화면 팀원 QA 5건 (S15P31E109-909, 11/17): (1) the reminder switch stuttered, (2) the reminder time was one of six hours, (3) "내가 고친 단계" meant nothing and stayed 0,
// (4) "영상 저장 공간" did not say whose space it was, (5) the account-delete icon (코치 의견). The rules are tested by value in remindcore / remindflow / storageinfo;
// a screen cannot be drawn without a device, so how it is put together is checked from its source (as tests/scopecleanup.test.ts and tests/loginroute.test.ts do).
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const app = join(__dirname, "..");
const root = join(app, "src");
const read = (...p: string[]) => readFileSync(join(root, ...p), "utf8");
// the notes that explain a removal still name the removed thing: look at the code only
const code = (text: string) => text.replace(/\{\/\*[\s\S]*?\*\/\}/g, "").replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const walk = (dir: string): string[] => readdirSync(dir).flatMap((f) => { const q = join(dir, f); return statSync(q).isDirectory() ? walk(q) : /\.tsx?$/.test(f) ? [q] : []; });
const settings = () => read("app", "(tabs)", "settings.tsx");
const body = (text: string) => code(text.slice(text.indexOf("export default function Settings()")));

// ---------- 1. the switch ----------
test("S15P31E109-922: 설정에는 알림 줄이 없고(매일 요리 기록 알림을 뺌), 큰 화면 함수도 알림 상태를 갖지 않는다", () => {
  const text = settings();
  assert.doesNotMatch(code(text), /RemindRows|useRemind|RemindTime|매일 요리 기록 알림/);
  assert.doesNotMatch(body(text), /pickHour|setPickHour|remindMsg|setRemindMsg|setRemind|setReminder|remindDone|hourLabel|async function remind/);
});

test("스위치가 해야 할 일(권한·예약·저장)은 누른 순간이 아니라 화면이 쉴 때 시작한다", () => {
  const hook = code(read("lib", "useremind.ts"));
  assert.match(hook, /after: \(run\) => \{ realIdle\.request\(run, AFTER_MS\); \}/);
  assert.match(hook, /schedule: \(r\) => setReminder\(r\.on, r\.hour, r\.minute\)/);
  assert.match(hook, /save: \(r\) => live\.current\.setRemind\(r\.on, r\.hour, r\.minute\)/);
  assert.match(hook, /const detach = f\.attach\(\);/, "leaving the screen saves what was waiting");
  assert.match(hook, /AppState\.addEventListener\("change", \(state\) => \{ if \(state !== "active"\) void f\.flush\(\); \}\)/, "so does the app going to the background, where the system may end it");
  assert.match(hook, /return \(\) => \{ sub\.remove\(\); detach\(\); \};/, "and the listener goes with the screen");
});

test("react-native 0.88 는 InteractionManager 를 없앴고 건드리면 앱이 멈춘다: 앱 코드 어디에도 쓰지 않는다", () => {
  // (its replacement is requestIdleCallback: lib/remindflow.ts realIdle)
  const users = walk(root).filter((f) => /\bInteractionManager\b|runAfterInteractions/.test(code(readFileSync(f, "utf8"))));
  assert.deepEqual(users.map((f) => f.slice(root.length + 1)), []);
});

test("알림 시간을 저장하는 setRemind 는 분도 받고, 분이 없는 옛 저장값도 그대로 읽는다", () => {
  assert.match(read("lib", "store.ts"), /remind: \{ on: boolean; hour: number; minute\?: number \}/, "minute is optional: data saved before has none");
  const state = read("lib", "state.tsx");
  assert.match(state, /setRemind: \(on: boolean, hour: number, minute\?: number\) => Promise<void>;/);
  assert.match(state, /setRemind: \(on, hour, minute = 0\) => commit\(\(d\) => \(\{ \.\.\.d, remind: \{ on, hour, minute \} \}\)\)/);
  const remind = code(read("lib", "remind.ts"));
  assert.match(remind, /export async function setReminder\(on: boolean, hour: number, minute = 0\): Promise<boolean>/);
  assert.match(remind, /scheduleDaily\(Notifications, Platform\.OS, on, \{ hour, minute \}\)/);
  assert.doesNotMatch(remind, /minute: 0/, "the old fixed :00 is gone");
});

// ---------- 2. the time ----------
test("시간 선택 부품(RemindTime)은 정해진 몇 시간 칩이 아니라 시·분을 고른다(S15P31E109-922로 화면에서는 빠졌고 부품만 남음)", () => {
  const picker = code(read("components", "RemindTime.tsx"));
  assert.doesNotMatch(picker, /\[8, 12, 17, 18, 19, 20\]|const HOURS/, "the six fixed hours are gone");
  assert.ok(!walk(root).some((f) => f.endsWith("RemindSheet.tsx")), "S15P31E109-922: the home bell sheet is gone");
});

test("시간 선택은 새 패키지 없이 앱의 버튼으로 그린다(웹에도 있고, 네이티브 빌드를 바꾸지 않는다)", () => {
  const picker = read("components", "RemindTime.tsx");
  const imports = [...picker.matchAll(/from "([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(imports.filter((m) => !m.startsWith(".") && m !== "react-native"), [], "only react-native and the app's own files");
  const pkg = JSON.parse(readFileSync(join(app, "package.json"), "utf8")) as { dependencies: Record<string, string> };
  assert.equal(Object.keys(pkg.dependencies).some((d) => /datetimepicker|time-picker|wheel/i.test(d)), false);
  // small buttons take presses in a row (no double-tap guard), and each is named for a screen reader
  assert.match(picker, /<Button key=\{d\} small kind="ghost"/);
  assert.match(picker, /label=\{`\$\{unit\} \$\{Math\.abs\(d\)\}/);
  assert.match(picker, /export const MINUTE_STEPS = \[-5, -1, 1, 5\] as const;/);
});

test("S15P31E109-922: 홈에는 알림 안내 띠도 종 아이콘도 없고, 예전 버전이 예약한 알림은 앱 시작 때 취소한다", () => {
  const home = code(read("app", "(tabs)", "index.tsx"));
  assert.doesNotMatch(home, /remindDue|remindInApp|RemindSheet|nudge/);
  assert.match(code(read("app", "_layout.tsx")), /stopDailyReminder\(\);/);
  assert.match(code(read("lib", "remind.ts")), /cancelScheduledNotificationAsync\(REMIND_ID\)/);
});

// ---------- 3 + 4. the data on this phone ----------
test("'이 휴대폰에 저장된 데이터'는 storageinfo 의 이름표를 쓰고, '영상 저장 공간'이라는 말은 앱 어디에도 없다", () => {
  const text = code(settings());
  assert.match(text, /<StoredData recs=\{recs\} \/>/);
  assert.match(text, /storageRows\(\{ space, free, records: recs\.length \}\)/);
  assert.match(text, /import \{ freeSpace \} from "\.\.\/\.\.\/lib\/devicespace";/);
  // the videos are measured inside the small part (its own state), not in the big screen
  assert.doesNotMatch(body(settings()), /Store\.usage|setSpace/);
  const found = walk(root).filter((f) => code(readFileSync(f, "utf8")).includes("영상 저장 공간"));
  assert.deepEqual(found.map((f) => f.slice(root.length + 1)), []);
});

test("phone free space is read only on the phone, and never throws", () => {
  const free = code(read("lib", "devicespace.ts"));
  assert.match(free, /if \(Platform\.OS === "web"\) return null;/);
  assert.match(free, /Paths\.availableDiskSpace/);
  assert.match(free, /catch \{ return null; \}/);
});

test("'내가 고친 단계' 줄은 없고, 같은 숫자는 그것이 쓰이는 곳(단계 확인의 '고친 N곳 +점', 꼼꼼한 검수자 배지, 저장 보너스)에 그대로 있다", () => {
  const text = code(settings());
  assert.doesNotMatch(text, /내가 고친 단계/);
  assert.doesNotMatch(text, /\bfixes\b/, "settings no longer imports or counts them");
  const domain = read("lib", "domain.ts");
  assert.match(domain, /export const fixes = \(r: \{ steps: Step\[\] \}\) => r\.steps\.filter\(\(s\) => s\.wrong \|\| s\.edited\)\.length;/);
  assert.match(code(read("app", "result.tsx")), /const n = fixes\(draft\);/);
  // S15P31E109-938: the save bonus moved with the save into lib/savedraft.ts, which the card and 마치기 share
  assert.match(code(read("lib", "savedraft.ts")), /fixes\(r\) \? POINTS\.fix : 0/);
  assert.match(code(read("app", "card.tsx")), /saveDraftToMine\(/);
  // S15P31E109-922: the weekly ranking counts records now, not points (lib/ranking.ts weeklyCount)
  assert.match(read("lib", "rewards.ts"), /id: "fixer", title: "꼼꼼한 검수자"/);
});

// ---------- 5. the account-delete icon ----------
test("계정 삭제 아이콘은 사람에 빼기(친구 삭제처럼 보임) 대신 경고 삼각형이고, 빨간 색은 그대로다", () => {
  const text = code(settings());
  assert.match(text, /<Icon name="warning-outline" size=\{22\} color="#b3261e" \/><Text style=\{st\.dangerText\}>계정 삭제<\/Text>/);
  assert.match(text, /confirm: "계정 삭제", icon: "warning-outline", tone: "danger"/, "the question that opens before deleting carries the same icon");
  const used = walk(root).filter((f) => code(readFileSync(f, "utf8")).includes("person-remove-outline"));
  assert.deepEqual(used.map((f) => f.slice(root.length + 1)), []);
  // the name must be one the icon font has (a wrong name draws a '?' on the phone, and only the type check would tell)
  const glyphs = JSON.parse(readFileSync(join(app, "node_modules", "@expo", "vector-icons", "build", "vendor", "react-native-vector-icons", "glyphmaps", "Ionicons.json"), "utf8")) as Record<string, number>;
  assert.ok("warning-outline" in glyphs);
  // 이 휴대폰 기록 모두 삭제 keeps its own trash can, so the two delete buttons are not the same picture
  assert.match(text, /<Icon name="trash-outline" size=\{22\} color="#b3261e" \/><Text style=\{st\.dangerText\}>이 휴대폰 기록 모두 삭제<\/Text>/);
});

// S15P31E109-938 (QA 0.4.4 이예승): 계정을 바꿔도 이전 계정의 "닉네임을 '야호'(으)로 바꿨어요"가 설정에 남았다
test("S15P31E109-938: 로그아웃하거나 설정에 다시 들어오면 이전 계정의 닉네임·연결 문구를 비운다", () => {
  const text = settings().replace(/\r\n/g, "\n");
  const forget = text.slice(text.indexOf("function forgetAccountLines"), text.indexOf("async function rename"));
  for (const set of ['setAcctMsg("")', "setNameErr(false)", 'setNewName("")', "setNameOpen(false)", 'setGoogleMsg("")', 'setInstaMsg("")', 'setNaverMsg("")']) assert.ok(forget.includes(set), set);
  // every time 설정 comes into view: a login or a change of account always happens on another screen
  assert.match(text, /useFocusEffect\(useCallback\(\(\) => \{ forgetAccountLines\(false\); \}, \[\]\)\)/);
  // and at logout, after the phone is emptied, before the logout line is shown
  const logout = text.slice(text.indexOf("async function logout()"), text.indexOf("const setSvcCfg"));
  assert.match(logout, /await wipeForLogout\(\);\n\s+forgetAccountLines\(\);\n\s+setLoggedIn\(false\); setSvcMsg\(logoutLine\(result\)\);/);
});
