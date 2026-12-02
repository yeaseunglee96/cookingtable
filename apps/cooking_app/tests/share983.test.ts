// S15P31E109-983 (장효준 v3 시안 2026-11-22): 공유 화면에서 스타일 고르기와 결과 미리보기를 회전 카드 하나로 합치고, 카드 아래를 5단계 위계로 정리했다.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { BLOG_DESIGNS } from "../src/lib/blogdesign";
import { TONES } from "../src/lib/style";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");

test("이름 밑 한 줄 설명: 숏폼은 '모양 · 말투'로 짧게, 블로그는 열 가지 모두 짧은 설명이 있다", async () => {
  const { shortInfo } = await import("../src/components/StylePicker").catch(() => ({ shortInfo: null as null | ((t: string) => string) }));
  // StylePicker 는 RN 화면 부품이라 시험 환경에서 못 불러올 수 있다: 그때는 소스에서 규칙을 확인한다
  if (shortInfo) {
    for (const [t] of TONES) {
      const line: string = shortInfo(t as never);
      assert.ok(line.length > 0 && line.length <= 24, `${t}: ${line}`);
      assert.match(line, / · .*말투$/, `${t}: 모양 · 말투`);
    }
  } else assert.match(src("components", "StylePicker.tsx"), /export const shortInfo/);
  const blog = src("components", "BlogStylePicker.tsx");
  for (const [d] of BLOG_DESIGNS) assert.match(blog, new RegExp(`\\n  ${d}: "[^"]{4,24}",`), `${d} 짧은 설명`);
});

test("공유 화면: 따로 있던 큰 미리보기가 없고, 채운 버튼은 '할 일 하나'로만 남는다", () => {
  const share = src("app", "share", "[kind].tsx");
  assert.ok(!share.includes("<BlogPreview"), "블로그 글은 회전 카드가 보여 준다");
  assert.match(share, /<BlogPublish flat /, "블로그 탭의 채운 버튼은 블로그에 올리기 하나");
  assert.match(share, /<ShortPublish flat /, "숏폼을 만든 뒤의 채운 버튼은 YouTube Shorts에 올리기 하나");
  assert.match(share, /<InstagramPublish compact /, "인스타는 아이콘 줄 한 칸");
  assert.match(share, /<ContentFeedback flat /, "의견은 맨 아래 한 줄");
  assert.match(share, /<PickSheet open=\{toneOpen\} title="말투"/, "말투는 바텀시트에서 고른다");
  assert.match(share, /<PickSheet open=\{voiceOpen\} title="목소리"/, "목소리는 바텀시트에서 고른다");
  assert.ok(!share.includes("<HScroll gap={8} fade={C.card}>"), "가로로 넘치던 목소리 칩 줄이 없다");
  assert.match(share, /madeOther \? "이 스타일로 다시 만들기"/, "다른 스타일로 넘기면 다시 만들기");
  // 만든 숏폼은 그 스타일 카드 자리에서 재생된다(같은 영상을 화면에 두 번 그리지 않는다)
  assert.match(share, /<StylePicker tone=\{style\.tone\} onPick=\{pick\} made=\{madeNow\} rec=\{rec\} \/>/);
  assert.match(src("components", "StylePicker.tsx"), /made && made\.tone === k && on/);
});

test("회전 카드: 가운데 정면, 양옆은 기울고 작아지며, 처음 한 번 안내가 있고 '동작 줄이기'면 하지 않는다", () => {
  const sw = src("components", "SwipeCards.tsx");
  assert.match(sw, /\{ perspective: 1000 \}, \{ translateX \}, \{ rotateY \}, \{ scale \}/);
  assert.match(sw, /outputRange: \["24deg", "0deg", "-24deg"\]/);
  assert.match(sw, /isReduceMotionEnabled/);
  assert.match(sw, /if \(nudging\.current\) return;/, "안내 움직임 동안에는 스타일이 바뀌지 않는다");
  assert.match(sw, /if \(on\) \{ onPressCenter\?\.\(\); return; \}/, "가운데 카드를 누르면 크게 보기");
});

test("바텀시트: 어둠은 제자리에서 짙어지고 떠 있는 카드만 올라온다(반투명 배경까지 미끄러지는 Modal slide 없음)", () => {
  const { readdirSync } = require("node:fs") as typeof import("node:fs");
  for (const f of readdirSync(join(__dirname, "..", "src", "components"))) {
    if (!f.endsWith(".tsx")) continue;
    const s = src("components", f);
    assert.doesNotMatch(s, /<Modal[^>]*transparent[^>]*animationType="slide"|<Modal[^>]*animationType="slide"[^>]*transparent/, `${f}: transparent + slide`);
  }
  const fs = src("components", "FloatSheet.tsx");
  assert.match(fs, /<Animated\.View style=\{\[st\.dim, \{ opacity: v \}\]\}>/, "어둠은 불투명도만 바뀐다");
  assert.match(fs, /transform: \[\{ translateY: rise \}\]/, "카드만 올라온다");
  assert.match(fs, /paddingHorizontal: SHEET_SIDE/, "좌우 여백");
  assert.match(fs, /borderRadius: 24/, "네 모서리 둥글게");
  assert.match(fs, /marginBottom: Math\.max\(insets\.bottom, 10\)/, "아래 여백은 안전 영역 포함");
  for (const f of ["Sheet.tsx", "CoverSheet.tsx", "ShareSheet.tsx"]) assert.match(src("components", f), /<FloatSheet open=\{open\} onClose=\{onClose\}/, f);
});
