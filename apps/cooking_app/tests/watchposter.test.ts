// S15P31E109-938 (QA 11/17): 둘러보기에서 영상을 누르면 영상 보기 화면이 표지 없이 검은 칸에서 시작했다. 이제 영상이 첫 장면을 그릴 때까지
// 카드 표지(둘러보기: 서버 표지, 내 기록: coverThumb)를 그 자리에 보인다. 화면은 기기가 있어야 돌므로, 판단은 lib/playjump.ts posterShown을 돌려 보고
// 연결은 소스 글을 읽어 확인한다(tests/watchjank.test.ts와 같은 방식).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { posterShown } from "../src/lib/playjump";

const src = (...p: string[]) => readFileSync(join(__dirname, "..", "src", ...p), "utf8").replace(/\r\n/g, "\n");

test("posterShown: 표지가 있고 영상이 아직 아무것도 그리지 않았을 때만 보인다", () => {
  assert.equal(posterShown(true, false, 0), true, "처음: 표지");
  assert.equal(posterShown(true, true, 0), false, "첫 장면을 그렸다(onFirstFrameRender): 영상");
  assert.equal(posterShown(true, false, 0.5), false, "그 신호를 놓쳐도 시계가 움직이면 영상");
  assert.equal(posterShown(true, false, Number.NaN), true, "시계를 못 읽으면 그대로 표지");
  assert.equal(posterShown(false, false, 0), false, "표지가 없으면 아무것도 덮지 않는다(다른 화면 그대로)");
});

test("Player: poster는 선택 속성이고, 첫 장면 신호로 걷히며, 소리 단추보다 아래에 깔린다", () => {
  const player = src("components", "Player.tsx");
  assert.match(player, /\n  poster\?: ImageSourcePropType;/);
  assert.match(player, /onFirstFrameRender=\{\(\) => setDrawn\(true\)\}/);
  assert.match(player, /\{posterShown\(!!poster, drawn, time\.currentTime\) \? \(/);
  assert.match(player, /pointerEvents="none"/, "표지가 영상 조작을 막지 않는다");
  assert.ok(player.indexOf("posterShown(!!poster") < player.indexOf("{soundButton && sound.ready"), "소리 단추는 표지 위");
});

test("영상 보기: 카드 표지(coverSource)를 Player에 넘기고, 다른 화면은 poster를 넘기지 않는다", () => {
  const watch = src("app", "watch", "[key].tsx");
  assert.match(watch, /const poster = c \? coverSource\(c\) : undefined;/);
  assert.match(watch, /<Player [^\n]*poster=\{poster\} \/>/);
  for (const f of [["app", "result.tsx"], ["app", "cook", "[key].tsx"], ["app", "share", "[kind].tsx"]]) assert.doesNotMatch(src(...f), /\bposter=/, f.join("/"));
});

test("내 기록 카드의 표지는 기록 표지(coverThumb)다", () => {
  assert.match(src("lib", "state.tsx"), /recId: r\.id, [^\n]*cover: coverThumb\(r\)/);
});
