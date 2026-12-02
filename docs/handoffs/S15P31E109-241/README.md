# 어제 작업을 팀원에게 중간 공유하기

모델 연구, 고객 앱, 운영 화면, 서비스와 인계 자료를 **Jira 35개 단위의 그림·목적·현재 범위·남은 일**로 정리했습니다. 팀원이 현재까지의 코드를 볼 수 있도록 master에 중간 반영하는 작업입니다. 각 Jira의 완료 조건은 남아 있으며 완료 전이를 요청하지 않습니다.

관련 작업: [S15P31E109-241](https://ssafy.atlassian.net/browse/S15P31E109-241).

![문맥 유지 분할 연구의 목적과 현재 진행 범위](tasks/S15P31E109-193/scope.png)

위 그림은 현재 범위를 설명한 도식입니다. 실제 화면과 설명 도식은 각 작업의 캡션에서 구분합니다. 그림에는 Pretendard를 사용했습니다.

## 이번에 팀원이 볼 수 있는 것

- **모델 연구:** AI100 고정 기준선 자료와 개인 사람 라벨 개발 영상의 문맥 유지 분할 연구를 구분해 보존했습니다. 두 개발 영상의 기존 경계 F1 개선과, 후속 볶음밥205초 한 편의205개 이미지 중96개 응답 연결 검사 후 중단 상태를 설명합니다.
- **고객 앱:** 실제 영상 입력·본인 요청 상태·처리 결과·미검수 AI 초안·공개 권한 철회 안내를 공유합니다.
- **서비스와 운영 화면:** 요청·실행 시도·결과 파일·연구 기록을 보존하는 API와 읽기 전용 관측 화면을 공유합니다.
- **코드 MR 도우미와 인계:** 관련 코드와 변경 이유를 따라 읽는 화면, 이전 PC의 코드·DB·필수 파일 복구 안내를 공유합니다.
- **문서·실험 작업:** 계약 준비, 현황판 파일 읽기 보완, 작업 폴더 조사, 미팅 자료와 PR 작성 기준도 해당 Jira 단위로 연결합니다.

이 자료를 올린 것으로 모델 평가 전체·사람의 내용 검수·운영 인증·배포·새 PC DB 복원이 완료된 것은 아닙니다. 새 모델 호출·기존 처리 작업 재실행은 하지 않았습니다.

## 먼저 볼 만한 실제 화면과 연구 결과

![앞선 개발 영상 두 편의 경계 F1](tasks/S15P31E109-193/boundary-f1.png)

이전 PC의 저장 결과를 다시 그린 그래프입니다. 1초마다 앞선 조리 상황을 이어 보며 만든 라벨의 변화 시각을 분할점으로 사용했습니다. 사람 분할점과 ±3초 이내의 일대일 일치도를 비교한 결과이며, 행동 설명의 의미 정확도나 다른 영상 전체의 성능을 뜻하지 않습니다.

![보존된 실제 운영 차트 화면](../../../tools/admin_dashboard/handoff/20261027/screenshots/chart-235/desktop-chart-1440.png)

이전 PC의 실제 화면입니다. 새 PC의 현재 서비스 연결 증거는 아닙니다. 고객 앱의 실제 미검수 AI 초안·권한 철회 화면, 코드 MR 도우미의 실제 화면도 해당 작업 문서에 포함했습니다.

## Jira별 목적·현재 범위·남은 일

각 링크의 문서는 MR 본문으로도 제출하는 원문입니다. 각 작업에 설명 그림을 넣었고 관련된 실제 화면이 보존된 경우 캡션과 함께 연결했습니다.

| Jira / 기존 MR | 하려던 일 | 현재 범위·남은 일·그림 |
| --- | --- | --- |
| [S15P31E109-193](https://ssafy.atlassian.net/browse/S15P31E109-193) / [!109](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/109) | 실제 조리 단계와 짧은 사건을 반영한 분할점 찾기 | [작업 README](tasks/S15P31E109-193/README.md) |
| [S15P31E109-194](https://ssafy.atlassian.net/browse/S15P31E109-194) / [!94](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/94) | Spring 서비스가 받을 데이터와 인계 순서를 합의 | [작업 README](tasks/S15P31E109-194/README.md) |
| [S15P31E109-198](https://ssafy.atlassian.net/browse/S15P31E109-198) / [!101](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/101) | 여러 작업의 책임·근거·공유 경로를 한곳에서 연결 | [작업 README](tasks/S15P31E109-198/README.md) |
| [S15P31E109-200](https://ssafy.atlassian.net/browse/S15P31E109-200) / [!96](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/96) | AI100 기준선을 고정하고 개선 실험의 조건을 비교 | [작업 README](tasks/S15P31E109-200/README.md) |
| [S15P31E109-203](https://ssafy.atlassian.net/browse/S15P31E109-203) / [!100](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/100) | 현황판 읽기와 Windows 상태 파일 저장의 경합을 줄이기 | [작업 README](tasks/S15P31E109-203/README.md) |
| [S15P31E109-205](https://ssafy.atlassian.net/browse/S15P31E109-205) / [!103](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/103) | 작업 폴더의 역할과 정리 순서를 팀원이 이해하게 하기 | [작업 README](tasks/S15P31E109-205/README.md) |
| [S15P31E109-206](https://ssafy.atlassian.net/browse/S15P31E109-206) / [!102](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/102) | 미팅에서 S1 분해와 의미 라벨 연구 현황을 설명 | [작업 README](tasks/S15P31E109-206/README.md) |
| [S15P31E109-208](https://ssafy.atlassian.net/browse/S15P31E109-208) / [!106](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/106) | 고객이 영상을 넣고 자기 요청 결과를 확인하게 하기 | [작업 README](tasks/S15P31E109-208/README.md) |
| [S15P31E109-209](https://ssafy.atlassian.net/browse/S15P31E109-209) / [!110](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/110) | 영상 요청·실행 시도·결과를 일관되게 저장 | [작업 README](tasks/S15P31E109-209/README.md) |
| [S15P31E109-210](https://ssafy.atlassian.net/browse/S15P31E109-210) / [!112](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/112) | 실제 영상 입력을 제한된 로컬 처리까지 연결 | [작업 README](tasks/S15P31E109-210/README.md) |
| [S15P31E109-211](https://ssafy.atlassian.net/browse/S15P31E109-211) / [!105](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/105) | 운영자가 로컬 영상 처리의 실제 상태를 읽게 하기 | [작업 README](tasks/S15P31E109-211/README.md) |
| [S15P31E109-213](https://ssafy.atlassian.net/browse/S15P31E109-213) / [!108](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/108) | 연구 화면에서 무엇을 비교할 수 있는지 설명 | [작업 README](tasks/S15P31E109-213/README.md) |
| [S15P31E109-214](https://ssafy.atlassian.net/browse/S15P31E109-214) / [!113](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/113) | 연구 실행과 비교 근거를 DB·API로 보존 | [작업 README](tasks/S15P31E109-214/README.md) |
| [S15P31E109-215](https://ssafy.atlassian.net/browse/S15P31E109-215) / [!107](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/107) | 코드 MR 도우미에서 파일과 흐름을 편집기처럼 읽기 | [작업 README](tasks/S15P31E109-215/README.md) |
| [S15P31E109-216](https://ssafy.atlassian.net/browse/S15P31E109-216) / [!111](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/111) | 만료·인증 오류에서도 고객이 안전하게 복구 | [작업 README](tasks/S15P31E109-216/README.md) |
| [S15P31E109-217](https://ssafy.atlassian.net/browse/S15P31E109-217) / [!115](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/115) | 고객의 처리 결과와 AI 관찰 초안을 따로 조회 | [작업 README](tasks/S15P31E109-217/README.md) |
| [S15P31E109-218](https://ssafy.atlassian.net/browse/S15P31E109-218) / [!114](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/114) | 파일 저장·게시 장애를 안전하게 관측하고 복구 | [작업 README](tasks/S15P31E109-218/README.md) |
| [S15P31E109-219](https://ssafy.atlassian.net/browse/S15P31E109-219) / [!140](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/140) | 연구 PR을 읽는 사람이 코드와 측정 근거를 찾게 하기 | [작업 README](tasks/S15P31E109-219/README.md) |
| [S15P31E109-220](https://ssafy.atlassian.net/browse/S15P31E109-220) / [!117](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/117) | 저장소 문제와 작업 실패를 운영 화면에서 구분 | [작업 README](tasks/S15P31E109-220/README.md) |
| [S15P31E109-221](https://ssafy.atlassian.net/browse/S15P31E109-221) / [!118](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/118) | 동의를 받은 고객에게만 본인 AI 초안을 게시 | [작업 README](tasks/S15P31E109-221/README.md) |
| [S15P31E109-222](https://ssafy.atlassian.net/browse/S15P31E109-222) / [!119](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/119) | 과거 라벨과 10분 환산시간의 의미를 정확히 표시 | [작업 README](tasks/S15P31E109-222/README.md) |
| [S15P31E109-223](https://ssafy.atlassian.net/browse/S15P31E109-223) / [!121](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/121) | 고객이 앞으로의 AI 초안 공개 권한을 철회 | [작업 README](tasks/S15P31E109-223/README.md) |
| [S15P31E109-224](https://ssafy.atlassian.net/browse/S15P31E109-224) / [!120](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/120) | 고정 연구 기록과 지금 관측한 상태를 구분 | [작업 README](tasks/S15P31E109-224/README.md) |
| [S15P31E109-225](https://ssafy.atlassian.net/browse/S15P31E109-225) / [!125](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/125) | 고객 화면에서 공개 권한 철회와 재허용을 설명 | [작업 README](tasks/S15P31E109-225/README.md) |
| [S15P31E109-226](https://ssafy.atlassian.net/browse/S15P31E109-226) / [!122](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/122) | 연구 비교 가능 여부 변경을 실행 목록에도 반영 | [작업 README](tasks/S15P31E109-226/README.md) |
| [S15P31E109-227](https://ssafy.atlassian.net/browse/S15P31E109-227) / [!124](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/124) | 조건별 연구 비교표와 처리 흐름을 한눈에 보기 | [작업 README](tasks/S15P31E109-227/README.md) |
| [S15P31E109-228](https://ssafy.atlassian.net/browse/S15P31E109-228) / [!123](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/123) | 운영자는 AI 초안 게시 여부만 안전하게 관측 | [작업 README](tasks/S15P31E109-228/README.md) |
| [S15P31E109-229](https://ssafy.atlassian.net/browse/S15P31E109-229) / [!127](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/127) | 공개 작업자 상태에서 다른 고객 요청 ID를 제거 | [작업 README](tasks/S15P31E109-229/README.md) |
| [S15P31E109-230](https://ssafy.atlassian.net/browse/S15P31E109-230) / [!126](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/126) | 인증 전 탐색·과거 모집단·필터 범위를 명확히 안내 | [작업 README](tasks/S15P31E109-230/README.md) |
| [S15P31E109-231](https://ssafy.atlassian.net/browse/S15P31E109-231) / [!128](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/128) | AI 초안 게시 상태와 마지막 관측 응답을 함께 표시 | [작업 README](tasks/S15P31E109-231/README.md) |
| [S15P31E109-232](https://ssafy.atlassian.net/browse/S15P31E109-232) / [!130](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/130) | 품질·비용·지연을 각 지표에 맞는 조건으로 비교 | [작업 README](tasks/S15P31E109-232/README.md) |
| [S15P31E109-233](https://ssafy.atlassian.net/browse/S15P31E109-233) / [!129](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/129) | 저장 품질 지표의 비교 조건을 서버에서 검증 | [작업 README](tasks/S15P31E109-233/README.md) |
| [S15P31E109-235](https://ssafy.atlassian.net/browse/S15P31E109-235) / [!132](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/132) | 연구 차트에서 방법·값·척도를 바로 읽게 하기 | [작업 README](tasks/S15P31E109-235/README.md) |
| [S15P31E109-236](https://ssafy.atlassian.net/browse/S15P31E109-236) / [!141](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/141) | 다른 PC에서도 원본·중단 지점·DB를 이어받기 | [작업 README](tasks/S15P31E109-236/README.md) |
| [S15P31E109-237](https://ssafy.atlassian.net/browse/S15P31E109-237) / [!142](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/142) | 이 PC에서 여러 역할의 작업을 한 브랜치로 이어가기 | [작업 README](tasks/S15P31E109-237/README.md) |

## 새 PC에서 이어서 개발하려면

[이 PC에서 개발을 재개하는 순서](../S15P31E109-237/README.md)는 열어야 할 폴더, 앱·운영 화면 실행, 기존 DB·결과 파일 복구와 모델의 다음 판독 지점을 안내합니다.

[코드 MR 도우미 — 이번 팀 공유의 범위와 근거](http://127.0.0.1:8766/read/S15P31E109-241)는 이 PC에서 도우미 서버가 실행 중일 때 열리는 단계별 설명 화면입니다. ‘도우미’는 코드를 읽는 로컬 도구이며 사람 독자를 뜻하지 않습니다. 과거 작업은 당시 코드 보관본을 읽게 연결합니다.

## 이번 실행 버전에 넣지 않은 것

- **S15P31E109-234:** 코드 MR 도우미의 코드 배치·탭 유지를 바꾸던 미완성 화면 시안입니다. 실제 적용·브라우저 검증 전이므로 원래 브랜치에 보존합니다.
- **과거 서비스 로컬 구현 보관본:** 최신 복구 안내가 지정한 실행 소스와 구분해 원래 브랜치에 보존합니다.
- **실험 목록의 추가 행:** `experiments/index.csv`는 다른 팀원이 현재 작업 중입니다. 그 파일은 최신 팀 master의 내용을 유지하고, 이번 연구·문서의 진입점은 위 표로 제공합니다. 원래 브랜치의 추가 행은 이력에 남아 있습니다.
- 다른 저장소나 다른 담당자의 별도 작업을 이 요청의 코드로 임의 반영하지 않습니다.

## 검증과 공유 상태

실제 결과는 `validation.json`, 각 원본 브랜치와 병합 기록은 `source-merges.json`, Jira별 게시 요청 결과는 `publication.json`에 기록합니다. 코드·복구 자료의 검증과 새 PC의 실제 DB 복원은 구분합니다. 현재 실행 소스는 이전 통합 검증을 통과한 버전을 유지하고, 현황판은203의 읽기량 제한 보완과198의 기능을 함께 확인합니다.

GitLab API 인증과 브라우저 접근 승인 제약 때문에 MR의 원격 본문·렌더링을 재조회하는 단계에는 제한이 있습니다. Git push 결과, 원격 브랜치 SHA와 master 포함 여부, Jira 실제 상태를 각각 구분해서 확인합니다. 원격 화면을 확인하지 않았는데 확인했다고 보고하지 않습니다.

## 용어 주석

- **MR/PR:** 작업 내용을 검토하고 다른 브랜치에 반영하는 요청. 이 GitLab에서는 MR이라고 부릅니다.
- **중간 공유:** 팀원이 볼 수 있게 현재 작업을 반영하지만 Jira의 전체 완료 조건은 남겨 두는 것입니다.
- **1fps·경계 F1:** 초당 한 장 관찰·사람 분할점과의 일치도에서 누락과 불필요한 후보를 함께 반영한0~1점수입니다.
- **코드 MR 도우미·과거 코드 보관 폴더:** 변경 이유와 관련 코드를 읽는 도구·예전 설명이 작성될 당시의 원본을 보존한 위치입니다.
- **DB 변경 이력 V1~V6:** 요청 기본 구조, 영상 입력·관측, 연구 등록, 고객 초안 게시, 공개 권한 철회 감사, 저장 품질 비교를 차례로 추가한 파일 순서입니다.
- **WIP:** 작업 중인 미완성 결과입니다. 미완성 화면 시안은 위 제외 목록에 구체적으로 설명했습니다.
