import { test } from "node:test";
import assert from "node:assert/strict";
import { completeQuality, needsQuality, ratedLine, ratingRowView } from "../src/lib/qualityRequired";
import { qualityInput } from "../src/lib/ratingcore";

test("미응답·옛 단일 평가·범위 밖 값은 두 품질 평가 완료가 아니다", () => {
  assert.equal(completeQuality(undefined), false);
  assert.equal(completeQuality({ score: 5, scale: 5 } as never), false);
  for (const invalid of [0, 6, 1.5, undefined]) {
    assert.equal(completeQuality({ rating_schema: "segment_label_v1", scale: 5, segment_score: invalid, label_score: 5 } as never), false);
    assert.equal(completeQuality({ rating_schema: "segment_label_v1", scale: 5, segment_score: 5, label_score: invalid } as never), false);
  }
});
test("최저 점수부터 최고 점수까지 조합 25개를 같은 완료로 처리한다", () => {
  for (let segment=1; segment<=5; segment++) for (let label=1; label<=5; label++) {
    assert.equal(completeQuality(qualityInput(segment,label)),true);
  }
});
test("AI 결과는 평가가 필요하며 사람이 나눈 영상과 예시는 다른 흐름을 유지한다", () => {
  assert.equal(needsQuality({origin:"read"}),true);
  assert.equal(needsQuality({origin:"read",sample:true}),false);
  assert.equal(needsQuality({origin:"manual"}),false);
});

test("a different scale is not complete", () => { assert.equal(completeQuality({rating_schema:"segment_label_v1",scale:3,segment_score:3,label_score:3} as never),false); });

// S15P31E109-886: a rated result says 평가 완료 with the latest scores and offers 다시 평가하기; it is not an open prompt any more
test("평가한 결과는 평가 완료와 두 품질의 점수를 그대로 보여 주고 평균을 내지 않는다", () => {
  const line = ratedLine(qualityInput(2, 5))!;
  assert.equal(line.text, "평가 완료 · 구간 ★2 · 라벨링 ★5");
  assert.deepEqual([line.segment, line.label], [2, 5]);
  assert.equal(line.again, "다시 평가하기");
  assert.match(line.spoken, /구간 품질 2점, 라벨링 품질 5점/);
  assert.ok(!/3\.5|3,5|평균/.test(line.text + line.spoken), "no single averaged number");
  for (let segment = 1; segment <= 5; segment++) for (let label = 1; label <= 5; label++) {
    assert.equal(ratedLine(qualityInput(segment, label))!.text, `평가 완료 · 구간 ★${segment} · 라벨링 ★${label}`);
  }
});

test("미응답·옛 단일 평가·범위 밖 값은 평가 완료로 보이지 않는다", () => {
  assert.equal(ratedLine(undefined), null);
  assert.equal(ratedLine({ score: 5, scale: 5 } as never), null);
  assert.equal(ratedLine({ rating_schema: "segment_label_v1", scale: 5, segment_score: 0, label_score: 5 } as never), null);
  assert.equal(ratedLine({ rating_schema: "segment_label_v1", scale: 3, segment_score: 3, label_score: 3 } as never), null);
});

test("평가 줄: 읽는 동안은 비어 있고, 평가가 없으면 묻고, 평가했으면 묻지 않고 가장 최근 평가를 보여 준다", () => {
  assert.deepEqual(ratingRowView(undefined), { kind: "wait" }, "an open prompt never flashes on a result that was rated, while the saved rating is read");
  assert.deepEqual(ratingRowView(null), { kind: "ask", button: "구간·라벨링 품질 평가" });
  assert.equal(ratingRowView({ score: 5, scale: 5 } as never).kind, "ask", "an old single score is not 평가 완료");
  const first = ratingRowView(qualityInput(2, 4));
  assert.equal(first.kind === "rated" && first.line.text, "평가 완료 · 구간 ★2 · 라벨링 ★4");
  // rating again: the row shows the latest rating, and still no prompt
  const again = ratingRowView(qualityInput(5, 5));
  assert.equal(again.kind === "rated" && again.line.text, "평가 완료 · 구간 ★5 · 라벨링 ★5");
  assert.equal(again.kind === "rated" && again.line.again, "다시 평가하기");
});
