# S15P31E109-839 영상 길이 비례 포인트 — 인계

**상태 (2026-11-16):** 서버·앱 구현과 시험 완료, Draft MR. **병합·배포·운영 DB 마이그레이션·APK 교체는 하지 않았다.** 사용자(장효준)가 아래 디자인 시안을 고른 뒤 조율 세션이 진행한다.

## 무엇을 바꾸나

지금 리워드는 "영상 한 편에 얼마(원)"다(1P = 1원, 지금 모집은 1편 네이버페이 1만 원, 최대 3편). 다음 캠페인부터는 **영상 길이에 비례하는 포인트**를 쌓는다.

- 계산: `포인트 = 영상 길이(초) ÷ 3600 × 1,000`. 영상 1시간 = 1,000p, 21분 = 350p, 1분 ≈ 16.67p. 라벨링 영상이 시장에서 1시간 단위로 거래되기 때문이다(사용자 결정 2026-11-16).
- 영상 길이는 앱이 보낸 값이 아니라 **서버가 request-service의 분석 결과에서 옮겨 적은 길이**(`reward.submission.duration_s`)다.
- 서버는 소수 6자리까지 저장하고(1초 = 0.277778p) 화면은 반올림해 `350p`처럼 보여 준다.
- 포인트는 지금과 같은 자동 검사(G0 기간, G1 모집 기준·동의, G2 최소 길이, G3 처음 내는 영상, G4 단계 3개 이상을 하나씩 확인, G5 하루·월 상한)와 **운영자 승인**을 통과한 영상에만 쌓인다. 승인 뒤 보류 기간(hold_days)이 지나면 "확정 대기"에서 "확정"으로 바뀌고, 그 전에 학습 동의를 철회하면 회수된다.
- **원화 환산 비율은 정하지 않았다.** 그래서 이 포인트는 원화 장부와 다른 표에 두고, 화면에 원(₩)·받기(출금) 버튼을 붙이지 않는다. 포인트 거래·선물·상점도 없다(선불전자지급수단 규제 위험).

## 기존 캠페인과의 분리

| | 기존 편당 원 캠페인 (`won_per_video`) | 새 시간 비례 캠페인 (`points_per_hour`) |
|---|---|---|
| 금액 칸 | `base_points`(원), `step_bonus` | `points_per_hour`(기본 1000). `base_points`·`step_bonus`는 0으로 DB가 강제 |
| `budget` 뜻 | 원 예산 | **포인트 상한(p)** |
| 승인 때 저장 | `submission.points` + `reward.account`·`reward.ledger` | `submission.time_points` + **`reward.point_account`·`reward.point_ledger`** |
| 출금·추가 리워드 | 있음 | 없음(추가 리워드를 이 캠페인에 주면 422로 거절) |
| 앱 표시 | `3,200원`, 받기 버튼 | `350p`, 원·받기 없음 |

기존 캠페인 행은 마이그레이션 뒤 모두 `won_per_video`로 남고, 승인·회수·해제 함수는 시간 비례 캠페인일 때만 새 갈래로 간다. 그래서 진행 중 모집의 금액·장부·화면은 바뀌지 않는다(기존 시험 그대로 통과).

## 배포 때 할 일 (평가 11/17 이후, 사용자가 시안을 고른 뒤)

1. 디자인 안은 사용자가 골라 반영했다(요약 C·내역 A·안내 B·신청 C, 11/16).
2. 운영 백업 → app-service 배포 → MR 병합. Flyway가 `V52__time_points.sql`을 적용한다. 운영의 마지막 버전이 V51(`V51__draft_end_tolerance.sql`, S15P31E109-842)이라 처음 정한 V51에서 V52로 번호를 바꿨다(2026-11-16).
3. 새 캠페인 만들기(운영자 계정, 예시 값은 설명용):

```http
POST /api/app/v1/admin/rewards/campaigns
{ "id": "time-2026-12", "rules_version": "2026-12-time-r1", "reward_unit": "points_per_hour",
  "budget": 100000, "starts_at": "2026-12-01T00:00:00+09:00", "ends_at": "2026-12-31T23:59:59+09:00",
  "consent_basis": "recruitment_only", "evaluation_expires_at": "...", "min_duration_s": 300 }
```

`points_per_hour`를 빼면 1000이다. `budget`은 포인트 상한이다(100,000p = 영상 100시간). `base_points`를 넣으면 400 `bad_reward_unit`으로 거절한다. 앱의 신청 칸(RewardApply)은 지금처럼 `recruitment_only` + `evaluation_expires_at`가 있는 캠페인에서만 열린다.

4. 새 APK는 `apps/cooking_app/tools/build-apk.sh`(Docker 로컬 빌드)로 만든다.

## 디자인 시안

`design-options/` — 요소마다 A·B·C 3안, 휴대폰 화면(390×844, 2배 해상도) PNG와 요소별 비교표(`compare-*.png`). 자세한 설명은 [design-options/README.md](design-options/README.md).

## 시험

- 서버: `cd services/app-service && ./mvnw.cmd test` (임시 PostgreSQL 16, 운영 DB 미접속). 새 시험 `TimePointsIntegrationTest` 6개.
- 앱: `cd apps/cooking_app && npm test && npx tsc --noEmit`. 새 시험 `tests/timepoints.test.ts` 7개.

## 남은 위험

- 원화 환산 비율이 정해지면 한 건 5만 원(기타소득 과세최저한) 상한과 출금 규칙을 포인트 쪽에도 다시 설계해야 한다. 지금 포인트 표에는 상한 CHECK가 없다(영상 길이로만 커진다. 3시간 = 3,000p).
- 관리자 대시보드(tools/admin_dashboard)와 앱 관리자 화면의 캠페인 만들기 양식은 아직 편당 원만 만든다. 시간 비례 캠페인은 위 API로 만든다.
- 시간 비례 캠페인이 열린 동안 운영자가 추가 리워드(원)를 주려면 원화 캠페인을 지정해야 한다.
