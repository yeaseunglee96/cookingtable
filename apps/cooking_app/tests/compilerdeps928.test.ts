// S15P31E109-928 (vc4, SM-F971N): 주간 랭킹을 당겨서 새로고침하면 표시가 1분 넘게 돌았다.
// React Compiler(S15P31E109-915)는 useCallback을 본문이 실제로 읽는 값으로 기억한다. 화면에 다시 들어올 때 부르는 함수가
// 다시 물을 계기(`tick`, 기록 수)를 읽지 않아서, 컴파일 결과는 그 함수를 처음 한 번만 만들고 다시 만들지 않았다.
// 이 시험은 실제 컴파일러로 두 파일을 바꿔 보고, useFocusEffect에 넘기는 함수가 그 계기가 바뀔 때 새로 만들어지는지 본다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
// @babel/core ships no type declarations: only the one call used here is described
const { transformSync } = require("@babel/core") as { transformSync: (src: string, opts: object) => { code?: string | null } | null };

const app = join(__dirname, "..");
function compiled(file: string): string {
  const src = readFileSync(join(app, file), "utf8");
  const out = transformSync(src, {
    filename: file, babelrc: false, configFile: false,
    presets: [["@babel/preset-typescript", { isTSX: true, allExtensions: true }]],
    plugins: [["babel-plugin-react-compiler", {}], "@babel/plugin-syntax-jsx"],
  });
  return out?.code ?? "";
}
/** the cache check written right before useFocusEffect(...) is called: what makes the focus function be made again */
function focusGuard(file: string): string {
  const code = compiled(file);
  const before = code.slice(0, code.indexOf("useFocusEffect("));
  return before.slice(before.lastIndexOf("  if ($[")).split("\n")[0];
}

test("랭킹: 당겨서 새로고침(tick)과 기록 수가 바뀌면 화면 함수가 새로 만들어져 순위를 다시 묻는다", () => {
  const guard = focusGuard("src/app/ranking.tsx");
  assert.doesNotMatch(guard, /memo_cache_sentinel/, "made only once: pulling would never ask again");
  assert.match(guard, /!== tick\b/);
  assert.match(guard, /!== data\.records\.length\b/);
});

test("랭킹: 새로고침 표시는 요청 제한 시간(15초)+2초 뒤에는 어떤 경우에도 꺼진다", () => {
  const src = readFileSync(join(app, "src/app/ranking.tsx"), "utf8");
  assert.match(src, /setTimeout\(\(\) => setRefreshing\(false\), RANKING_WAIT_MS \+ 2000\)/);
});

test("이번 주 순위(카드·내 요리): 기록 수나 저장 응답(again)이 바뀌면 다시 묻는다", () => {
  const guard = focusGuard("src/lib/useplace.ts");
  assert.match(guard, /!== count\b/);
  assert.match(guard, /!== again\b/);
  assert.match(guard, /!== on\b/);
});

// S15P31E109-932: 내 요리 맨 위 "AI 판독 중" 줄은 진행 중(going)이면 20초마다 다시 묻는다. 그 계기를 본문에서 읽어야 다시 만들어진다
test("내 요리 판독 줄: 진행 중(going)이 바뀌면 포커스 함수가 새로 만들어진다", () => {
  const guard = focusGuard("src/lib/usereading.ts");
  assert.doesNotMatch(guard, /memo_cache_sentinel/);
  assert.match(guard, /!== going\b/);
});

// S15P31E109-938: 대시보드에서 지급해도 앱 포인트는 홈으로 나갔다 와야 바뀌었다. 리워드 훅은 화면이 보이는 동안 30초마다, 앱이 앞으로 올 때 다시 묻는다.
// 다시 묻는 계기(타이머·AppState)는 바깥 값이 아니라 포커스 함수 안에 있어야 한다: 컴파일러가 함수를 한 번만 만들어도(sentinel) 타이머는 화면마다 걸리고 풀린다
test("리워드: 30초 타이머와 앞으로 옴(AppState) 구독이 포커스 함수 안에 있고, 화면을 떠나면 함께 풀린다", () => {
  // The hook writes a ref while it draws (records.current), so the compiler leaves it as it is (plain React, useCallback with []), as it did before
  // this change. Either way the triggers must live inside the function given to useFocusEffect, not in a value it would have to read.
  const code = compiled("src/lib/userewards.ts");
  const at = code.indexOf("useFocusEffect(");
  assert.ok(at > 0);
  const focus = code.slice(at);
  const inside = focus.slice(0, focus.indexOf("return value?.enrolled"));
  for (const part of ["setInterval(", "LIVE_MS", "AppState.addEventListener(\"change\"", "clearInterval(timer)", "sub.remove()", "ask(true)", "ask(false)"])
    assert.ok(inside.includes(part), part);
  // compiled or not, the focus function reads no outside trigger: what it is made from is the empty list (or the compiler's one-time sentinel)
  assert.match(code, /\}, \[\]\)\)|memo_cache_sentinel/);
  const src = readFileSync(join(app, "src/lib/userewards.ts"), "utf8");
  assert.match(src, /export const LIVE_MS = 30_000;/);
  assert.match(src, /if \(AppState\.currentState === "active"\) void ask\(false\)/, "not asked while the app is in the background");
});
