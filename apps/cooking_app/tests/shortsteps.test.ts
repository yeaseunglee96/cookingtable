import { test } from "node:test";
import assert from "node:assert/strict";
import { mergeSimilar, similar } from "../src/lib/shortsteps";

test("similar names: the shorter name's stems all appear in the longer", () => {
  assert.equal(similar("팬 달구고 기름 두르기", "기름 달구기"), true);   // 11-09 파스타 short
  assert.equal(similar("양파 볶기", "양파 고추 마늘 볶기"), true);
  assert.equal(similar("양파 볶기", "토마토소스 넣고 섞기"), false);
  assert.equal(similar("팬에 기름 두르기", "양파 고추 마늘 볶기"), false);   // 11-09 불고기 steps stay apart
  assert.equal(similar("양념 소고기 넣고 볶기", "팽이버섯 넣고 익히기"), false);
  assert.equal(similar("단계 1", "단계 1 (뒤)"), true);
});

test("neighbours merge, the longer name and the whole time span stay", () => {
  const steps = [
    { label: "팬 달구고 기름 두르기", start: 0, end: 12, thumb: "a" },
    { label: "기름 달구기", start: 12, end: 40, thumb: "b" },
    { label: "양파 볶기", start: 40, end: 61, thumb: "c" },
    { label: "토마토소스 넣고 섞기", start: 61, end: 120, thumb: "d" },
  ];
  const m = mergeSimilar(steps);
  assert.deepEqual(m.map((s) => s.label), ["팬 달구고 기름 두르기", "양파 볶기", "토마토소스 넣고 섞기"]);
  assert.deepEqual([m[0].start, m[0].end, m[0].thumb], [0, 40, "b"]);   // the photo of the longer part
  // 불고기 (4 different steps) is unchanged
  const b = ["팬에 기름 두르기", "양파 고추 마늘 볶기", "양념 소고기 넣고 볶기", "팽이버섯 넣고 익히기"].map((label, i) => ({ label, start: i * 10, end: i * 10 + 10 }));
  assert.equal(mergeSimilar(b).length, 4);
});
