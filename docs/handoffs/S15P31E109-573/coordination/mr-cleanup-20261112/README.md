# MR 정리와 병합 인수 기록

## 현재 인수 상태 (2026-11-12 12:30 KST 확인)

!512·!513·!475는 각각 master에 병합했고, !500은 대상에 이미 보존된 QA 인수 내용과 대조한 뒤 병합 없이 닫았다. 네 MR의 source 브랜치는 유지했으며 관련 Jira를 자동 완료하지 않았다. 운영 배포와 데이터베이스 변경은 이 정리에서 실행하지 않았다.

남은 열린 MR은 !518·!494·!482·!478·!477·!476·!461·!437·!436의 9건이다. 각 대상과 당시 충돌·의존성·미완료 범위는 아래 정리표를 따른다. !494는 V37 구현 중이며 전체 병합을 보류한다. 이 목록과 SHA는 관측 시점의 기록이므로 후속 변경 여부를 다시 확인해야 한다.

## 12:09 KST 당시 !512 병합 기록

2026-11-12 12:09 KST, 사용자 명시 병합 지시 및 조율 담당자의 !512 지정에 따라 수행했다. 운영 배포는 실행하지 않았다.

## !512 결과

- [업로드 조회 범위와 수집 시각 표시를 바로잡는다](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/512): source `5639cf8247782fad0ed91de35f8d589908adbca7` → master, merge commit `5f48811373b197d3178a6b5144ed94e097d86f2e`. 원격 state `merged`, master가 merge commit을 포함하며 원격 source 브랜치는 유지된다.
- MR 제목과 병합 커밋 제목에 한국어 제목 검사를 실행했다. 기존 본문에서 실제 master 대상을 572 브랜치로 잘못 적은 한 문장만 정정하고 검증 근거와 미배포·미검증 사항은 유지했다. Draft 해제 후 본문·source SHA·closing 지시와 `closes_issues=[]`를 재조회했다. GitLab merge API에는 source SHA와 source branch 삭제 false를 전달했다.
- 사전 조회 master `2884d90537f39291a1293492b70f9637908fec5c`에서 merge-tree 무충돌을 확인했다. 그 직후 다른 작업이 master를 `ba2d3b5d9e9d776580ea661751a325d487aae795`로 갱신해 실제 merge 1부모가 됐다. 두 SHA 사이 원격 compare는 `docs/handoffs/S15P31E109-682/README.md` 한 파일뿐이었으며 !512 대상과 겹치지 않았다. GitLab merge API의 SHA 인자는 source를 고정하고 target을 고정하지 못한다. 실제 merge 2부모는 승인된 source이며 1부모 대비 변경은 예상 11파일이다.
- Jira S15P31E109-640·641은 병합 후 모두 ‘해야 할 일’, 자동 종료 없음. 최신 댓글 325363·325362에는 격리 PostgreSQL·Edge 재시험 근거가 있다. 이번 병합 과정에서 시험을 재실행하지 않았으며 운영 데이터·실제 파일 바이트·운영 인증·기기 검증은 하지 않았다. 수집기와 화면을 함께 운영 전환해야 한다.

## CI 및 나머지 순서

GitLab 프로젝트 master 기본 `.gitlab-ci.yml`은 404, 설정상 별도 CI 경로 없음. 프로젝트 hooks·schedules·triggers·deployments 조회는 빈 배열이었다. 열린 MR 13개 소스 diff에 새 CI 구성이나 배포 실행 스크립트는 없었다(!513·!494의 인증 서비스 예시 env는 존재). !494의 과거 pipeline은 skipped, 다른 MR pipeline 목록은 비어 있었다. 이 관측은 시험 통과를 뜻하지 않고 외부 감시 시스템의 존재를 판정하지 않는다.

병합 전 확인한 의존 관계: !500과 !518은 !494의 소스 브랜치를 대상으로 한다. !477 백엔드 후 !478 관리자 UI가 필요하다. !482와 !494는 인증 관련 소스가 겹쳐 통합 판단이 필요하다. !513은 이미 운영에 반영된 서버 변경을 기록하지만 !494와 ReviewApi 등에서 중복·충돌하므로 순서를 조율한다. !436은 옛 학습 환류 화면 설명이 현재 사용자 지시 및 !518과 의미상 충돌할 수 있다. !461은 master가 아니라 발표 덱 브랜치 대상이다. !476·!437은 이전 master 기준 충돌이 있었다. !494·!500은 작업 진행 중이고 head/대상이 갱신 중이므로 최신 SHA로 재검사해야 한다.

12:09 KST 당시에는 !512 외에 병합하지 않은 상태였다. 이후 !513·!475 병합과 !500 정리는 아래에 기록한다.

## !513 선병합 후보 재평가 (병합 전 시점)

원격 source `a72d5ff95219f6dfc0172ea03400fd3c0e79d78f`, master `5f48811373b197d3178a6b5144ed94e097d86f2e`, Draft, 파이프라인 없음, closing 이슈 0. 예상 merge-tree `4935b36508cf6bad84acfa7b1a559629d1f9f197`는 무충돌이며 `services/app-service`와 `services/auth-service` 전체가 운영 후보 `e298db0241`과 일치한다. `e298db0241`과 인수 시점 `92ca64635f`의 두 서비스 차이도 없다. !513 head는 e298 이후 운영 기록 문서 한 개만 추가했고, 이 문서와 통합 작업의 운영 인수 문서는 줄바꿈 정규화 뒤 SHA-256 `4eb6a560171d6140adc5defa86e60df1b32b313c4ae9981241e44ce3ec0f926f`로 동일하다. 08:45 `morning-report/status.json` 및 운영 전환 기록은 app V33/auth V5, 실제 로그인·운영 검수 미검증과 이메일 비활성을 명시한다.

V26 `record_tombstone`은 e298, !513, 92ca, 현 master, !494 모두 SHA-256 `6bd8afc61c66e20acd25e873cbcf8c02e972f0c6511fc55c5a84b8e56175bc98`로 동일하다. !513은 app V27~V33과 auth V4~V5를 추가하며 V26 교체나 Flyway 이력 수정이 없다. 실제 운영 반영 후속인 V34~V36은 !494에만 있다. 예상 merge-tree와 운영 당시 소스 비교는 코드 보존 확인이며 현재 운영 프로세스나 데이터를 새로 조회한 결과가 아니다.

!513을 master에 먼저 반영하면 !494의 공통 조상이 달라져 add/add 충돌은 재평가해야 한다. 기존 head 간 merge-tree에서 네 충돌 파일은 `ReviewApi.java`, `ReviewExportApi.java`, `ReviewEventIntegrityIntegrationTest.java`, `ReviewIntegrationTest.java`였다. !494 후속은 V34 revision 부모·전후 변경·동작 검증·소유자 조회와 안전한 export, V35 결과별 불만 및 재요청 연결·중복 결과 방지, 이를 검증하는 교차 세션 거부·멱등·체인·집계 테스트다. 운영 V26~V33 원본을 보존하면서 이 후속 기능과 테스트, V34~V36을 모두 유지해야 한다. 앱 `me.tsx` 충돌도 별개로 남아 있다. 병합을 실행하거나 운영을 재배포하지 않았다.

## !513과 !475 순차 병합 (12:20~12:22 KST)

사용자의 명시 승인과 조율 지시에 따라 !513을 운영 반영 소스의 Git 이력 보존으로 병합했다. source `a72d5ff95219f6dfc0172ea03400fd3c0e79d78f`, 1부모 `5f48811373b197d3178a6b5144ed94e097d86f2e`, merge `adde74651d5231c58344e3f038e3a383d050ac86`. MR·병합 제목 한국어 검사, Draft 해제 뒤 원격 본문·source·target·closing 이슈 0 및 무충돌을 재확인했다. 본문에 e298/92ca 서비스 바이트 동일성, V26 hash, 운영 복원 근거와 !494 후속 통합 원칙을 추가했다. 원격 source 브랜치 유지, Jira 573은 진행 중, 추가 배포·DB 작업 없음.

이어 !475를 2026-11-11 당시 조사·QA계획의 역사적 보존으로 병합했다. source `18985b02aa836a1a74802b94a0c4e1fb9c3a91c0`, 1부모 `adde74651d5231c58344e3f038e3a383d050ac86`, merge/master `9e39f46f7b786a756048af64219e28d5aa13dc92`. 최신 master에 대한 merge-tree는 무충돌, MR·병합 제목 한국어 검사와 원격 본문·closing 이슈 0을 확인했다. 실기기·운영 최신성·후속 QA는 미검증으로 유지했고 Jira 569는 진행 중, 원격 source 브랜치도 유지했다. 두 병합의 원격 state는 merged이고 master 포함을 확인했다. 두 MR의 과거 시험을 이번에 다시 실행하지 않았다.

## !500 중복 인수 정리 (12:27 KST)

source `ef97bddc45d32d56d7ba012566ad32092572e8e7`, !494 대상 `73112a82db2d82f5fbced0682c7e2def28f5ac53`의 변경 62파일을 닫기 직전 재확인했다(`mr500-files.json`, `mr500-recheck.json`). 55개는 blob 동일, 6개 사례 문서는 source 전체가 대상의 접두부이며 후속 회차가 추가됐다. `docs/qa/index.md`는 네 사례 ID의 근거 설명을 후속 재시험으로 갱신했고 누락 파일은 없다. 첫 재검사 스크립트는 Windows 기본 cp949 디코딩 오류로 중단됐고 UTF-8을 명시해 다시 통과했다.

후속 내용은 CONSENT의 모집 방식 전환과 미완료, INTEGRITY의 V34/V35 회차, REVIEW의 앱 큐 HTTP, REVIEW-UI의 편집 QA, VIEWPORT의 360px 합성 화면, VOICE의 중단·미검증이다. 통합 후속을 보존하도록 MR 본문과 한국어 댓글 3053283을 업데이트하고 이 MR은 **병합 없이 closed** 처리했다. 원격 `merged_at=null`, source branch/head 보존, 대상 SHA 동일, Jira 575는 해야 할 일로 확인했다. QA 전체 완료나 운영 반영을 뜻하지 않는다.

## 남은 MR 정리표 (12:30 KST 관측)

기준 master `9e39f46f7b786a756048af64219e28d5aa13dc92`, !494 source `73112a82db2d82f5fbced0682c7e2def28f5ac53`. 충돌은 Git merge-tree의 해당 SHA 기준이며 이후 갱신 시 달라질 수 있다. 모든 항목은 당시 Draft이고 아래 이유는 임의의 신규 리뷰 gate가 아니다.

| MR | 대상과 현재 검토 | 남은 범위·순서 |
| --- | --- | --- |
| !494 | master, `me.tsx` 및 ReviewApi·ReviewExportApi·두 테스트 충돌 | V37 구현 중. !513의 운영 V26~33과 후속 V34~36 기능을 모두 보존하여 통합 후 검증. 현재 전체 병합 보류. |
| !518 | !494 source 대상, 기계적 충돌 없음 | 리워드 IR 집계·사람 평가 분리; source 변경 9파일 중 8개가 대상에 없고 1개가 다름. 중복으로 닫을 수 없음. V37 작업과 분모·범위를 맞춘 뒤 통합. |
| !482 | master, auth `pom.xml`·`AuthServiceIntegrationTest.java` 충돌 | 기존 이메일 인증과 격리 local-direct-auth 경로를 대조해야 한다. source 13파일 중 V4만 blob 동일, 6개 부재·6개 다름. 중복이 아님(`mr482-files.json`). 6개 커밋의 patch-id도 master에 완전 일치하지 않음. |
| !477 | master, 충돌 없음 | 관리자 리워드 백엔드·mock 지급. !478의 선행 기능이며 실제 관리자 인증·지급사와 운영 부하 미검증. source 10파일 중 9개가 master에 없고 1개는 다름. |
| !478 | master, 관리자 `index.html` 충돌 | !477 API 의존, 자체 로그인 JWT 통합·실기기·운영 배포 미검증. source 21파일 중 20개 부재·1개 다름. |
| !476 | master, `package.json`, `me.tsx`, `state.tsx` 충돌 | 폴드 QA 및 !482 기반 통합 시험; 실제 기기·운영 인증 미검증. 대량 증거와 현재 앱 코드의 관계를 보존하며 통합해야 한다. |
| !461 | 발표 덱 브랜치 `52ccb98fc1523d1a60c74564a66b2cfb48810be2` 대상, 충돌 없음 | 발표 PC에서 실제 음량·표정·속도 검증이 남은 오프닝 초안. master 병합 대상으로 임의 변경하지 않는다. |
| !437 | master, package·ContentFeedbackApi·통합시험·읽기자료 충돌 | 실제 기기·웹 화면 미검증과 기존 데이터베이스 V17 호환 확인 필요. source 11파일 중 4개만 동일·1개 부재·6개 다름. |
| !436 | master, 기계적 충돌 없음 | 결과물 피드백 화면과 내보내기. 과거 학습 환류 및 배포 시점 표현이 현재 사용자 지시와 !518의 화면 범위에 부합하는지 검토 필요. 5파일 모두 master와 다름. |

!482·!477·!478·!476·!437·!436 등은 일부 유사 기능만으로 중복 처리하지 않았다. 재현·운영 미검증은 사실 그대로 남기되 병합 허용 여부는 각 변경 범위와 의존성을 기준으로 조율한다. !512·!513·!475는 merged, !500은 closed이고 merged가 아니다.
