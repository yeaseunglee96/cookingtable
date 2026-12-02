// 포인트 화면 (S15P31E109-507 D9-B, -510): summary steps, the 내역 list, what the app checks before applying, error words.
import assert from "node:assert/strict";
import { test } from "node:test";
import { applyChecks, failedGates, history, lengthText, monthDay, rewardError, summarize, validAccount, won, type RewardSubmission } from "../src/lib/cashpoints";
import type { Rec } from "../src/lib/types";
import { adminError, bonusBody, bonusProblems, campaignBody, campaignCost, campaignProblems, checkLine, kstDayAfter, kstStart, payoutLine, type BonusForm, type CampaignForm } from "../src/lib/rewardadmin";

const sub = (state: string, release_after: string | null = null, points: number | null = null): RewardSubmission =>
  ({ submission_id: state + (release_after ?? ""), client_id: "r1", state, points, submitted_at: "2026-11-05T09:00:00Z", release_after });

test("the three steps come from the server balance and the submissions", () => {
  const s = summarize({ pending: 1500, available: 3200, min_payout: 5000, submissions: [
    sub("in_review"), sub("in_review"), sub("approved", "2026-11-16T03:00:00Z", 1000), sub("approved", "2026-11-14T03:00:00Z", 500), sub("released", null, 700), sub("rejected"),
  ] });
  assert.deepEqual(s, { reviewCount: 2, waiting: 1500, waitingUntil: "2026-11-14", available: 3200, min: 5000, left: 1800 });
});

test("an approved bonus that waits for an earlier date moves the date forward", () => {
  const s = summarize({ pending: 1500, available: 0, min_payout: 5000, submissions: [sub("approved", "2026-11-14T03:00:00Z", 1000)],
    bonuses: [{ bonus_id: "b", kind: "streak_7d", points: 500, state: "approved", decided_at: "2026-11-08T00:00:00Z", release_after: "2026-11-12T03:00:00Z" }] });
  assert.equal(s.waitingUntil, "2026-11-12");
});

test("nothing left to reach the minimum once it is passed, and no date without a waiting amount", () => {
  const s = summarize({ pending: 0, available: 5200, min_payout: 5000, submissions: [] });
  assert.equal(s.left, 0);
  assert.equal(s.waitingUntil, null);
  assert.equal(s.reviewCount, 0);
});

test("내역 puts videos, bonuses and payouts together, newest first, payouts as money going out", () => {
  const rows = history({ pending: 0, available: 0, min_payout: 5000,
    submissions: [{ ...sub("approved", "2026-11-14T03:00:00Z", 1000), submitted_at: "2026-11-05T09:00:00Z" }],
    bonuses: [{ bonus_id: "b", kind: "community_popular", points: 300, state: "released", decided_at: "2026-11-07T00:00:00Z" }],
    payouts: [{ payout_id: "p", amount: 5000, state: "failed", requested_at: "2026-11-08T00:00:00Z" }] }, () => "된장찌개");
  assert.deepEqual(rows.map((r) => [r.kind, r.title, r.tag, r.sign]), [
    ["payout", "받기", "실패 · 포인트 돌려받음", -1], ["bonus", "추가 리워드 · 커뮤니티 인기", "받을 수 있음", 1], ["video", "된장찌개 영상", "확정 대기", 1],
  ]);
  assert.equal(rows[2].until, "2026-11-14T03:00:00Z");
});

const rec = (o: Partial<Rec>): Rec => ({ id: "r", dish: "김치찌개", date: "2026-11-08", duration: 400, train: true, mark: true, mime: "video/mp4", confirmMode: "step",
  upload: { request_id: "u1", state: "done", sent: "x" }, steps: [1, 2, 3].map((i) => ({ label: `${i}`, start: i, end: i + 1 })), ...o });

test("a record that meets the gates the app can see is ready", () => {
  assert.ok(applyChecks(rec({}), { min_duration_s: 60, min_steps: 3 }).every((g) => g.ok));
});

test("모두 맞아요 (confirmMode all), no consent, a short video or no upload each say what to do", () => {
  const bad = (o: Partial<Rec>) => applyChecks(rec(o), { min_duration_s: 60, min_steps: 3 }).filter((g) => !g.ok).map((g) => g.id);
  assert.deepEqual(bad({ confirmMode: "all" }), ["G4"]);
  assert.deepEqual(bad({ train: false }), []);
  assert.deepEqual(bad({ duration: 45 }), ["G2"]);
  assert.deepEqual(bad({ upload: undefined }), ["upload"]);
  assert.match(applyChecks(rec({ confirmMode: "all" }), null).find((g) => g.id === "G4")!.fix, /하나씩/);
});

test("a screened-out offer names the failed gates from checks, or from the reason when checks are missing", () => {
  assert.deepEqual(failedGates({ checks: [{ name: "G1_consent", passed: true }, { name: "G4_steps", passed: false }] }), ["단계를 하나씩 확인해 주세요"]);
  assert.deepEqual(failedGates({ reason: "G2_min_duration, G5_caps" }), ["1분 넘는 영상만 받을 수 있어요", "오늘(또는 이번 달) 낼 수 있는 수를 넘었어요"]);
});

test("refusals are said in words, with the minimum when known, and an unknown code gets the general line", () => {
  assert.equal(rewardError("below_minimum", 5000), "5,000원부터 받을 수 있어요");
  assert.equal(rewardError("payout_method_unverified"), "계좌 확인이 끝나면 받을 수 있어요");
  assert.equal(rewardError("something_new"), "잠시 뒤 다시 해 주세요");
  assert.equal(rewardError(undefined), "잠시 뒤 다시 해 주세요");
});

test("the account form takes a 3-digit bank, 6-20 digits and a name", () => {
  assert.ok(validAccount("004", "1234567890", "진미리"));
  assert.ok(!validAccount("04", "1234567890", "진미리"));
  assert.ok(!validAccount("004", "12345", "진미리"));
  assert.ok(!validAccount("004", "1234567890", "  "));
});

test("cash is said in 원 and dates as 월 일", () => {
  assert.equal(won(3200), "3,200원");
  assert.equal(monthDay("2026-11-04"), "11월 4일");
});

// S15P31E109-557: the shortest video is said in the campaign's own length, not rounded to whole minutes or fixed at "1분"
test("a length is said in minutes and seconds as the campaign has it", () => {
  assert.equal(lengthText(60), "1분");
  assert.equal(lengthText(90), "1분 30초");      // Math.round(90 / 60) used to make this "2분"
  assert.equal(lengthText(45), "45초");
  assert.equal(lengthText(120), "2분");
  assert.equal(lengthText(61), "1분 1초");
  assert.equal(lengthText(600), "10분");
  assert.equal(lengthText(59.2), "1분");          // a part of a second counts up: never less than the server asks
});

test("what the app checks before applying names the campaign's own minimum length", () => {
  const g2 = (min: number | undefined) => applyChecks(rec({ duration: 10 }), min === undefined ? null : { min_duration_s: min, min_steps: 3 }).find((g) => g.id === "G2")!;
  assert.equal(g2(90).label, "1분 30초 넘는 영상이에요");
  assert.equal(g2(90).fix, "1분 30초 넘는 영상만 받을 수 있어요");
  assert.equal(g2(45).fix, "45초 넘는 영상만 받을 수 있어요");
  assert.equal(g2(120).fix, "2분 넘는 영상만 받을 수 있어요");
  assert.equal(g2(undefined).fix, "1분 넘는 영상만 받을 수 있어요");   // no campaign heard yet: the server's default of 60 s
  assert.ok(!g2(90).fix.includes("2분"));
});

test("a screened-out offer says the minimum length of the campaign, and 1분 only when nothing is known", () => {
  const out = { reason: "G2_min_duration, G5_caps" };
  assert.deepEqual(failedGates(out, 90), ["1분 30초 넘는 영상만 받을 수 있어요", "오늘(또는 이번 달) 낼 수 있는 수를 넘었어요"]);
  assert.equal(failedGates(out, 45)[0], "45초 넘는 영상만 받을 수 있어요");
  assert.equal(failedGates(out)[0], "1분 넘는 영상만 받을 수 있어요");
  assert.deepEqual(failedGates({ checks: [{ name: "G2_min_duration", passed: false, value: "40.5" }] }, 120), ["2분 넘는 영상만 받을 수 있어요"]);
});

// 리워드 운영 (-510, operator side of /admin/rewards): form checks match the server's limits, words for results and refusals

const okBonus: BonusForm = { user_id: "0b6c1f0e-5a1d-4c7e-9a43-2f6f2d1e8a10", kind: "streak_7d", achievement_key: "2026-11-03~09", evidence_url: "", evidence_metric: "", evidence_note: "7일 연속 기록 확인", points: "500" };

test("a bonus form is taken only within the server's limits", () => {
  assert.deepEqual(bonusProblems(okBonus), []);
  assert.equal(bonusProblems({ ...okBonus, user_id: "abc" }).length, 1);
  assert.equal(bonusProblems({ ...okBonus, kind: "" }).length, 1);
  assert.equal(bonusProblems({ ...okBonus, points: "50001" }).length, 1);
  assert.equal(bonusProblems({ ...okBonus, points: "0" }).length, 1);
  assert.equal(bonusProblems({ ...okBonus, evidence_url: "http://x.com" }).length, 1);
  assert.equal(bonusProblems({ ...okBonus, evidence_metric: "-3" }).length, 1);
  assert.equal(bonusProblems({ ...okBonus, evidence_note: " " }).length, 1);
  assert.deepEqual(bonusBody({ ...okBonus, evidence_metric: " 1200 ", evidence_url: " https://blog.example/1 " }, "id1"), {
    bonus_id: "id1", user_id: okBonus.user_id, kind: "streak_7d", achievement_key: "2026-11-03~09",
    evidence_url: "https://blog.example/1", evidence_metric: 1200, evidence_note: "7일 연속 기록 확인", points: 500,
  });
});

test("a campaign starts and ends at midnight Korean time and must end after it starts", () => {
  const f: CampaignForm = { id: "2026-11-basic", rules_version: "v1", base_points: "300", budget: "1000000", starts_at: "2026-11-10", ends_at: "2026-12-31", hold_days: "", daily_cap: "", monthly_cap: "" };
  assert.deepEqual(campaignProblems(f), []);
  assert.deepEqual(campaignBody(f), { id: "2026-11-basic", rules_version: "v1", base_points: 300, budget: 1000000,
    starts_at: "2026-11-10T00:00:00+09:00", ends_at: "2027-01-01T00:00:00+09:00", hold_days: 7, daily_cap: 1, monthly_cap: 4 });
  // the most the company can pay is the budget; one person gets at most base x monthly cap a month
  assert.deepEqual(campaignCost(f), { perPersonMonth: 1200, maxVideos: 3333, budget: 1000000 });
  assert.equal(campaignCost({ ...f, base_points: "" }), null);
  assert.equal(campaignProblems({ ...f, base_points: "" }).length, 1);
  assert.equal(campaignProblems({ ...f, budget: "100" }).length, 1);
  assert.equal(campaignProblems({ ...f, daily_cap: "5", monthly_cap: "3" }).length, 1);
  // the end day is the last day people can submit (sent as the next day's 0시); a one-day campaign is fine
  assert.deepEqual(campaignProblems({ ...f, ends_at: "2026-11-10" }), []);
  assert.equal(campaignProblems({ ...f, ends_at: "2026-11-09" }).length, 1);
  assert.equal(kstDayAfter("2026-02-28"), "2026-03-01T00:00:00+09:00");
  assert.equal(kstDayAfter("2028-02-28"), "2028-02-29T00:00:00+09:00");
  assert.equal(kstDayAfter("2026-02-30"), null);
  assert.equal(campaignProblems({ ...f, id: "한글" }).length, 1);
  assert.equal(campaignProblems({ ...f, hold_days: "91" }).length, 1);
  assert.equal(kstStart("2026-02-30"), null);
  assert.equal(kstStart("2026/11/10"), null);
});

test("operator lines say the check, the payout and the refusal in words", () => {
  assert.equal(checkLine({ name: "G2_min_duration", passed: true, value: "95.2" }), "통과 · 영상 길이 (95.2)");
  assert.equal(checkLine({ name: "G4_steps", passed: false }), "미달 · 단계별 확인");
  assert.equal(payoutLine({ amount: 12000, tax_withheld: 0, net_paid: 12000 }), "12,000원 · 세금 0원 · 실제 12,000원");
  assert.equal(payoutLine({ amount: 5000 }), "5,000원");
  assert.equal(adminError({ status: 403 }), "운영자 로그인만 할 수 있어요");
  assert.equal(adminError({ status: 409, code: "wrong_state" }), "이미 처리됐거나 지금 상태에서는 할 수 없어요");
  assert.equal(adminError({ status: 409, code: "new_code" }), "처리하지 못했어요 (new_code)");
  assert.equal(adminError({ status: 404, code: "no_submission" }), "그 신청을 찾지 못했어요. ID를 확인해 주세요");
  // Spring's own 400/500 bodies put words in `error`; they are not shown as codes
  assert.equal(adminError({ status: 400, code: "Bad Request" }), "서버가 입력값을 받지 않았어요. 칸을 다시 확인해 주세요");
  assert.equal(adminError({ status: 500, code: "Internal Server Error" }), "서버에서 처리하지 못했어요 (500). 잠시 뒤 다시 해 주세요");
  assert.equal(adminError(new Error("network")), "서버에 연결하지 못했어요. 잠시 뒤 다시 해 주세요");
});
test("모집 기준과 이전 학습 동의 판정을 각각 알기 쉬운 말로 보여준다",()=>{
 assert.deepEqual(failedGates({checks:[{name:"G1_recruitment_basis",passed:false}]}),["모집 참여 조건을 확인해 주세요"]);
 assert.equal(checkLine({name:"G1_recruitment_basis",passed:true}),"통과 · 모집 참여 기준");
 assert.equal(checkLine({name:"G1_consent",passed:false}),"미달 · 학습 활용 동의");
});
