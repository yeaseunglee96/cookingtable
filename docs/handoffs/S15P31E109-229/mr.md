## 관련 작업·문제·전후 동작

Jira S15P31E109-229, 일반 Task,1SP, Epic1/Story29. Target: feat/S15P31E109-228-ops-publication-metadata. 작은 공개 상태 투영 수정이며 Task226 sibling delta를 섞지 않습니다.

공개 health와 고객 capabilities가 OPS용 supervisor 상태를 그대로 사용해 최근 다른 고객의 요청 UUID를 포함할 수 있었습니다. 두 공개 경로에서 호환 가능한 nullable 키를 유지하되 last_request_id를 항상 null로 바꿉니다. OPS runtime의 실제 추적 UUID는 유지하고, 현재 실행·backoff·한도·소스 pin은 그대로 사실대로 반환합니다. 운영 배포 결함이나 고객 본문 유출을 주장하는 것은 아닙니다.

## 파일·함수 읽기 순서

1. Api.health/capabilities: 두 공개 경로가 publicStatus를 사용하는지 확인합니다.
2. LocalMediaSupervisor.publicStatus/status: 새 map의 식별자만 가리고 원본 진단 상태를 변경하지 않습니다. runtime의 status 호출은 유지됩니다.
3. PublicWorkerPrivacyIntegrationTest: 비어 있지 않은 진단 UUID를 주입한 격리 fixture로 실제 HTTP 응답을 검증합니다. 실제 worker 실행 검증이 아닙니다.
4. CONTRACT.md: public null의 의미, 글로벌 관측과 owner 요청 조회의 차이, 현재 실행 범위를 읽습니다.

Reader: http://127.0.0.1:8766/read/S15P31E109-229

## 파이프라인

```mermaid
flowchart LR
 S[Supervisor diagnostic] --> P[Public status copy]
 P --> N[Request identity null]
 N --> H[Health and customer capabilities]
 S --> O[OPS runtime retains trace]
```

실제 GitLab Mermaid renderer는 인증 경계 때문에 미확인입니다. 안전한 [SVG](flow.svg)와 reader를 제공합니다.

## 단계별 입출력·실측 근거

| 단계 | 입력 → 출력 | 실제 확인 |
|---|---|---|
| 재현 | populated diagnostic UUID → anonymous health | 수정 전1test/1failure,14.93s |
| 수정 | status map 복사 → last_request_id:null | 수정 후1test/0failure/error/skip,14.43s |
| 고객 | Alice/Bob capabilities → null / 실제 UUID 부재 | nullable 키 유지, 새 DTO/계정 조작 없음 |
| OPS | 같은 진단 상태 → 실제 trace | 원본 상태·글로벌 configured/active/backoff/limits/pins 불변 |
| 권한 | 비OPS runtime 요청 →401/403 | 기존 role fence 유지 |

시간은 전체 집중 suite wall이며 요청 latency나 worker/model 시간으로 해석하지 않습니다. 실제 격리 HTTP를 사용하지만 진단 UUID는 test fixture에 주입했습니다. worker/job/media/model을 실행한 것으로 세지 않습니다.

## 완료 조건·한계

- [x] 실제 HTTP에서 수정 전 식별자 노출을 재현하고 수정 후 차단을 검증했습니다.
- [x] 기존 nullable 키와 OPS 추적·글로벌 상태·role fence를 보존했습니다.
- [x] 현재 공유8000 composite226/228/229/233에 반영했습니다. Api/LocalMediaSupervisor compiled class는 이전229 candidate와 byte-exact; local-adoption.json. Alice/Bob capabilities와 public health는 null, workerlaunch0. native35/publication/media SHA 및 Bob404 보존.

고객 본문이나 요청 권한을 변경하지 않습니다. 이 수정이 모든 운영 보안·배포 준비를 완료한다는 의미는 아닙니다. migration·추가 worker/model/AGY 호출·merge·EC2·CI/네트워크 변경은 없습니다. ci.skip은 branch pipeline 요청이고 MR pipeline 결과는 확인하지 못했습니다.

## Jira 완료 연동

- MR 역할: Task229 좁은 공개 identity 보호 범위 최종 반영
- 완료 대상: S15P31E109-229 (병합 전 Jira InProgress)

Closes S15P31E109-229

Pinned4 source/digest unchanged; CONTRACT.md의 pre-adoption 문장은 당시 체크포인트입니다. Current adoption 증거만 추가했고 source repin/새 worker실행은 없습니다. Task233의 별도 V6 migration을 Task229 변경으로 세지 않습니다.
