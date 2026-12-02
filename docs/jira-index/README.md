# Jira 찾아보기 (긴 댓글 정리 색인)

조회 기준: 2026-11-11 23:55 KST. 대상은 Jira 프로젝트 S15P31E109에서 장효준이 담당자이거나 보고자인 작업 201건(에픽 제외)이다. 다른 팀원의 작업은 정리하지 않았다.

## 사용법

- 이 문서는 `git grep -n "S15P31E109-<번호>" docs/jira-index/README.md`처럼 키로 찾는다. 주제어(예: `Luna`, `Spring`, `APK`)로 찾아도 된다.
- 댓글이 길게 이어진 작업은 **정리 Task**(아래 표)에 현재 상태·핵심 수치·근거 링크·남은 일을 모아 두었다. 원래 작업에는 정리 Task를 가리키는 안내 댓글을 하나씩 달았고, 원래 작업의 본문·댓글은 고치지 않았다.
- 정리 Task는 2026-11-11 23:55 KST 시점 사실이다. 이후 새 댓글은 원래 작업에서 확인한다.
- 표의 "대표 MR"은 댓글과 `git log origin/master --merges`에서 확인한 것만 적었다. 이 PC에서는 GitLab MR 상태를 직접 조회하지 못해, "미확인"은 병합 여부를 확인하지 못했다는 뜻이다.

## 정리 Task 목록

| 주제 | 정리 Task | 제목 | 포함한 원래 작업 수 |
|---|---|---|---|
| 실험 나무 장부·재료 이름 바로잡기 | [S15P31E109-583](https://ssafy.atlassian.net/browse/S15P31E109-583) | [S1][기준합의] 3일 자율 실험 나무 장부 운영과 재료 이름 바로잡기 실험 댓글 정리 | 2 |
| 사람 정답 라벨·Luna 라벨 평가 | [S15P31E109-580](https://ssafy.atlassian.net/browse/S15P31E109-580) | [S1][라벨링] 사람 정답 라벨 품질과 Luna 라벨 평가 이력 정리 | 5 |
| 야간 자동 연구 루프(RTX 5060) | [S15P31E109-577](https://ssafy.atlassian.net/browse/S15P31E109-577) | [S1][벤치마크] RTX 5060 야간 자동 연구 루프와 AI 문맥 라벨 규칙 시험 결과 정리 | 1 |
| AI100 고정 기준선·레시피 맥락 피드백 루프 | [S15P31E109-578](https://ssafy.atlassian.net/browse/S15P31E109-578) | [S1][벤치마크] AI100 고정 기준선과 레시피 맥락 피드백 루프 시험 결과 정리 | 3 |
| Spring 서비스·artifact·서버 배포 준비 | [S15P31E109-581](https://ssafy.atlassian.net/browse/S15P31E109-581) | [S1][기준합의] Spring 요청·attempt·artifact 서비스 설계부터 서버 배포·토큰 검증까지 정리 | 9 |
| 조리 영상 수집·Gemini 초안 라벨 | [S15P31E109-579](https://ssafy.atlassian.net/browse/S15P31E109-579) | [S1][라벨링] 조리 영상 수집·편집 클립 생성과 Gemini AI 초안 라벨링 정리 | 7 |
| 10월 하순 S1 학습·분할점 검출 실험 | [S15P31E109-586](https://ssafy.atlassian.net/browse/S15P31E109-586) | [S1][벤치마크] 10월 하순 S1 학습·분할점 검출 실험 9건 결과 정리 | 9 |
| Git·Jira 전략·axMap·코드 reader | [S15P31E109-584](https://ssafy.atlassian.net/browse/S15P31E109-584) | [S1][기준합의] Git·Jira 전략과 코드 읽기 도구·작업공간 정리 작업 10건 정리 | 10 |
| 로보터블 미팅 발표 자료 | [S15P31E109-582](https://ssafy.atlassian.net/browse/S15P31E109-582) | [발표][발표자료] 로보터블 미팅용 S1 정리 발표와 발표 기준·키트 공유 자료 정리 | 3 |
| B2C Expo 앱·고객 소유 초안 공개 계약 | [S15P31E109-585](https://ssafy.atlassian.net/browse/S15P31E109-585) | [S4][기준합의] B2C Expo 앱 영상 입력과 고객 소유 AI 초안 공개 계약 구현 정리 | 9 |
| 11월 요리 기록 앱·백엔드·대시보드 | [S15P31E109-587](https://ssafy.atlassian.net/browse/S15P31E109-587) | [앱][프론트] 11월 요리 기록 앱 APK·폴드 QA·백엔드·관리자 대시보드·리워드 작업 정리 | 19 |
| 소형 VLM(2B 등) 판독 실험 | [S15P31E109-588](https://ssafy.atlassian.net/browse/S15P31E109-588) | [S3][벤치마크] 소형 VLM(2B 등) 판독 실험 결과와 계획 정리 | 15 |

## 주제별 색인

### 실험 나무 장부·재료 이름 바로잡기 — 정리: S15P31E109-583

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-563](https://ssafy.atlassian.net/browse/S15P31E109-563) | 장부를 master에 병합(!491,!492,!496,!499)하며 마디 판정·조율 이어받기를 기록, 11/11 23:48 4-4 개시 | 진행 중 | 5 | S15P31E109-583 | !491, !492, !496, !499, 3f09730b75, 7137f9542e, 5502e15e3e, d19222e17b | `docs/S15P31E109-563-experiment-tree`, `exp/S15P31E109-563-step-judge` |
| [S15P31E109-564](https://ssafy.atlassian.net/browse/S15P31E109-564) | 학습한 2B+자기 재료 목록을 기준 셋 통과로 채택(공개 주석 0.706), 서비스 사진 조건·잠근 채널 채점 준비 | 진행 중 | 9 | S15P31E109-583 | !474, !490, !493, !495, !497, !498, a7133881c6, 00442aab04, 70f84489a7, a14fd9bc56, 37c3dce8a7, 13c9988f36 | `exp/S15P31E109-564-ingredient-teacher`, `exp/S15P31E109-564-judge-sensitivity`, `exp/S15P31E109-564-locked-score`, `exp/S15P31E109-564-lora-self-list`, `exp/S15P31E109-564-min-size`, `exp/S15P31E109-564-service-input`, `exp/S15P31E109-524-ingredient-readers` |

### 사람 정답 라벨·Luna 라벨 평가 — 정리: S15P31E109-580

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-524](https://ssafy.atlassian.net/browse/S15P31E109-524) | 두 사람 경계 일치 ±3초 F1 0.81~0.86, 병목은 후보 경계 중 남길 것을 고르는 일, 2B·MOSS-VL 탐색 | 해야 할 일 | 8 | S15P31E109-580 | 미확인 (-524 전용 MR 번호 없음; 재료 읽기 브랜치는 !474 병합 a7133881c6) | `exp/S15P31E109-524-luna-human-relabel`, `exp/S15P31E109-524-labels-janghyojoon`, `exp/S15P31E109-524-2b-self-judge`, `exp/S15P31E109-524-labeling-enter-review`, `data/S15P31E109-524-jaehyeon-stage-labels`, `data/S15P31E109-524-jaehyeon-stage-labels-20261110`, `data/S15P31E109-524-jinmiri-stage-labels-20261110`, `data/S15P31E109-524-kojihyeok-stage-labels-20261110`, `data/S15P31E109-524-mojinseong-stage-labels-20261110`, `exp/S15P31E109-524-ingredient-readers` |
| [S15P31E109-345](https://ssafy.atlassian.net/browse/S15P31E109-345) | 단계 라벨 천장 0.579·0.431로 불채택, 사람 기준 제외한 v4 행위 라벨 lean+18장 고정(!270) | 해야 할 일 | 11 | S15P31E109-580 | !270, 6f3dc52abc | `exp/S15P31E109-345-luna-stage-reference` |
| [S15P31E109-370](https://ssafy.atlassian.net/browse/S15P31E109-370) | AI100 129클립을 낱장 72장 후 120장 v4f로 재라벨(AI 초안, 실패 0), !286 | 완료 | 4 | S15P31E109-580 | !286, 4ba3c3f9ed | `exp/S15P31E109-370-ai100-grid-relabel` |
| [S15P31E109-369](https://ssafy.atlassian.net/browse/S15P31E109-369) | 120장 448px v4f가 기준과 같은 정확도(차이 -0.001·+0.001)로 입력 약 66% 감소, !285 | 완료 | 5 | S15P31E109-580 | !285, 6d823a5463 | `exp/S15P31E109-369-ek100-luna-seg` |
| [S15P31E109-287](https://ssafy.atlassian.net/browse/S15P31E109-287) | 평가 기준에 따라 방법 순위가 뒤집힘(사람 단계는 KTS 4개/분, AI 동작은 20개/분), !194 | 해야 할 일 | 3 | S15P31E109-580 | !194, d91774fa5c, !288, 0cc7bb9435 | `exp/S15P31E109-287-review-score-audit` |

### 야간 자동 연구 루프(RTX 5060) — 정리: S15P31E109-577

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-193](https://ssafy.atlassian.net/browse/S15P31E109-193) | 야간 루프·AI100 문맥 라벨 규칙·재학습 시험. ±3초 F1 최고 0.573~0.79(AI라벨 기준), 운영 채택 없음 | 완료 | 61 | S15P31E109-577 | !144, !146, !167, !204, !208, !210, !214, !95 병합 미확인, !109 병합 미확인 | `exp/S15P31E109-193-ai100-relabel-P1`, `exp/S15P31E109-193-ai100-relabel-P2`, `exp/S15P31E109-193-ai100-relabel-P3`, `exp/S15P31E109-193-r4-rules`, `exp/S15P31E109-193-luna-handoff-20261029`, `docs/S15P31E109-193-r3-review-observe-questions`, `feat/S15P31E109-193-boundary-eval`, `work/S15P31E109-193-resume-decode-20261026` |

### AI100 고정 기준선·레시피 맥락 피드백 루프 — 정리: S15P31E109-578

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-31](https://ssafy.atlassian.net/browse/S15P31E109-31) | 10/16 31조건 S1 비교·Gemini S2 확인·40쪽 PDF 완료, 논문 PDF는 취소·되돌림 | 진행 중 | 15 | S15P31E109-578 | !23 (6c04c916c7) | `codex/s1-weekend-benchmark-20261016` |
| [S15P31E109-200](https://ssafy.atlassian.net/browse/S15P31E109-200) | AI100 125클립 strict ±3초 F1 34.72%, 지원확대 시 55.67%, 운영 채택 없음 | 진행 중 | 37 | S15P31E109-578 | !96 병합 미확인, !95 의존, 병합 미확인, master 일반커밋 5b73e9974d | `research/S15P31E109-200-ai100-fixed-20261026-032608` |
| [S15P31E109-402](https://ssafy.atlassian.net/browse/S15P31E109-402) | 7판까지 시험, 듬성 층은 KTS 분당 2개(0.314~0.341)를 넘지 못함 | 진행 중 | 10 | S15P31E109-578 | !347 (12415e87a9), !391 (da8dc3938d), !348·!349 병합 미확인 | `exp/S15P31E109-402-runpod-feedback` |

### Spring 서비스·artifact·서버 배포 준비 — 정리: S15P31E109-581

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-194](https://ssafy.atlassian.net/browse/S15P31E109-194) | Spring/DB 계약 후보·인프라 요구를 누적하고 MR !94와 인계 문서를 게시, 구현은 별도 Task로 이관 | 해야 할 일 | 30 | S15P31E109-581 | !94, 병합 커밋 75fc105389(문서 중간 반영) | `origin/docs/S15P31E109-194-spring-db-contracts` |
| [S15P31E109-209](https://ssafy.atlassian.net/browse/S15P31E109-209) | 로컬 request-service 구현, 임시 PG에서 14→15 테스트 통과, B2C와 실제 연동, MR !110 | 진행 중 | 6 | S15P31E109-581 | !110, 병합 커밋 f4d1ad71e0(문서 중간 반영) | `origin/feat/S15P31E109-209-request-lifecycle`, `origin/checkpoint/S15P31E109-209-legacy-local-source-20261027`, `origin/checkpoint/S15P31E109-209-local-service-portable-20261027` |
| [S15P31E109-210](https://ssafy.atlassian.net/browse/S15P31E109-210) | 영상 업로드→finalize→제한된 로컬 decode 실행·OPS 측정 연동, MR !112, 의미 분석은 미구현 | 진행 중 | 4 | S15P31E109-581 | !112, 병합 커밋 c14cda0f45(문서 중간 반영) | `origin/feat/S15P31E109-210-local-media` |
| [S15P31E109-214](https://ssafy.atlassian.net/browse/S15P31E109-214) | V3 연구 레지스트리 13개 테이블·API, 집중검증 6/0/0, MR !113, 원래 D2 완료 상태 보고 | 진행 중 | 4 | S15P31E109-581 | !113, 병합 커밋 6df0beaa55(문서 중간 반영) | `origin/feat/S15P31E109-214-research-registry` |
| [S15P31E109-218](https://ssafy.atlassian.net/browse/S15P31E109-218) | 저장소 복구·장애 분류 보강, MR !114, bc6 실패 원인은 미확인, 새 입력 1건 정상 확인 | 진행 중 | 5 | S15P31E109-581 | !114, 병합 커밋 73eb7be863(문서 중간 반영) | `origin/feat/S15P31E109-218-artifact-recovery` |
| [S15P31E109-289](https://ssafy.atlassian.net/browse/S15P31E109-289) | 배포 문서 MR !196 병합(54ce942bd4), 2026-10-29 14:18 서버 배포·health 200·Flyway V1~V7 성공 | 해야 할 일 | 4 | S15P31E109-581 | !196, 54ce942bd4 | `없음/미확인(원격 목록에서 못 찾음)` |
| [S15P31E109-292](https://ssafy.atlassian.net/browse/S15P31E109-292) | 실제 토큰 6가지 확인 통과, MR !200 병합(074363480b), 서버 실토큰 종단 확인 | 해야 할 일 | 3 | S15P31E109-581 | !200, 074363480b | `없음/미확인(원격 목록에서 못 찾음)` |
| [S15P31E109-233](https://ssafy.atlassian.net/browse/S15P31E109-233) | 지표별 품질 비교 INPUT15/GET16, 집중 4/0/0/0, 6쌍 eligible, MR !129 | 진행 중 | 4 | S15P31E109-581 | !129, 병합 커밋 8637f9d5ed(문서 중간 반영) | `origin/feat/S15P31E109-233-metric-comparisons` |
| [S15P31E109-203](https://ssafy.atlassian.net/browse/S15P31E109-203) | reader 구간 축소·11 tests PASS, 동시 교체 근본 해결은 미입증, Draft MR !100 | 진행 중 | 3 | S15P31E109-581 | !100, 병합 커밋 826222f114(문서 중간 반영) | `origin/fix/S15P31E109-203-bounded-state-reads` |

### 조리 영상 수집·Gemini 초안 라벨 — 정리: S15P31E109-579

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-120](https://ssafy.atlassian.net/browse/S15P31E109-120) | 원본 100개·클립 129개·AI 이벤트 7,735개를 미검수 AI 초안으로 생성·검증, 커밋 f334182a8 게시 | 완료 | 74 | S15P31E109-579 | 미확인(데이터 브랜치 커밋 f334182a8, 인계 90e15f32a) | `origin/data/S15P31E109-120-ai-training-checkpoints`, `origin/data/S15P31E109-120-video-handoff` |
| [S15P31E109-559](https://ssafy.atlassian.net/browse/S15P31E109-559) | 클립 30개(!472) 이후 !485로 59개 추가, !487로 100개 완성 병합(댓글은 첫 묶음까지만) | 완료 | 1 | S15P31E109-579 | !472 b9466ae67c, !485 fc510dbfc4, !487 653d0da44c | `없음/미확인(원격 목록에서 못 찾음)` |
| [S15P31E109-117](https://ssafy.atlassian.net/browse/S15P31E109-117) | MPII·YouTube 수집, 합산 100 목표로 변경, 10-21 11:35 슬롯 11/100·사용 가능 1, 이후 댓글 없음 | 진행 중 | 11 | S15P31E109-579 | 없음/미확인 | `없음/미확인` |
| [S15P31E109-119](https://ssafy.atlassian.net/browse/S15P31E109-119) | 한식 재생목록 파생본 생성, 10-21 11:42 합산 슬롯 20/100·사용 가능 2, 이후 댓글 없음 | 진행 중 | 4 | S15P31E109-579 | 없음/미확인 | `없음/미확인` |
| [S15P31E109-22](https://ssafy.atlassian.net/browse/S15P31E109-22) | 28/28편 처리, 관찰문 14,125개·검수용 구간 976개(미검수 AI 초안) | 완료 | 5 | S15P31E109-579 | 없음/미확인 | `없음/미확인` |
| [S15P31E109-176](https://ssafy.atlassian.net/browse/S15P31E109-176) | 영상 129개 25,332,922,523 bytes를 Runpod 볼륨에 업로드, 크기·ETag 검증 완료 | 완료 | 4 | S15P31E109-579 | 없음(도구 미커밋, Git MR 없음) | `없음/미확인` |
| [S15P31E109-179](https://ssafy.atlassian.net/browse/S15P31E109-179) | 원본 100·클립 129·구간 7,735를 master에 병합, f44273ca5f, 7개 테스트 통과 | 완료 | 3 | S15P31E109-579 | f44273ca5f, 7abefe9ad6 | `없음/미확인` |

### 10월 하순 S1 학습·분할점 검출 실험 — 정리: S15P31E109-586

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-108](https://ssafy.atlassian.net/browse/S15P31E109-108) | Teacher 37창으로 학습, 테스트6편 ±1초 F1 baseline .304→stream6 .412, A는 21→17/46 | 진행 중 | 25 | S15P31E109-586 | 원격 커밋 4845dbe7·1de0ae00 (MR 번호 미확인) | `work/S15P31E109-108-20261020`, `work/S15P31E109-108-ai-expanded-benchmark-20261021` |
| [S15P31E109-91](https://ssafy.atlassian.net/browse/S15P31E109-91) | 확장41편 동일2,269장 A1: 큰DINO결합 54.3%, 비학습RBF 38.3%; 3초 재채점 43.2~62.0% | 완료 | 12 | S15P31E109-586 | 915e1be1(-102 게시, master 포함) | 없음(키 검색 기준) |
| [S15P31E109-121](https://ssafy.atlassian.net/browse/S15P31E109-121) | 개발 테스트6편 ±1초 TP29/FP72/FN17 → TP30/FP65/FN16, 새 일반화 입증 아님 | 완료 | 8 | S15P31E109-586 | f1724067e1(-169 게시 커밋, MR 미확인) | 없음(키 검색 기준) |
| [S15P31E109-128](https://ssafy.atlassian.net/browse/S15P31E109-128) | AI50 최종4원본 F1±1초 결합 29.33%, 차분 22.32%; 미검수 AI 참조 일치도 | 완료 | 7 | S15P31E109-586 | f1724067e1(-169 게시 커밋, MR 미확인) | 없음(키 검색 기준) |
| [S15P31E109-134](https://ssafy.atlassian.net/browse/S15P31E109-134) | 개발 테스트4 F1±1초 7채널 주변문맥 46.64% vs GemmaTCN 37.54%; index 등록만 남음 | 진행 중 | 5 | S15P31E109-586 | f1724067e1(-169 게시 커밋, MR 미확인) | 없음(키 검색 기준) |
| [S15P31E109-105](https://ssafy.atlassian.net/browse/S15P31E109-105) | 공통32편 분당4후보 F1±1초 GemmaKTS 45.50% vs 소형결합TCN 36.60%; 가중치 재추론 smoke FAIL | 완료 | 3 | S15P31E109-586 | f1724067e1(-169 게시 커밋, MR 미확인) | 없음(키 검색 기준) |
| [S15P31E109-104](https://ssafy.atlassian.net/browse/S15P31E109-104) | 통합 640행 표 산술 재계산 불일치 0, 451/451 구간 reviewed:true; 수정 파일 없음 | 완료 | 3 | S15P31E109-586 | 없음(읽기 전용 조사; 대상 병합 92aa835a·8f56c35a는 고지혁 님 것) | 없음(키 검색 기준) |
| [S15P31E109-101](https://ssafy.atlassian.net/browse/S15P31E109-101) | 영상당 20장 상한 소형결합 A1 31.4% vs 균일 0%; 정답을 아는 상한 85.4%는 진단용 | 완료 | 3 | S15P31E109-586 | 915e1be1(-102 게시, master 포함) | 없음(키 검색 기준) |
| [S15P31E109-92](https://ssafy.atlassian.net/browse/S15P31E109-92) | 한 장 도식 v3 PNG(첨부31212)·SVG(31213) 첨부, master 게시 | 완료 | 3 | S15P31E109-586 | 915e1be1(-102 게시, master 포함) | 없음(키 검색 기준) |

### Git·Jira 전략·axMap·코드 reader — 정리: S15P31E109-584

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-198](https://ssafy.atlassian.net/browse/S15P31E109-198) | 작업별 Draft MR·PR 양식·한국어 제목 검사 규칙 게시, 종료 구문 오보고를 정정 | 완료 | 31 | S15P31E109-584 | !101, !148(병합 e7bb570a7d) | `docs/S15P31E109-198-operating-strategy` |
| [S15P31E109-195](https://ssafy.atlassian.net/browse/S15P31E109-195) | Task/run/trial/attempt 구분 설계 문서를 master 6fb8d4ed3에 반영, 서버·DB 변경 없음 | 완료 | 7 | S15P31E109-584 | 6fb8d4ed3(master 커밋, MR 미확인) | `없음/미확인` |
| [S15P31E109-207](https://ssafy.atlassian.net/browse/S15P31E109-207) | axMap 메시지함·그래프 구현, 테스트 619 통과, axmap-cli 1.7.0 npm 배포; UI 육안검증 남음 | 해야 할 일 | 15 | S15P31E109-584 | GitHub 별도 저장소 PR #1(f4609cb1), GitLab MR 없음 | 없음(axMap은 별도 저장소) |
| [S15P31E109-241](https://ssafy.atlassian.net/browse/S15P31E109-241) | 35개 Jira 단위 도식과 이전 PC 미게시 파일 19개 ZIP 보존, master c953859b 반영 | 진행 중 | 5 | S15P31E109-584 | !138(병합 c953859b) | `docs/S15P31E109-241-team-sharing`, `checkpoint/S15P31E109-241-pc-preservation-20261027`, `checkpoint/S15P31E109-241-local-merge-attempt` |
| [S15P31E109-205](https://ssafy.atlassian.net/browse/S15P31E109-205) | 폴더 정리 6단계 계획 문서만 게시, 실제 이전·삭제 없음 | 해야 할 일 | 5 | S15P31E109-584 | !103(병합 3e31f8d8) | `docs/S15P31E109-205-workspace-layout` |
| [S15P31E109-237](https://ssafy.atlassian.net/browse/S15P31E109-237) | 여섯 lane 병합 통합 브랜치와 로컬 검증 통과, DB 실복원·서비스 기동은 미수행 | 진행 중 | 4 | S15P31E109-584 | !135, !142(병합 abd521a1) | `feat/S15P31E109-237-pc-integration` |
| [S15P31E109-169](https://ssafy.atlassian.net/browse/S15P31E109-169) | 6,929파일·LFS 2,782개/7.5GB를 origin/master f1724067에 게시, 후속 바이트 보존 커밋 | 완료 | 3 | S15P31E109-584 | f1724067e1, 34e754356(MR 미확인) | `없음/미확인` |
| [S15P31E109-189](https://ssafy.atlassian.net/browse/S15P31E109-189) | 보관 브랜치에 1,153파일 push, 원본 SHA 98/100 확인, 2개 미확인 명시 | 완료 | 3 | S15P31E109-584 | 1405abb610(MR 없음) | `data/S15P31E109-189-workstation-20261023` |
| [S15P31E109-288](https://ssafy.atlassian.net/browse/S15P31E109-288) | 호버 코드 카드·미니 목차·⚠ 확인 지점 39개 적용, 남은 reader 테스트 1개 실패 | 해야 할 일 | 5 | S15P31E109-584 | !195(병합 448cf65407) | 없음 |
| [S15P31E109-234](https://ssafy.atlassian.net/browse/S15P31E109-234) | 탭 시안은 보류하고 심볼 이동·가독성 개선만 !147로 적용, 시안 브랜치 보존 | 진행 중 | 4 | S15P31E109-584 | !147(병합 1c976d8ae7) | `feat/S15P31E109-234-reader-workbench` |

### 로보터블 미팅 발표 자료 — 정리: S15P31E109-582

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-206](https://ssafy.atlassian.net/browse/S15P31E109-206) | 보고서에서 HTML 16장 발표로 전환, 정정·보강 반복, 10/27 master 중간 반영, 리허설 남음 | 진행 중 | 19 | S15P31E109-582 | !102, 92b8963b1b, a0e0d37f77 | `origin/docs/S15P31E109-206-robotable-meeting`, `origin/docs/S15P31E109-206-team-s1-briefing` |
| [S15P31E109-502](https://ssafy.atlassian.net/browse/S15P31E109-502) | 11/9 보고서·발표 가독성 기준 공유와 적용 범위 정정(Draft MR !404) | 해야 할 일 | 2 | S15P31E109-582 | !404, 4fd36e0e9c | `origin/docs/S15P31E109-502-cookingtable-story` |
| [S15P31E109-462](https://ssafy.atlassian.net/browse/S15P31E109-462) | blogdeck 키트·피드백 루프 그림·hide 옵션을 Draft MR !372에 반영, 배포 전 | 해야 할 일 | 3 | S15P31E109-582 | !372, eb91ab0b63 | 없음 |

### B2C Expo 앱·고객 소유 초안 공개 계약 — 정리: S15P31E109-585

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-208](https://ssafy.atlassian.net/browse/S15P31E109-208) | 실제 파일 업로드·처리 결과 로컬 통합 검증, 중간 MR !106, 실기기는 미검증 | 진행 중 | 9 | S15P31E109-585 | !106, 745badfd5a | `origin/feat/S15P31E109-208-b2c-expo` |
| [S15P31E109-217](https://ssafy.atlassian.net/browse/S15P31E109-217) | 계약·CustomerDraftPanel 연결, native35 라벨 35개 실제 공개 일치 확인, MR !115 | 진행 중 | 6 | S15P31E109-585 | !115, 094c242317 | `origin/feat/S15P31E109-217-customer-draft` |
| [S15P31E109-216](https://ssafy.atlassian.net/browse/S15P31E109-216) | 410 재업로드·401 재인증 복구 구현, MR !111, 기존 bc6 서버 실패는 미해결 보존 | 진행 중 | 4 | S15P31E109-585 | !111, ae61ff004d, b2d170a1d2 | `origin/fix/S15P31E109-216-b2c-recovery` |
| [S15P31E109-225](https://ssafy.atlassian.net/browse/S15P31E109-225) | 철회 UI와 실제 aa770 제어 케이스 확인, 단위 63개, MR !125, 인계 문서 보존 | 진행 중 | 4 | S15P31E109-585 | !125, e0a1cc36d4 | `origin/feat/S15P31E109-225-b2c-permission-revoke` |
| [S15P31E109-228](https://ssafy.atlassian.net/browse/S15P31E109-228) | 운영 전용 13개 키 공개 메타데이터 조회, 격리 테스트 3개 통과, MR !123 | 진행 중 | 3 | S15P31E109-585 | !123, 73c2654347, ff49ede508 | `origin/feat/S15P31E109-228-ops-publication-metadata` |
| [S15P31E109-221](https://ssafy.atlassian.net/browse/S15P31E109-221) | 동의 후 연구 초안 1회 게시 실제 통과(11,585 bytes), MR !118, 사람 검수 없음 | 진행 중 | 3 | S15P31E109-585 | !118, ee0afd7ce6, f18e41783f | `origin/feat/S15P31E109-221-customer-draft` |
| [S15P31E109-223](https://ssafy.atlassian.net/browse/S15P31E109-223) | 미래 공개만 철회하는 API, 격리 테스트 4개 통과, MR !121 | 진행 중 | 3 | S15P31E109-585 | !121, e7d1c28df6, ab7779adc6 | `origin/feat/S15P31E109-223-grant-revocation` |
| [S15P31E109-229](https://ssafy.atlassian.net/browse/S15P31E109-229) | 공개 health의 last_request_id 노출 재현·수정(fixture 주입), MR !127 | 진행 중 | 3 | S15P31E109-585 | !127, cd6d35eea7, ba50ac1927 | `origin/fix/S15P31E109-229-public-worker-identity` |
| [S15P31E109-226](https://ssafy.atlassian.net/browse/S15P31E109-226) | 비교 가능 플래그 불일치 재현·수정(테스트 2개 통과), MR !122, 한국어 설명 MR !145 | 완료 | 4 | S15P31E109-585 | !122, !145, bd500d466e, 4f91bf3898, e5fd799f24 | `origin/fix/S15P31E109-226-research-eligibility` |

### 11월 요리 기록 앱·백엔드·대시보드 — 정리: S15P31E109-587

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-566](https://ssafy.atlassian.net/browse/S15P31E109-566) | 폴드 비율 모사 QA와 결함 11항목 수정·재검증, 실기기·운영 검증은 미실행 | 진행 중 | 11 | S15P31E109-587 | !476 | `qa/S15P31E109-566-fold` |
| [S15P31E109-574](https://ssafy.atlassian.net/browse/S15P31E109-574) | 검수·수정 UI와 에뮬레이터 키보드 수정 확인, 시험 APK 빌드, 실기기·최신 ARM64 재빌드 미완 | 진행 중 | 7 | S15P31E109-587 | !494 | `feat/S15P31E109-573-review-ir-qa (573과 공유, 전용 브랜치는 미확인)` |
| [S15P31E109-573](https://ssafy.atlassian.net/browse/S15P31E109-573) | 격리 회귀 236시험 실패 0, 합성 검수·계정 각 100/100, 운영은 V20 그대로 미배포 | 진행 중 | 8 | S15P31E109-587 | !494 | `feat/S15P31E109-573-review-ir-qa` |
| [S15P31E109-567](https://ssafy.atlassian.net/browse/S15P31E109-567) | 관리자 리워드 API·가상 지급·응답 유실 복구를 격리 DB에서 확인, 실지급·운영 미검증 | 진행 중 | 8 | S15P31E109-587 | !477 | `feat/S15P31E109-567-reward-faults` |
| [S15P31E109-569](https://ssafy.atlassian.net/browse/S15P31E109-569) | 기능 조사·QA 계획·코드 읽기 자료를 Draft MR로 공유, 최신성 확인 남음 | 진행 중 | 3 | S15P31E109-587 | !475 | `docs/S15P31E109-569-app-inventory` |
| [S15P31E109-570](https://ssafy.atlassian.net/browse/S15P31E109-570) | 자체 로그인 구현과 PG16 통합 시험, 기본 비활성 로컬 시험 전용, 이메일 확인·복구 미구현 | 진행 중 | 4 | S15P31E109-587 | !482 | `feat/S15P31E109-570-direct-auth` |
| [S15P31E109-568](https://ssafy.atlassian.net/browse/S15P31E109-568) | 운영·리워드 검수 화면과 가상 지급 격리 확인, 자동 검사 10개 통과, 운영 배포 미완 | 진행 중 | 3 | S15P31E109-587 | !478 | `feat/S15P31E109-568-admin-operations` |
| [S15P31E109-575](https://ssafy.atlassian.net/browse/S15P31E109-575) | 23:49 생성, 본문상 573 브랜치 7f2d1735ef를 기준으로 고정하고 worktree 생성 중, 새 시험 없음 | 해야 할 일 | 0 | S15P31E109-587 | 없음/미확인 | 없음 |
| [S15P31E109-576](https://ssafy.atlassian.net/browse/S15P31E109-576) | 23:51 생성, 키보드 가림 수정 전후 기존 증거를 사례 QA-NATIVE-001로 이관 중 | 해야 할 일 | 0 | S15P31E109-587 | 없음/미확인 | 없음 |
| [S15P31E109-539](https://ssafy.atlassian.net/browse/S15P31E109-539) | 결과물 피드백 서버·앱 구현, MR !489로 master 병합(c7d04e873b), 서버 배포는 아직 | 해야 할 일 | 2 | S15P31E109-587 | !437(Draft), !489 병합 c7d04e873b | `feat/S15P31E109-539-content-feedback`, `feat/S15P31E109-539-feedback-trail` |
| [S15P31E109-537](https://ssafy.atlassian.net/browse/S15P31E109-537) | QA 실패 3건 수정, 오류 리포트 MR !434·!435 병합과 서버 배포(11/10) | 해야 할 일 | 3 | S15P31E109-587 | !434 병합 8b1933b7e1, !435 병합 74e71894f8 | 없음(원격 목록 기준) |
| [S15P31E109-536](https://ssafy.atlassian.net/browse/S15P31E109-536) | 피드백 화면·요약 내보내기 구현, 개선 흐름 10단계 중 동작 2·코드만 5·없음 3 점검 | 해야 할 일 | 1 | S15P31E109-587 | !431 병합 f51dd5fd19 | `feat/S15P31E109-536-user-feedback` |
| [S15P31E109-535](https://ssafy.atlassian.net/browse/S15P31E109-535) | 방법론 한 글로 통합, 라벨링 현황 배정 31건 중 CSV 제출 17건, MR !429·!446 병합 | 진행 중 | 4 | S15P31E109-587 | !429 병합 9a45a7d6a3, !446 병합 53d29c1df3 | 없음(원격 목록 기준) |
| [S15P31E109-409](https://ssafy.atlassian.net/browse/S15P31E109-409) | 판독 선택은 손 작업 장면 +0.091, 분명히 보여 줌은 차이 0 포함, 앱 keyTime 변경 보류 | 해야 할 일 | 3 | S15P31E109-587 | !348 병합 6c011bb795 | 없음(원격 목록 기준) |
| [S15P31E109-410](https://ssafy.atlassian.net/browse/S15P31E109-410) | AUROC 0.745로 기준 0.85 미달, 보조 신호 수준, 진미리 전체 영상 시험 0.977은 별도(-469) | 해야 할 일 | 4 | S15P31E109-587 | !349 병합 994e181083 | 없음(원격 목록 기준) |
| [S15P31E109-417](https://ssafy.atlassian.net/browse/S15P31E109-417) | 판독 단계 숏폼이 31승 7패 12무, +0.48로 우세, 앱 교체는 팀 결정 대기 | 해야 할 일 | 3 | S15P31E109-587 | !357 병합 2352e7bdc9 | 없음(원격 목록 기준) |
| [S15P31E109-372](https://ssafy.atlassian.net/browse/S15P31E109-372) | 진미리가 11/2 시안 결정, 반영은 -378·MR !295, 시안 정리(MR !289 닫기) 여부 미확인 | 해야 할 일 | 4 | S15P31E109-587 | !289, !295(-378 반영) | `docs/S15P31E109-372-recipick-design-choice` |
| [S15P31E109-517](https://ssafy.atlassian.net/browse/S15P31E109-517) | Runpod 비용·선점·커밋 개요와 모델 개선 화면을 서버 /admin/에 배포, MR·읽기 자료 미작성 | 해야 할 일 | 5 | S15P31E109-587 | 미확인 | `feat/S15P31E109-517-admin-overview` |
| [S15P31E109-245](https://ssafy.atlassian.net/browse/S15P31E109-245) | 디자인 시스템·움직이는 도식 적용, 기존 MR !154 병합(10/30), 이후 M3 대시보드 !252도 병합 | 진행 중 | 3 | S15P31E109-587 | !154 병합 4e2f5d15c9, !252 병합 878988ab8f | 없음(원격 목록 기준) |

### 소형 VLM(2B 등) 판독 실험 — 정리: S15P31E109-588

| Jira 키 | 한 줄 요약 | 상태 | 댓글 | 정리 Task | 대표 MR | 관련 브랜치 |
|---|---|---|---|---|---|---|
| [S15P31E109-435](https://ssafy.atlassian.net/browse/S15P31E109-435) | 2B 형식 실패 2.1%, 0.8B 41.6%, vLLM 약 48배, 양자화 일치는 잡음 바닥보다 낮음 | 해야 할 일 | 8 | S15P31E109-588 | 미확인 | `exp/S15P31E109-435-vlm-diag` |
| [S15P31E109-501](https://ssafy.atlassian.net/browse/S15P31E109-501) | 8갈래 모두 잠금 35편 0.598~0.602로 잡음 안, 2B 개선 사이클 중단 제안 | 해야 할 일 | 6 | S15P31E109-588 | !398 병합 647c998d88 | 없음(원격 목록 기준) |
| [S15P31E109-497](https://ssafy.atlassian.net/browse/S15P31E109-497) | S4 전용 학습 v4~v6, 레시피 초안 가치 판단 정정, 운영 채택·병합 없음 | 진행 중 | 6 | S15P31E109-588 | !394 병합 43a30a6bb2 | `exp/S15P31E109-497-s4-train` |
| [S15P31E109-498](https://ssafy.atlassian.net/browse/S15P31E109-498) | 관측 보존은 올랐으나 F1±5 하락으로 새 가중치 미채택, 보존층 후보 구현 | 진행 중 | 3 | S15P31E109-588 | !395 병합 ad8f11f492 | 없음(원격 목록 기준) |
| [S15P31E109-494](https://ssafy.atlassian.net/browse/S15P31E109-494) | 관문 6개 통과·T2 부분, 소형 LoRA 증류 dev 0.468→0.683(Luna 참조 기준) | 해야 할 일 | 3 | S15P31E109-588 | !390 병합 00d5e285a8 | `exp/S15P31E109-494-runpod-report` |
| [S15P31E109-483](https://ssafy.atlassian.net/browse/S15P31E109-483) | 2B 서버만 약 9초·F1 0.160 대 현재 경로 121초·0.299, 겹쳐 읽기는 근거 약함 | 해야 할 일 | 4 | S15P31E109-588 | 미확인 | 없음(원격 목록 기준) |
| [S15P31E109-427](https://ssafy.atlassian.net/browse/S15P31E109-427) | 계획서 v2 HTML·Draft MR !364 공유, 실행 Task 5개 분해, 팀 결정 값 3개 미정 | 해야 할 일 | 5 | S15P31E109-588 | !364 병합 8833dfc7a2 | `docs/S15P31E109-427-vlm-plan` |
| [S15P31E109-499](https://ssafy.atlassian.net/browse/S15P31E109-499) | 댓글 없음, 병합 커밋 메시지상 S3 판독기 비교·2B 학습 9사이클(!396), 결과 수치 미확인 | 해야 할 일 | 0 | S15P31E109-588 | !396 병합 5685a30bd3 | 없음(원격 목록 기준) |
| [S15P31E109-500](https://ssafy.atlassian.net/browse/S15P31E109-500) | 640px·FP8·요리 판별 모두 지금 구성 유지, 동시 16편까지 실패 0 | 해야 할 일 | 3 | S15P31E109-588 | !397 병합 c6cacd7753 | 없음(원격 목록 기준) |
| [S15P31E109-503](https://ssafy.atlassian.net/browse/S15P31E109-503) | Breakfast 확인용 60편 +0.021(하한 미달)로 판단 불가, 트랙 종료 제안 | 해야 할 일 | 6 | S15P31E109-588 | !400 병합 7553fbdd52 | 없음(원격 목록 기준) |
| [S15P31E109-504](https://ssafy.atlassian.net/browse/S15P31E109-504) | EG2 추가 +0.0017 판단 불가, 경계 수 규칙 +0.0337이나 구간 이름 일치율 하락 | 해야 할 일 | 6 | S15P31E109-588 | !401 병합 e5c4c3f834 | `exp/S15P31E109-504-eg2-luna` |
| [S15P31E109-506](https://ssafy.atlassian.net/browse/S15P31E109-506) | 고정 시간표 조기 통과 10% 이하 규칙 없음, 화면 판단 소형 모델은 시간표 못 이김 | 해야 할 일 | 3 | S15P31E109-588 | !408 병합 04187b78ab | `exp/S15P31E109-506-step-pass-baseline` |
| [S15P31E109-479](https://ssafy.atlassian.net/browse/S15P31E109-479) | 검증 풀 15편 판독과 교정 카드 40장 준비, 사람 판정·검증 140쌍 남음 | 해야 할 일 | 2 | S15P31E109-588 | 미확인 | 없음(원격 목록 기준) |
| [S15P31E109-272](https://ssafy.atlassian.net/browse/S15P31E109-272) | S1 영상 1분당 약 2.9~3.4초, 서버 디코딩 4.27초/분, 동시 처리 N=2에서 포화 | 해야 할 일 | 5 | S15P31E109-588 | !187 병합 4c3abb5673 | 없음(원격 목록 기준) |
| [S15P31E109-182](https://ssafy.atlassian.net/browse/S15P31E109-182) | Flora 9B 1fps 구간 분할 실행·최적화 9.54% 단축, 예산으로 Pod 정지, 정확도 주장 없음 | 진행 중 | 11 | S15P31E109-588 | 미확인 | `없음/미확인` |

## 아직 정리하지 않은 긴 작업

기준: 댓글이 3개 이상인 장효준 담당·보고 작업. 이번 조회(201건)에서는 해당 작업이 모두 위 정리 Task 12개 중 하나에 포함되어, 남은 작업이 없다. 댓글이 1~2개인 작업은 길지 않아 정리하지 않았다. 이후 댓글이 길어진 작업이 생기면 이 표에 키와 댓글 수를 적는다.

| Jira 키 | 댓글 수 | 상태 | 제목 |
|---|---|---|---|
| (없음) | - | - | - |

## 한계

- 정리 Task 본문은 원문 댓글을 읽고 쓴 요약이다. 수치는 원 댓글에서 가져왔고 독립 재현하지 않았다. 댓글끼리 어긋난 값은 각 정리 Task에 "어긋남"으로 표시했다.
- 표의 요약 한 줄과 MR·브랜치 칸은 정리 Task 작성 때 모은 값이며, GitLab에서 MR 상태를 직접 조회해 검증한 것은 아니다.
