// S15P31E109-938 (QA 11/17): 영상을 올리는 중 홈 카드의 점 세 개가 가로로 고르게 놓이지 않았다. 크기·간격은 lib/stagedots.ts를 돌려 보고,
// 그림(components/StageArt.tsx)의 연결은 소스 글을 읽어 확인한다(화면은 기기가 있어야 돈다).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { dotCentre, dotLayout } from "../src/lib/stagedots";

const art = readFileSync(join(__dirname, "..", "src", "components", "StageArt.tsx"), "utf8").replace(/\r\n/g, "\n");

test("점 크기는 정수이고 칸 폭은 모두 같아서 세 점 사이 거리가 같다", () => {
  for (const size of [60, 132]) {
    const d = dotLayout(size);
    assert.ok(Number.isInteger(d.dot) && Number.isInteger(d.cell), `${size}: 정수`);
    assert.ok(d.dot >= 6 && d.dot <= 9, `${size}: 6~9`);
    assert.equal(dotCentre(size, 1) - dotCentre(size, 0), dotCentre(size, 2) - dotCentre(size, 1), `${size}: 같은 간격`);
  }
  assert.equal(dotLayout(60).dot, 6, "홈 카드(60)");
});

test("StageArt 올리기 점: 같은 폭 칸 3개, 가운데 정렬, 한 줄, 글자 없이 View로 그린다", () => {
  const upload = art.slice(art.indexOf('if (kind === "upload")'), art.indexOf('if (kind === "read")'));
  assert.match(upload, /const d = dotLayout\(size\);/);
  assert.match(upload, /\[0, 1, 2\]\.map/);
  assert.match(upload, /<View key=\{i\} style=\{\[st\.cell, \{ width: d\.cell, height: d\.height \}\]\}>/);
  assert.doesNotMatch(upload, /translateY/, "점마다 다른 높이로 오르내리지 않는다");
  assert.doesNotMatch(upload, /<Text|…|•/, "글자로 그리지 않는다");
  assert.match(art, /\n  dots: \{ flexDirection: "row", alignItems: "center", justifyContent: "center" \},/);
  assert.match(art, /\n  cell: \{ alignItems: "center", justifyContent: "center" \},/);
});

test("점 세 개가 나눠 쓰는 시계는 일정한 속도라 차례가 고르게 돈다", () => {
  assert.match(art, /useLoop\([^\n]*moving, kind === "upload"\);/);
  assert.match(art, /easing: linear \? Easing\.linear : Easing\.inOut\(Easing\.quad\)/);
});
