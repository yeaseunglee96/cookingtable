// S15P31E109-932: 모집 참여자에게 영상별 리워드 진행과 지급을 보인다(장효준 확정 A안).
// 상태 → 칩 문구, 받을 포인트 합계와 세 칸, "방금" 배지, 새 지급 알림(처음 확인 포함), 알림 누름 판정, 내 요리 맨 위 판독 줄 고르기를 본다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import {
  chipsByRecord, isRewardNotice, jobChip, JUST_PAID_MS, justPaidLine, paidNoticePlan, parseParticipationRewards, readingChip, readingPointers,
  decisionStamp, paidKey, receivableWon, REWARD_NOTICE_KIND, rewardChip, rewardCounts, rewardDish, SEEN_KEEP, type ParticipationRewards,
} from "../src/lib/participationrewards";
import type { AnalysisPointer } from "../src/lib/durableAnalysis";

const won = (n: number) => `${Math.round(n).toLocaleString("ko-KR")}원`;
const dishes: Record<string, string> = { a: "제육볶음", b: "감자조림", c: "어묵탕" };
const dish = (id: string) => dishes[id] ?? "요리";
const NOW = Date.parse("2026-11-17T03:00:00Z");
const ids = (seen: readonly string[]) => seen.map((k) => k.split("@")[0]).sort();

// API 약속(reward-contract.md "앱 API")의 예시 그대로
const sample = {
  enrolled: true, amount_won: 10000, max_per_person: 3,
  totals: { paid_won: 20000, sent_won: 0, reviewing: 1, paid: 2, sent: 0 },
  items: [
    { client_id: "a", state: "paid", amount_won: 10000, decided_at: "2026-11-17T02:02:00Z", sent_at: null },
    { client_id: "c", state: "paid", amount_won: 10000, decided_at: "2026-11-16T01:00:00Z", sent_at: null },
    { client_id: "b", state: "queue", amount_won: 10000, decided_at: null, sent_at: null },
  ],
};
const parsed = () => parseParticipationRewards(sample)!;

test("서버 답을 읽는다: 약속한 모양은 그대로, 모양이 다르면 null(화면은 조용히 숨김)", () => {
  const r = parsed();
  assert.equal(r.enrolled, true);
  assert.equal(r.items.length, 3);
  assert.deepEqual(r.totals, sample.totals);
  assert.equal(parseParticipationRewards(null), null);
  assert.equal(parseParticipationRewards({ error: "not_found" }), null);
  assert.equal(parseParticipationRewards("<html>"), null);
  // 모르는 상태값·id 없는 줄은 버린다
  const odd = parseParticipationRewards({ enrolled: true, items: [{ client_id: "x", state: "weird" }, { state: "paid" }, { client_id: "y", state: "sent" }] })!;
  assert.deepEqual(odd.items.map((i) => i.client_id), ["y"]);
  // totals가 없으면 items로 센다
  assert.deepEqual(odd.totals, { paid_won: 0, sent_won: 10000, reviewing: 0, paid: 0, sent: 1 });
});

test("모집 신청 안 함(enrolled:false): 칩이 하나도 없다", () => {
  const r = parseParticipationRewards({ enrolled: false, items: [{ client_id: "a", state: "paid" }] })!;
  assert.equal(r.items.length, 0);
  assert.equal(chipsByRecord(r).size, 0);
  assert.equal(chipsByRecord(null).size, 0);
});

test("상태 칩 문구(A안)", () => {
  assert.equal(rewardChip("reading").label, "AI 판독 중");
  assert.equal(rewardChip("not_cooking").label, "요리 영상 아님");
  assert.equal(rewardChip("read_failed").label, "판독 실패");
  // S15P31E109-930 후속: 서버가 단계 없는 영상을 나눠 보내면 버리지 않고 칩으로 보인다(확인 중 개수에는 들지 않는다)
  const split = parseParticipationRewards({ enrolled: true, items: [{ client_id: "n", state: "not_cooking" }, { client_id: "f", state: "read_failed" }, { client_id: "r", state: "reading" }] })!;
  assert.deepEqual([...chipsByRecord(split).entries()].map(([id, c]) => `${id}:${c.label}`), ["n:요리 영상 아님", "f:판독 실패", "r:AI 판독 중"]);
  assert.equal(split.totals.reviewing, 0);
  assert.equal(rewardChip("queue").label, "확인 중");
  assert.equal(rewardChip("held").label, "확인 중");
  assert.equal(rewardChip("paid").label, "1만 원 받을 예정");
  assert.equal(rewardChip("sent").label, "받음");
  assert.equal(rewardChip("rejected").label, "지급 안 됨");
  assert.equal(rewardChip("paid").tone, "green");
  assert.equal(chipsByRecord(parsed()).get("b")?.label, "확인 중");
});

test("받을 포인트 = 지급 + 보냄, 세 칸은 확인 중 / 보내 드릴 것(paid) / 받음(sent)", () => {
  const r = parsed();
  assert.equal(receivableWon(r), 20000);
  assert.equal(receivableWon({ ...r, totals: { ...r.totals, paid_won: 10000, sent_won: 20000 } }), 30000);
  assert.deepEqual(rewardCounts(r), { reviewing: 1, toSend: 2, received: 0 });
});

test("방금 배지: 최근에 지급된 것만, 여러 편이면 '외 N편'", () => {
  const r = parsed();
  assert.equal(justPaidLine(r, NOW, dish, won), "+10,000원 방금 · 제육볶음");
  assert.equal(justPaidLine(r, NOW + JUST_PAID_MS, dish, won), null);
  const two: ParticipationRewards = { ...r, items: r.items.map((i) => (i.client_id === "c" ? { ...i, decided_at: "2026-11-17T01:00:00Z" } : i)) };
  assert.equal(justPaidLine(two, NOW, dish, won), "+20,000원 방금 · 제육볶음 외 1편");
  // 이미 보낸(sent) 것은 "방금 들어온 돈"이 아니다
  const sent: ParticipationRewards = { ...r, items: r.items.map((i) => ({ ...i, state: i.state === "paid" ? "sent" as const : i.state })) };
  assert.equal(justPaidLine(sent, NOW, dish, won), null);
});

test("지급 알림: 아직 알리지 않은 paid 하나면 '10,000원이 들어왔어요 / <요리> 영상이 확인됐어요'", () => {
  const plan = paidNoticePlan(parsed(), ["c"], dish, won);
  assert.deepEqual(plan.notice, { title: "10,000원이 들어왔어요", body: "제육볶음 영상이 확인됐어요. 눌러서 포인트 보기" });
  // the old entry "c" (an id only, from before S15P31E109-938) is written again as id@decision; a is new
  assert.deepEqual(plan.seen, ["c@20261116010000", "a@20261117020200"]);
  assert.equal(plan.changed, true);
});

test("지급 알림: 이미 알린 것뿐이면 다시 알리지 않고, 여러 편이 새로 들어오면 한 번에 묶는다", () => {
  // an old list (ids only, written before the update) tells nothing again; it is only written again in the new form
  const upgraded = paidNoticePlan(parsed(), ["a", "c"], dish, won);
  assert.equal(upgraded.notice, null);
  assert.equal(upgraded.changed, true);
  assert.deepEqual([...upgraded.seen].sort(), ["a@20261117020200", "c@20261116010000"]);
  assert.equal(paidNoticePlan(parsed(), upgraded.seen, dish, won).changed, false);
  const both = paidNoticePlan(parsed(), [], dish, won);
  assert.deepEqual(both.notice, { title: "20,000원이 들어왔어요", body: "제육볶음 외 1편이 확인됐어요. 눌러서 포인트 보기" });
});

test("지급 알림: 이 휴대폰에서 처음 확인할 때 예전 지급은 알리지 않고 적기만, 보낸(sent)·확인 중은 알리지 않는다", () => {
  // S15P31E109-938: a (58 minutes ago) and c (a day ago) are old payments: written down, not told
  const first = paidNoticePlan(parsed(), null, dish, won, NOW);
  assert.equal(first.notice, null);
  assert.equal(first.changed, true);
  assert.deepEqual(ids(first.seen), ["a", "c"]);
  // 그다음 확인에서는 같은 것을 다시 알리지 않는다
  assert.equal(paidNoticePlan(parsed(), first.seen, dish, won).notice, null);
  // paid가 하나도 없으면 알림 없이 "확인했음"만 남긴다(다음부터 새 지급만 알림)
  const none = parseParticipationRewards({ enrolled: true, items: [{ client_id: "b", state: "queue" }, { client_id: "c", state: "sent" }] })!;
  const quiet = paidNoticePlan(none, null, dish, won);
  assert.equal(quiet.notice, null);
  assert.equal(quiet.changed, true);
  assert.deepEqual(quiet.seen, []);
});

// S15P31E109-938 (장효준 실기기 11/17): 10,000원을 이미 받은 사람이 로그아웃 뒤 다시 로그인했고(알린 목록이 지워짐), 한 편이 더 지급되자
// "20,000원이 들어왔어요"가 왔다. 목록이 없을 때는 방금(FIRST_LOOK_MS 안) 지급된 것만, 그 금액만 알린다
test("지급 알림: 목록 없음 + 예전 지급 1편 + 방금 지급 1편 → 10,000원 알림, 예전 지급만 → 알림 없음", () => {
  const r = parseParticipationRewards({ enrolled: true, items: [
    { client_id: "c", state: "paid", amount_won: 10000, decided_at: "2026-11-16T01:00:00Z", dish: "어묵탕" },
    { client_id: "a", state: "paid", amount_won: 10000, decided_at: new Date(NOW - 2 * 60_000).toISOString(), dish: "제육볶음" },
  ] })!;
  const plan = paidNoticePlan(r, null, dish, won, NOW);
  assert.deepEqual(plan.notice, { title: "10,000원이 들어왔어요", body: "제육볶음 영상이 확인됐어요. 눌러서 포인트 보기" });
  assert.deepEqual(ids(plan.seen), ["a", "c"], "both are written down, so neither is told again");
  assert.equal(paidNoticePlan(r, plan.seen, dish, won, NOW + 60_000).notice, null);
  // only old payments: nothing is told, both are written down
  const old = parseParticipationRewards({ enrolled: true, items: [{ client_id: "c", state: "paid", amount_won: 10000, decided_at: "2026-11-16T01:00:00Z" }] })!;
  const quiet = paidNoticePlan(old, null, dish, won, NOW);
  assert.equal(quiet.notice, null);
  assert.deepEqual(ids(quiet.seen), ["c"]);
  // 11 minutes ago is not "just now" any more; a time the phone cannot read is never "just now"
  const late = parseParticipationRewards({ enrolled: true, items: [{ client_id: "a", state: "paid", decided_at: new Date(NOW - 11 * 60_000).toISOString() }] })!;
  assert.equal(paidNoticePlan(late, null, dish, won, NOW).notice, null);
  const odd = parseParticipationRewards({ enrolled: true, items: [{ client_id: "a", state: "paid", decided_at: "어제" }] })!;
  assert.equal(paidNoticePlan(odd, null, dish, won, NOW).notice, null);
  // with a list, the title is the new one only, however many were paid before
  const next = paidNoticePlan(r, ["c"], dish, won, NOW);
  assert.equal(next.notice?.title, "10,000원이 들어왔어요");
});

// S15P31E109-938 (장효준 보고 11/17): 지급을 되돌렸다가(reopen) 다시 지급하면 알림이 올 때도 안 올 때도 있었다(목록이 기록 id만 기억).
// 같은 지급 = 기록 id + 지급 결정 시각(decided_at). 다시 지급하면 서버가 새 시각을 찍으므로 결정마다 한 번 알린다
test("지급 알림: 지급→알림, 되돌림→다시 지급→알림 1번, 같은 응답 두 번 읽기→알림 없음", () => {
  const at = (iso: string | null) => parseParticipationRewards({ enrolled: true, items: [{ client_id: "a", state: iso ? "paid" : "queue", amount_won: 10000, decided_at: iso }] })!;
  const paid1 = at("2026-11-17T02:50:00.123456Z");
  const one = paidNoticePlan(paid1, [], dish, won, NOW);
  assert.equal(one.notice?.title, "10,000원이 들어왔어요");
  // the same answer read again (the 30 s refresh, another screen): nothing
  const twice = paidNoticePlan(paid1, one.seen, dish, won, NOW);
  assert.equal(twice.notice, null);
  assert.equal(twice.changed, false);
  // taken back (queue): nothing; paid again with a new decision: told once
  const back = paidNoticePlan(at(null), twice.seen, dish, won, NOW);
  assert.equal(back.notice, null);
  const paid2 = at("2026-11-17T02:55:10Z");
  const again = paidNoticePlan(paid2, back.seen, dish, won, NOW);
  assert.equal(again.notice?.title, "10,000원이 들어왔어요");
  assert.equal(paidNoticePlan(paid2, again.seen, dish, won, NOW).notice, null);
  // the app had not asked between the first payment and the take-back: the second decision is still told once, and only once
  const missed = paidNoticePlan(paid2, [], dish, won, NOW);
  assert.equal(missed.notice?.title, "10,000원이 들어왔어요");
  assert.equal(paidNoticePlan(paid2, missed.seen, dish, won, NOW).notice, null);
  // the server's old text of the same decision ("2026-11-17 02:55:10.0", UTC) is the same decision as its ISO text
  assert.equal(decisionStamp("2026-11-17 02:55:10.0"), decisionStamp("2026-11-17T02:55:10Z"));
  assert.equal(paidNoticePlan(at("2026-11-17 02:55:10.0"), again.seen, dish, won, NOW).notice, null);
  assert.equal(paidKey({ client_id: "a", decided_at: "2026-11-17T02:55:10Z" }), "a@20261117025510");
});

test("요리 이름: 휴대폰 기록 이름, 없으면 서버가 준 이름, 그것도 없으면 '요리'", () => {
  const r = parseParticipationRewards({ enrolled: true, items: [{ client_id: "x", state: "paid", dish: " 된장찌개 " }, { client_id: "y", state: "paid" }] })!;
  assert.equal(r.items[0].dish, "된장찌개");
  assert.equal(r.items[1].dish, null);
  const name = rewardDish(r, (id) => (id === "a" ? "제육볶음" : undefined));
  assert.equal(name("a"), "제육볶음");
  assert.equal(name("x"), "된장찌개");
  assert.equal(name("y"), "요리");
  assert.equal(rewardDish(null, () => undefined)("x"), "요리");
  // the notice and the badge name a record this phone does not have
  const plan = paidNoticePlan(r, [], name, won, NOW);
  assert.match(plan.notice!.body, /^된장찌개 외 1편이 확인됐어요/);
});

test("지급 알림: 모집 신청 안 함·서버 없음이면 아무것도 적지 않는다, 알린 목록은 최근 SEEN_KEEP개", () => {
  assert.equal(paidNoticePlan(null, null, dish, won).changed, false);
  assert.equal(paidNoticePlan(parseParticipationRewards({ enrolled: false })!, null, dish, won).changed, false);
  const many = Array.from({ length: SEEN_KEEP }, (_, i) => `old-${i}`);
  const plan = paidNoticePlan(parsed(), many, dish, won);
  assert.equal(plan.seen.length, SEEN_KEEP);
  assert.equal(plan.seen.at(-1), "c@20261116010000");
});

test("알림을 누르면: 지급 알림만 포인트 화면으로(판독 알림은 그대로)", () => {
  assert.equal(isRewardNotice({ kind: REWARD_NOTICE_KIND }), true);
  assert.equal(isRewardNotice({ request_id: "3f0c2c1e-0000-4000-8000-000000000000" }), false);
  assert.equal(isRewardNotice({ kind: "split" }), false);
  assert.equal(isRewardNotice(null), false);
  const layout = readFileSync(join(__dirname, "..", "src/app/_layout.tsx"), "utf8");
  assert.match(layout, /isRewardNotice\(response\.notification\.request\.content\.data\)[\s\S]{0,80}router\.push\("\/points"\)/);
});

const ptr = (recordId: string, ageH: number, extra: Partial<AnalysisPointer> = {}): AnalysisPointer => ({
  owner: "u", recordId, uploadId: `up-${recordId}`, inputRef: `media:up-${recordId}`, requestId: undefined, durationSeconds: 300,
  createdAt: new Date(NOW - ageH * 3600_000).toISOString(), dish: recordId, ...extra,
});

test("내 요리 맨 위 판독 줄: 저장 안 됨·하루 안·최근 것부터 3개, 같은 기록은 한 번", () => {
  const list = [ptr("old", 30), ptr("p1", 5), ptr("saved", 4), ptr("p2", 3), ptr("p3", 2), ptr("p4", 1), ptr("p4", 0.5), ptr("bare", 0.2, { inputRef: undefined })];
  const picked = readingPointers(list, new Set(["saved"]), NOW);
  assert.deepEqual(picked.map((p) => p.recordId), ["p4", "p3", "p2"]);
  assert.equal(picked[0].createdAt, list[6].createdAt);   // 같은 기록이면 가장 최근 주소
});

test("판독 줄 칩: 진행 중 'AI 판독 중', 요리 아님 '요리 영상 아님', 단계 나옴 '단계 확인하기', 취소는 줄 없음", () => {
  assert.equal(readingChip({ phase: "analysing" })?.label, "AI 판독 중");
  assert.equal(readingChip({ phase: "queued" })?.label, "AI 판독 중");
  assert.equal(readingChip({ phase: "awaiting_steps" })?.label, "AI 판독 중");
  assert.equal(readingChip({ phase: "failed", notCooking: true })?.label, "요리 영상 아님");
  assert.equal(readingChip({ phase: "ready" })?.label, "단계 확인하기");
  assert.equal(readingChip({ phase: "failed" })?.label, "판독 멈춤");
  assert.equal(readingChip({ phase: "cancelled" }), null);
  assert.equal(jobChip(null)?.label, "AI 판독 중");
  assert.equal(jobChip({ kind: "not_cooking" })?.label, "요리 영상 아님");
  assert.equal(jobChip({ kind: "failed" }), null);
});

test("포인트 화면: 모집 참여자에게는 계좌 등록·받기·리워드 신청이 보이지 않는다(모집 화면이 먼저 그려진다)", () => {
  const src = readFileSync(join(__dirname, "..", "src/app/points.tsx"), "utf8");
  const recruitBranch = src.slice(src.indexOf("{recruit ? ("), src.indexOf(") : !sum || !me ? ("));
  assert.match(recruitBranch, /<RecruitRewards /);
  const view = src.slice(src.indexOf("function RecruitRewards"), src.indexOf("const st = StyleSheet.create"));
  assert.doesNotMatch(view, /RewardApply|\/account|받기|requestPayout/);
  assert.match(view, /운영자가 네이버페이로 보내 드려요\. 보내면 '받음'으로 바뀌어요\./);
});
