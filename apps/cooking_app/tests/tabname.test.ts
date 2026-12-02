// S15P31E109-892: 하단 탭과 화면의 이름 "기록장"이 "내 요리"로 바뀌었다. 경로(/me)와 파일 이름은 그대로라서 옛 링크가 계속 열린다.
// 화면은 기기 없이 그려지지 않으므로 소스 글자로 확인한다(tests/scopecleanup.test.ts 와 같은 방식). 주석은 옛 이름을 설명할 수 있어 세지 않는다.
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { labelWidth, tabWidth } from "../src/lib/tabcore";

const OLD = "기록장";
const root = join(__dirname, "..", "src");
const src = (...p: string[]) => readFileSync(join(root, ...p), "utf8").replace(/\r\n/g, "\n");
const walk = (dir: string): string[] => readdirSync(dir).flatMap((f) => { const q = join(dir, f); return statSync(q).isDirectory() ? walk(q) : /\.tsx?$/.test(f) ? [q] : []; });
const rel = (file: string) => file.slice(root.length + 1).split(String.fromCharCode(92)).join("/");
// block comments keep their line breaks so the line numbers stay true; a // comment is cut off from the space before it
const code = (text: string) => text.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, "")).split("\n").map((l) => l.replace(/(^|\s)\/\/.*$/, "$1")).join("\n");

test("하단 탭의 이름은 내 요리이고, 화면 경로와 파일 이름(me)은 그대로다", () => {
  const layout = src("app", "(tabs)", "_layout.tsx");
  assert.match(layout, /<Tabs\.Screen name="me" options=\{tab\("내 요리", "book-outline"\)\} \/>/);
  assert.ok(!code(layout).includes(OLD));
  assert.ok(readdirSync(join(root, "app", "(tabs)")).includes("me.tsx"), "old links to /me still open it");
  // the tab's name for a screen reader is its title, so the web and the phone say 내 요리 too
  assert.match(layout, /tabBarAccessibilityLabel: title,/);
});

test("탭 이름은 둘러보기보다 길지 않아 한 줄에 들어간다", () => {
  assert.ok("내 요리".length <= "둘러보기".length);
  for (const win of [360, 375, 390, 412]) assert.ok(labelWidth("내 요리".length) <= tabWidth(win) - 8, `${win}px`);
});

test("내 요리 화면의 제목은 내 요리다", () => {
  const me = code(src("app", "(tabs)", "me.tsx"));
  assert.ok(me.includes("<Text style={s.title}>내 요리</Text>"));
  assert.ok(!me.includes("내 기록장"));
});

test("화면에 보이는 글과 읽기 이름에 기록장이 남지 않았다", () => {
  const left = walk(root).flatMap((f) => code(readFileSync(f, "utf8")).split("\n").flatMap((l, i) => (l.includes(OLD) ? [`${rel(f)}:${i + 1} ${l.trim()}`] : [])));
  assert.deepEqual(left, []);
});

test("내 요리를 가리키는 문구가 새 이름을 쓴다: 설정·포인트의 돌아가기, 카드의 저장, 없는 링크, 표지·이름 안내, 로그인 안내", () => {
  const card = src("app", "card.tsx");
  assert.ok(card.includes('"내 요리에 저장하기"'), "the save button");
  assert.ok(card.includes("내 요리에 저장했어요</Text>"), "the banner after a save");
  assert.ok(card.includes("레시피 카드가 만들어지고 '내 요리' 탭에 모여요."), "the sample card's note");
  // S15P31E109-894 moved 설정·포인트 to the shared "← 화면 이름" BackBar: the bar names the screen itself, and neither says 기록장
  for (const f of [["app", "points.tsx"], ["app", "(tabs)", "settings.tsx"]]) assert.ok(src(...f).includes("<BackBar title="), f.join("/"));
  assert.ok(src("app", "(tabs)", "settings.tsx").includes("기록 지우기는 내 요리에서 그 요리를 열어서 할 수 있어요."));
  assert.ok(src("components", "Missing.tsx").includes('title="내 요리로 가기"'));
  assert.ok(src("components", "CoverSheet.tsx").includes("레시피 카드와 내 요리 달력, SNS 표지에 쓰여요."));
  assert.ok(src("components", "RenameSheet.tsx").includes("· 내 요리 검색에 이 이름이 쓰여요"));
  assert.ok(src("app", "login.tsx").includes("휴대폰을 바꿔도 내 요리 기록이"));
});

test("웹 점검 스크립트(npm run check:taps)도 새 버튼 이름을 찾는다", () => {
  const script = readFileSync(join(__dirname, "..", "scripts", "dead-taps.mjs"), "utf8");
  assert.ok(script.includes("내 요리에 저장하기") && script.includes("내 요리에 저장했어요"));
  assert.ok(!script.includes("기록장에 저장"));
});
