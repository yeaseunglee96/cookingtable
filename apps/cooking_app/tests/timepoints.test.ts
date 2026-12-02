// S15P31E109-839: 시간 비례 포인트 계산과 표시(원 없이 p, 초 단위 비례, 원화 칸과 분리).
import { test } from "node:test";
import assert from "node:assert/strict";
import type { RewardsMe, RewardSubmission } from "../src/lib/cashpoints";
import { durationText, pointText, pointsFor, rateText, showsTimePoints, showsWon, summarizeTime, timeHistory, TIME_POINTS_DESIGN, CONVERSION_BODY } from "../src/lib/timepoints";

const sub = (x: Partial<RewardSubmission>): RewardSubmission => ({ submission_id: "s", client_id: "c", state: "in_review", points: null, submitted_at: "2026-11-16T01:00:00Z", ...x });
const me = (x: Partial<RewardsMe>): RewardsMe => ({ pending: 0, available: 0, min_payout: 5000, submissions: [], ...x });

test("영상 1시간 = 1,000p, 초 단위 비례", () => {
  assert.equal(pointsFor(3600), 1000);
  assert.equal(pointsFor(1260), 350);           // 21분
  assert.equal(pointsFor(60), 16.666667);        // 1분, 서버처럼 소수 6자리
  assert.equal(pointsFor(125.5), 34.861111);
  assert.equal(pointsFor(1260, 2000), 700);
  assert.equal(pointsFor(-5), 0);
});

test("화면에는 반올림한 p만 쓰고 원은 쓰지 않는다", () => {
  assert.equal(pointText(208.333333), "208p");
  assert.equal(pointText(1384.861111), "1,385p");
  assert.equal(rateText(), "영상 1시간에 1,000p, 1분에 약 17p");
  assert.ok(!/원/.test(pointText(350)));
  assert.ok(!/돌려|지급|드려요/.test(CONVERSION_BODY), "나중에 돈으로 준다고 약속하지 않는다");
});

test("영상 시간 글자", () => {
  assert.equal(durationText(2010), "33분 30초");
  assert.equal(durationText(3725), "1시간 2분 5초");
  assert.equal(durationText(1260), "21분");
  assert.equal(durationText(45.4), "45초");
  assert.equal(durationText(0), "0초");
});

test("요약: 확정·확정 대기·인정된 영상 시간, 다음 1시간까지 남은 시간", () => {
  const m = me({ time_points: { pending: "208.333333", confirmed: 350, video_seconds: "2010" }, campaign: { id: "t1", reward_unit: "points_per_hour", points_per_hour: 1000 } as RewardsMe["campaign"],
    submissions: [sub({ reward_unit: "points_per_hour", state: "in_review" })] });
  const s = summarizeTime(m)!;
  assert.equal(Math.round(s.total), 558);
  assert.equal(s.seconds, 2010);
  assert.equal(s.nextHourLeft, 1590);
  assert.equal(s.reviewCount, 1);
});

test("시간 비례만 쓰는 사람에게는 원 칸을 보이지 않고, 원이 남은 사람은 그대로 본다", () => {
  const timeOnly = me({ time_points: { pending: 0, confirmed: 0, video_seconds: 0 }, campaign: { id: "t1", reward_unit: "points_per_hour" } as RewardsMe["campaign"] });
  assert.equal(showsTimePoints(timeOnly), true);
  assert.equal(showsWon(timeOnly), false);
  assert.equal(showsWon({ ...timeOnly, available: 10000 }), true);
  const old = me({ campaign: { id: "c1", reward_unit: "won_per_video" } as RewardsMe["campaign"], time_points: { pending: 0, confirmed: 0, video_seconds: 0 } });
  assert.equal(showsTimePoints(old), false, "지금 모집(원) 화면은 그대로");
  assert.equal(showsWon(old), true);
  assert.equal(showsTimePoints(me({ campaign: { id: "t1", reward_unit: "points_per_hour" } as RewardsMe["campaign"] })), false, "time_points 를 모르는 옛 서버");
});

test("내역 줄: 영상 길이와 포인트, 심사 중·회수는 포인트 없음", () => {
  const m = me({ time_points: { pending: 0, confirmed: 350, video_seconds: 1260 }, submissions: [
    sub({ submission_id: "a", client_id: "soup", state: "released", duration_s: "1260.000", time_points: "350.000000", reward_unit: "points_per_hour", submitted_at: "2026-11-16T01:00:00Z" }),
    sub({ submission_id: "b", client_id: "rice", state: "in_review", duration_s: 360, reward_unit: "points_per_hour", submitted_at: "2026-11-15T01:00:00Z" }),
    sub({ submission_id: "c", client_id: "egg", state: "revoked", duration_s: 600, time_points: 166.666667, reward_unit: "points_per_hour", submitted_at: "2026-11-14T01:00:00Z" }),
    sub({ submission_id: "w", client_id: "won", state: "approved", points: 10000, reward_unit: "won_per_video" }),
  ] });
  const rows = timeHistory(m, (c) => c);
  assert.deepEqual(rows.map((r) => [r.id, r.tag, r.seconds, r.points]), [["a", "확정", 1260, 350], ["b", "심사 중", 360, null], ["c", "취소됨", 600, null]]);
});

test("사용자가 고른 안(11/16)이 골라져 있다", () => {
  assert.deepEqual(TIME_POINTS_DESIGN, { summary: "C", row: "A", note: "B", apply: "C" });
});
