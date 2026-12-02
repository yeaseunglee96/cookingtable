-- S15P31E109-509: 리워드 지급 운영사(로보터블)가 세무 신고·회계·운영 점검에 쓰는 조회.
-- app-service DB(Flyway V10 reward 스키마)에서 읽기만 한다. 날짜 범위는 :from(포함)·:to(제외)로 바꿔 쓴다(서울 시각 기준).
-- 개인을 식별하는 값(닉네임·계좌)은 내보내지 않는다. 개인별 조회(R2)는 세무 신고에 필요할 때만, 권한 있는 담당자가 한다.

-- R1. 월별 지급 합계: 원천징수이행상황신고서에 넣을 지급 내역(과세최저한 이하라 세액이 0이어도 지급 내역은 신고 대상일 수 있음)
SELECT date_trunc('month', settled_at AT TIME ZONE 'Asia/Seoul')::date AS month,
       count(*)                      AS payouts,
       count(DISTINCT user_id)       AS people,
       sum(amount)                   AS gross_points,
       sum(tax_withheld)             AS tax_withheld,
       sum(net_paid)                 AS net_paid
  FROM reward.payout
 WHERE state = 'paid'
   AND settled_at >= TIMESTAMPTZ '2026-11-01 00:00:00+09' AND settled_at < TIMESTAMPTZ '2026-12-01 00:00:00+09'
 GROUP BY 1 ORDER BY 1;

-- R2. 사람별·지급사유별 적립: "건별 5만원" 판단 근거. 영상 한 편(제출 한 건)이 지급 사유 하나다.
--     5만원을 넘는 건이 있으면 안 된다(캠페인 CHECK). 이 결과가 비어 있어야 정상이다.
SELECT s.id AS submission_id, s.user_id, s.points, s.decided_at
  FROM reward.submission s
 WHERE s.state IN ('approved','released') AND s.points > 50000;
SELECT b.id AS bonus_id, b.user_id, b.kind, b.points, b.decided_at   -- 추가 리워드도 한 건(달성 하나)이 지급 사유 하나다
  FROM reward.bonus b
 WHERE b.state IN ('approved','released') AND b.points > 50000;

-- R3. 사람별 월 지급 합계(지급명세서 제출이 필요하다고 세무사가 판단한 경우에만 사용)
SELECT p.user_id, date_trunc('month', p.settled_at AT TIME ZONE 'Asia/Seoul')::date AS month,
       count(*) AS payouts, sum(p.amount) AS gross_points, sum(p.tax_withheld) AS tax_withheld
  FROM reward.payout p
 WHERE p.state = 'paid'
   AND p.settled_at >= TIMESTAMPTZ '2026-11-01 00:00:00+09' AND p.settled_at < TIMESTAMPTZ '2026-12-01 00:00:00+09'
 GROUP BY 1, 2 ORDER BY 2, 1;

-- R4. 아직 나가지 않은 포인트(회계상 미지급 잔액 검토용): 보류 + 출금 가능 + 송금 진행 중
SELECT (SELECT coalesce(sum(pending), 0)   FROM reward.account) AS pending_points,
       (SELECT coalesce(sum(available), 0) FROM reward.account) AS available_points,
       (SELECT coalesce(sum(amount), 0) FROM reward.payout WHERE state IN ('requested','approved','sending')) AS in_flight_points;

-- R5. 캠페인 예산 사용
SELECT id, rules_version, budget, spent, budget - spent AS left_points, starts_at, ends_at FROM reward.campaign ORDER BY starts_at;

-- R6. 매일 점검: 대사 불일치(비어 있어야 정상), 1시간 넘게 송금 중인 출금, 검수 대기 수
SELECT * FROM reward.reconcile;
SELECT id AS payout_id, requested_at FROM reward.payout WHERE state = 'sending' AND requested_at < clock_timestamp() - interval '1 hour';
SELECT count(*) AS in_review FROM reward.submission WHERE state = 'in_review';

-- R7. 운영자 행동 기록(감사용)
SELECT at, actor, action, target, reason FROM reward.admin_action
 WHERE at >= TIMESTAMPTZ '2026-11-01 00:00:00+09' AND at < TIMESTAMPTZ '2026-12-01 00:00:00+09' ORDER BY at;

-- R8. 월별 추가 리워드(7일 달성·커뮤니티 인기·외부 조회수): 종류별 건수와 금액
SELECT date_trunc('month', decided_at AT TIME ZONE 'Asia/Seoul')::date AS month, kind, state, count(*) AS grants, sum(points) AS points
  FROM reward.bonus
 WHERE decided_at >= TIMESTAMPTZ '2026-11-01 00:00:00+09' AND decided_at < TIMESTAMPTZ '2026-12-01 00:00:00+09'
 GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
