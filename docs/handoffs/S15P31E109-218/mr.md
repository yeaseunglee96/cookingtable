## 관련 작업

- Jira S15P31E109-218, 일반 Task,3SP, 본인 담당; Epic1/Story29 참조.
- 중간 반영. Target=feat/S15P31E109-214-research-registry (MR113). 선행 MR110→112→113 이후 이 저장소 복구 delta를 검토합니다. merge 없음.

## 변경 내용

실제 B2C 양성 입력의 worker receipt는96프레임 decode 뒤 service503을 기록했지만 기존 오류 분류는 decode 실패였습니다. 기존 staging 폴더가 누락되면 stage/list가503을 반환하고 health는 계속ok일 수 있었습니다. 원래 IOException은 남아 있지 않아 과거503의 정확한 원인은 미확인으로 보존합니다.

명시적 stage write만 누락된 전용 staging child를 복구합니다. 기존 root/파일/DB를 바꾸지 않고 alias·junction·file conflict를 거부합니다. Public health는 경로 없는 metadata 관측과 과거 안전한IO오류만 제공하고, 기존 fenced fail API는 service_operation_failed(retryable)/worker_service_rejected(nonretryable)를 지원합니다. 고객 UI에 worker 인증을 넣지 않습니다.

## 파일·함수 읽기 순서

1. ArtifactStore.directory/stage: original root 검사, missing child 복구, CREATE_NEW 보존.
2. ArtifactStore.status/failure: GET 무변경 관측, private UUID 상관 로그와 public 경로 제거.
3. ArtifactStore.verify/publish/names: 기존 exact hash/atomic publication 및 alias 거부 경계.
4. Api.health: ready/degraded metadata, nextpoll liveness와 독립.
5. Requests.fail: 동일 lease/attempt/worker fence + 정확한 서비스 오류 분류.
6. ArtifactRecoveryTest: 실제 junction/file/DB/HTTP 증거.
7. STORAGE_RECOVERY.md: historical 원인 미확인, trusted filesystem 한계와 worker pin 경계.
8. tools/media_worker/service_worker.py의 ServiceFailure/ServiceResponse/API/fenced_failure/run_one: 실제 media rejection과 HTTP/transport/protocol 오류 구분.
9. test_service_failures.py: loopback503/409와 after-claim fixture·원본 오류 보존.

Reader: http://127.0.0.1:8766/read/S15P31E109-218

## 파이프라인

```mermaid
flowchart LR
 W[Fenced worker stage] --> R[Check original root and alias]
 R --> S[Recover missing staged child only]
 S --> H[CREATE_NEW bytes and exact hash]
 H --> P[Fenced durable publication]
 P --> C[Owner result]
 R --> E[Safe IO error and historical evidence]
 E --> O[Metadata health / OPS observation]
```

GitLab Mermaid 실제 렌더는 인증 경계에서 미확인입니다. 안전한 [SVG](flow.svg)와 source-pinned reader를 제공합니다.

## 입출력 단계별 실측과 검증

| 단계 | 입력→출력 | 근거 / 시간 |
|---|---|---|
| historical decode | 실제4초 원본→96frames/1179648bytes | 보존 private manifest/receipt; fresh decode 실행 아님 |
| recovery | missing staged→new exact publication | 실제 filesystem+old bytes 동일; 단계 wall 별도 미측정 |
| escape/conflict | Windows junction/기존파일→503/409 | 외부쓰기0/원본 bytes 동일 |
| fenced failure | 실제 HTTP→403/허용코드200/late stage409 | 격리 PostgreSQL 실제 row 상태/retryability |
| 전체 focused suite |5test→0failure/error/skip |15.48s 전체 wall, 처리 SLA 아님 |

## 완료 조건과 확인 결과

- [x] 누락 staging 복구/경로 우회·덮어쓰기 거부/무변경health/안전한 오류 상관 근거.
- [x] 실제 filesystem·Windows junction·PG·HTTP 집중5/0/0 및 package.
- [x] 모델 소유자가 전달한 fd8f662 worker를 이 단일 MR에 반영, exact fcdae SHA·abd9 dependency 보존; owner14checks/채택 worktree의 변경5checks PASS(0.624s,14의 일부).
- [x] B2C가 정확히1회 실제 양성 browser flow: aa770a64.../96frames/904bytes/SHA530c810.../owner200/Bob404. 원래bc6 실패행·receipt 보존.
- [x] 그 작업 terminal 뒤 새fcdae pin을 동일PG/root에 기동;20table/43file hash·PGstart 보존, 기존 owner bytes/SHA/Bob404 readback.
- [x] 별도 승인된 native35 단일 실제85732 요청에서 새fcdae worker의 첫 fresh media E2E를 확인했습니다. queued1→running4→succeeded8,1launch/exit0,120frames/914byte manifest/SHA96e703f0..., owner200/Bob404. 앞선 aa770/d292 증거와 구분합니다.

## 결과 범위와 남은 일

Local trusted filesystem 내 복구·관측이며 hostile host process에 대한 OS sandbox가 아닙니다. Metadata ready가 write allocation/free disk나 DB전체 artifact 정합성을 증명하지 않습니다. 기존실패를 성공으로 바꾸지 않으며 자동재시도·삭제·기존labelDB 변경은 없습니다. 최초 테스트의 unknown artifact404 vs fence409 기대 오류를 실제 late stage 검증으로 바로잡았고 이후5개 통과했습니다.

Worker lane의 disjoint code handoff를 cherry-pick해 이 단일 Task218 MR로 묶었습니다. 새 SHA fcdae8e146156c3ce2577718245881cca91bb35055fe5e5f583018bc94be439a, dependency abd9f19bfa6ed531209ac298f989c0a982957309dff02866ee5d952804fe44a8. Reader는10source 새 고정 snapshot입니다. Owner의14와 본 worktree5는 중복을 포함하므로19개의 독립 worker 테스트로 합산하지 않습니다. 새 서비스 함수 검증5개는 별도입니다. 모델 호출·merge·EC2·CI변경·배포 없음.

## Jira 완료 연동

- MR 역할: 중간 반영
- 완료 대상: 없음


후속 실제 측정: 34.266667s 원본에서 첫5s/최대120frames만 decode했습니다. Probe0.0575686s/decode0.1915499s/process0.5103915s, DB accepted→media publish2.818097s. Upload/finalize·AGY/provider·별도 초안 공개 시간과 다릅니다.226/228 전환 뒤 같은 media914SHA·25tables·201files·PGstart를 보존했습니다. 원래bc6의 정확한 IOException 원인은 여전히 미확인입니다.
