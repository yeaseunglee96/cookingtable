## 관련 작업

- Jira S15P31E109-219, 일반 Task,2SP, 본인 담당; Epic1/Story29 참조.
- Target master, 다른 서비스/MR의 구현 코드를 포함하지 않는 별도 docs delta. 중간 반영, 완료 대상 없음.

## 문제와 변경 전후 동작

Research_work의 기존 항목만으로는 고정 source 읽기 순서·pipeline·단계별 실측 구간이 빠지기 쉬웠습니다. 문제/전후 동작, reader commit/digest/미커밋 여부, 파일/함수 순서, Mermaid와 정적 fallback, 입력/출력·근거·시계·미측정을 양식에 추가합니다. 기존 일반Task/중간MR 자동종료금지·리뷰어강제폐지 규칙을 유지합니다.

실제 Task209/210 원고는 한글이 각각689/737개의 ASCII 물음표로 저장돼 있었습니다. 해당 Task branch에서 UTF-8 원고와 현재 MR scope를 복구하고 기존 MR110/112 설명도 다시 전송했습니다. 이 MR에는 복구 증거만 들어가며 해당 source code·source SHA·test를 바꾸지 않았습니다.

## 파일·읽기 순서

1. `.gitlab/merge_request_templates/Research_work.md`: 작성자가 실제 사용하는 추가 항목.
2. `docs/team-convention.md`의 MR 소스 고정·흐름·실측 절: 비교와 승인 범위.
3. `docs/jira-merge-integration.md` 보강: 중간MR/CI skip/서버 검증 경계.
4. `Research_work.review.md`: reader의 hidden-path 제한을 유지한 byte-identical 공개 검토 snapshot.
5. `utf8-repairs.json`와 `verification.json`: 실제 원고 byte 상태/원격MR push/정적검증 범위.

Reader: http://127.0.0.1:8766/read/S15P31E109-219

## 파이프라인

```mermaid
flowchart LR
 A[Concrete problem and actual Task] --> B[Source pin and reading order]
 B --> C[Pipeline and scoped evidence]
 C --> D[Selective commit and MR]
 D --> E[Reviewable result and explicit limits]
```

GitLab 실제 Mermaid 렌더는 현 SSO/REST 인증 경계에서 미확인입니다. 지원/미지원으로 단정하지 않고 안전한 [SVG](flow.svg)와 reader를 함께 제공합니다. GitLab settings/auth/CI는 변경하지 않았습니다.

## 입출력·실제 검증

| 단계 | 실제 입력→출력 | 근거·측정 범위 |
|---|---|---|
| 양식 | 기존 본문→읽기/도식/실측/한계 항목 | 선택한3개 문서 diff·UTF-8·일반Task 종료 원칙 검토 |
| 원고 복구 | 한글0/물음표689·737→UTF-8 한국어 원고 | utf8-repairs.json; MR110/112 기존 branch push로 설명 갱신 |
| source 보존 | 기존2097개/21010개→동일 SHA/digest | code 편집·build/test rerun 없음 |
| hidden-path 경계 | 원본 template→동일 bytes 공개 snapshot | SHA 비교; reader path 보안 완화 없음 |
| SVG/reader | 정적 그림·고정 source→HTTP 읽기 | XML/script/external-ref 검사·manifest/source status |

문서 수정이라 media/model 처리 latency/비용/ETA는 해당 없습니다. 현재 저장소 root에는 .gitlab-ci.yml이 없고 retired research-review-external.yml이 있으나, 서버 CI config path/settings는 인증 경계에서 미확인입니다. ci.skip이 MR pipeline까지 막는다고 주장하지 않습니다.

## 완료 조건과 확인 결과

- [x] 기존 양식/문서의 일반Task·중간MR·승인 범위를 보존하여 검토 자료 보강.
- [x] 별도 branch의 문서 byte 손실 복구, 기존 frozen code/digest 유지.
- [x] source-pinned reader와 정적 SVG fallback, 변경 영향에 맞는 문서/소스 검증.
- [ ] GitLab Mermaid 실제 렌더·서버 CI 설정은 현재 인증으로 미확인. 새 자격증명을 추출하거나 설정을 변경하지 않음.

## 한계·후속 작업

문서와 요청 본문 byte 검증/remote push 성공은 GitLab 화면 렌더를 직접 본 증거가 아닙니다. 해당 상태를 구분합니다. 필수 reviewer·댓글수·CI gate는 도입하지 않았고 MR merge·EC2·배포·CI변경·파괴적 DB는 실행하지 않았습니다. 로컬 서비스/대시보드/모델 기능 작업은 각 실제 Task에서 계속됩니다.

## Jira 완료 연동

- MR 역할: 중간 반영
- 완료 대상: 없음
