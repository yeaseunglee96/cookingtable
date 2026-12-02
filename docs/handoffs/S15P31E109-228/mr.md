## 관련 작업·문제·전후 동작

Jira S15P31E109-228, 일반 Task,3SP, Epic1/Story29. Target: feat/S15P31E109-223-grant-revocation. Task226 sibling 연구 수정은 이 MR에 섞지 않습니다.

OPS는 영상 처리만 관찰할 수 있어 별도의 실제 AI 초안 공개 여부를 확인하려면 고객 권한을 사용해야 하는 문제가 있었습니다. 기존 OPS GET runtime의 요청별 `contextual_publication`에 검증된 공개 문서의 메타데이터만 제공합니다. 라벨 본문·동의 ID·고객 인증정보는 전달하지 않습니다. 영상 지표와 별도의 publication revision/DB 공개 시각을 사용합니다.

## 파일·함수 읽기 순서

1. Api.runtime: 기존 OPS role/최근50 경계 안에서 요청별 metadata를 붙입니다. proxy/HTTP route 확장은 없습니다.
2. CustomerDrafts.OpsPublication/observe: 내부 owner 조회 → 기존 read의 hash/schema/canonical/lineage 검증 →13개 키만 생성합니다.
3. CustomerDrafts.read/CustomerDraftDto.validate: private unknown 필드나 누락된 primitive가 원본 다운로드/metadata를 우회하지 못하도록 검증합니다.
4. OpsContextualPublicationIntegrationTest: 역할·비공개 필드·서로 다른 revision·복구를 읽습니다.
5. openapi.json OpsContextualPublication 및 CONTRACT.md: null과 상태·해시·시계의 정확한 의미입니다.

Reader: http://127.0.0.1:8766/read/S15P31E109-228

## 파이프라인

```mermaid
flowchart LR
 O[OPS GET runtime] --> R[Recent request UUID]
 R --> V[Canonical public document validation]
 V --> M[Closed metadata only]
 V --> U[Unavailable with null details]
 M --> D[Dashboard independent publication revision]
 R --> X[Media metrics remain separate]
```

실제 GitLab Mermaid renderer는 인증 경계 때문에 미확인입니다. 안전한 [SVG](flow.svg)와 reader를 제공합니다.

## 단계별 입출력·실측 근거

| 단계 | 입력 → 출력 | 실제 확인 |
|---|---|---|
| 권한 | OPS GET → metadata / 다른 역할 →403 | CUSTOMER/RESEARCH/WORKER403, unauth401; 고객 cross-owner404 유지 |
| 미공개 | not_bound 또는 awaiting → not_published/null | grant ID/상태·본문을 공개하지 않음 |
| 공개 | canonical View → hash/bytes/revision/source metadata | 실제 격리2s media + synthetic labels, 원본 CUSTOMER bytes와 hash/size 일치 |
| 갱신 | publication1→2 / 같은 영상 revision | 최근 row의 독립 revision 갱신, global300s media count/state 불변 |
| 손상 | unknown private field 또는 missing trust flag + 재계산 hash | unavailable/null, private content 미노출 |
| 복구 | 같은 격리 DB app 재기동 → metadata 유지 | canonical hash/공개 revision/영상 결과 bytes 보존 |
| focused suite |3tests/0failure/0error/0skip |18.08s 전체 suite wall; 요청 latency·모델 latency·SLA 아님 |

## 완료 조건·한계

- [x] 기존 GET/역할/소스 보안 경계를 유지하며 closed metadata projection을 구현했습니다.
- [x] 실제 격리 PG/HTTP의 권한·무노출·원본 hash·독립 revision·복구를 검증했습니다.
- [x] native35 독립 B2C 화면 readback 완료 후 조율자가 해제한 안전 경계에서 공유8000에 반영했습니다. 같은 DB/25tables/201files/공개본11585bytes/영상914bytes 해시와 동의·철회 이력을 보존했습니다. 새 작업·동의·모델 호출은 없습니다.
- [ ] OPS의 실제 채택·화면 증거는 후속입니다. 필드 부재/null은 unknown이며 공개 성공으로 표시하지 않습니다.

테스트 라벨은 구조 검증용 synthetic fixture이며 실제 AI 결과·사람 검토·품질 성과가 아닙니다. 현재 영상 처리 완료와 기존 연구 초안의 수동 동의 후 공개를 같은 E2E 모델 처리 시간으로 해석하지 않습니다. 최근50 목록은 전체 공개 횟수 집계가 아닙니다. 손상된 metadata는 과거 식별자도 숨깁니다.

migration·merge·배포·EC2·CI/네트워크 변경은 없습니다. push의 ci.skip은 branch pipeline 요청이며 MR pipeline 결과는 확인하지 못했습니다.

## Jira 완료 연동

- MR 역할: 중간 반영
- 완료 대상: 없음


현재 실제 상태: RUNTIME_EVIDENCE.json은 전환 후 같은85732/3112rev1의 CUSTOMER/OPS GET 및 Bob404를 기록합니다. 기존6개 source bytes는 그대로이며7번째 timestamped evidence source만 추가했습니다. 기존 CONTRACT.md의 미반영 문장은 당시 checkpoint로 보존합니다. Composite 검증은 같은5개 집중 검사(2registry12.87s+3metadata17.65s)이며 별도10개 검사로 중복 계산하지 않습니다.
