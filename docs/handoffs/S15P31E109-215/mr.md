## 관련 작업

- Jira: S15P31E109-215 · 일반 Task, Epic1 / 대표 Story29(Relates), 장효준 / SP3
- 작업 종류: Task192 완료 후 별도 UI·보안 경계 후속 구현
- 기준: origin/master 8ceff643d7128e618c2e54975d4331b0339eba1c

## 변경 내용

기존 reader는 코드가 단색이고 단계 목록만 있어 파일과 행을 찾기 어려웠습니다. 소스 탐색기, 단계별 파일 탭, 행 강조, 줄바꿈과 오프라인 구문 색상을 추가했습니다. 코드까지 자체 제공 Pretendard를 사용합니다. source pin·경로·Host/Origin·loopback 경계는 유지하며, TS/TSX와 명시 승인 worktree 등록 지원을 포함합니다.

- 원문은 고정 클래스의 `textContent` span으로 표시하며 HTML 실행·소스 수정 API를 추가하지 않습니다.
- 단계에 등록되지 않은 파일이나 해시가 바뀐 소스를 열지 않습니다. 오류409를 우회하지 않습니다.
- Task192 map은 현재 추가 renderer를 설명하도록 재작성했고 기존 manifest는 이 handoff에 보존했습니다. Task192의 과거 완료를 다시 주장하지 않습니다.

## 완료 조건과 확인 결과

- [x] 파일·행·현재 소스 구분, source ID 기반 읽기 전용 탐색
- [x] Java/SQL/TS/TSX/JS/Python/JSON 등의 보수적인 lexical 색상, 모든 텍스트 Pretendard, CDN 없음
- [x] 7언어 원문/행 roundtrip·다중행 주석·고정 token class 검사 통과
- [x] Python reader8검사 통과: 전체 source pin, 별도 승인 root,409 변경, 숨김/외부 경로,Host/Origin,API/schema
- [x] 실제 desktop/390px 브라우저에서 구문색·줄바꿈·행18강조·Pretendard·페이지 가로넘침 없음·소스HTML요소0 확인
- [x] Task2156소스/2097소스/2109소스/2088소스 HTTP200; Task211은 편집 중4소스409를 정직하게 유지하고 owner에게 전달
- 검증 자료: 이 폴더 `http-evidence.json`, `desktop.png`, `mobile.png`

## 파일·함수 읽기 순서

1. `tools/code_reader/web/index.html`: explorer/editor/statusbar 뼈대
2. `web/app.js`: `selectLesson` → `renderExplorer` → `render` → `renderCode`, 단계/파일/행 선택과 text-only DOM
3. `web/syntax.js`: `language` → `tokenize` → `lines`, 원문 재구성 가능한 lexical token
4. `web/style.css`: 자체 폰트, token 색상, editor/mobile/wrap
5. `server.py`: `source_path` → `load_lesson` → `read_source` → `Handler.do_GET`; 고정 route와 pin 경계
6. `test_highlight.cjs` / `test_reader.py`: 원문 보존과 보안·HTTP 검증
- source-pinned reader: http://127.0.0.1:8766/read/S15P31E109-215 (각 PC에서 local reader 실행 필요; 개발 검증은8767)
- 전체 byte hash/range: `tools/code_reader/lessons/S15P31E109-215.json`

## 파이프라인

```mermaid
flowchart LR
 A[Jira pinned lesson] --> B[Declared source ID]
 B --> C[GET path and SHA validation]
 C -->|same bytes| D[Conservative lexical tokens]
 C -->|changed| E[409 source_changed]
 D --> F[textContent spans and Pretendard]
 F --> G[Read-only file tabs and line focus]
```

![안전한 정적 pipeline 대체](flow.svg)

GitLab 실제 Mermaid 렌더링은 현재 REST401·브라우저 SSO로그인 경계 때문에 독립 확인되지 않았습니다. 지원된다고 추정하지 않으며 동일 정보의 script/external-resource 없는 정적 SVG와 reader를 함께 제공합니다. pipeline 화살표는 논리적 데이터 흐름이며 DOM timing이나 함수의 직접 호출과 혼동하지 않습니다.

## 입력·출력 단계별 실측 근거

| 단계 | 입력 → 출력 | 실제 관측 | 범위·한계 |
|---|---|---|---|
| manifest GET | 실제 Task215 →6개 pin/step | 4.669ms | loopback 단회 HTTP wall; SLA/benchmark 아님 |
| source GET | declared ID → 해시검증 text range | 2.874~3.869ms/소스6개 | 단회 HTTP wall; raw source hash/range는 JSON에 고정 |
| lexical 구분 | source text → token/line | 7개 언어 원문 완전재구성 PASS | renderer 속도는 미측정; compiler/type checker 아님 |
| DOM 표시 | token → text spans | Pretendard,keyword rgb(0,0,189),sourceHTML요소0 | desktop와390px 실제 브라우저 확인; 사용자 이해도 검증 아님 |
| 선택/줄바꿈 | line18/wrap toggle → UI | Ln18·선택행18,390px page overflow false | 접근성 전체 인증/타 브라우저·native 기기 검증 아님 |

## 결과 범위와 남은 일

- 결과 성격: 로컬 실행 결과·표시/보안 검증, 모델 호출0
- lexical 범위 앞의 문맥·template/regex literal·언어 의미를 완전 해석하지 않습니다. 색상은 보조이며 원본을 바꾸지 않습니다.
- GitLab Mermaid 실화면과 새 환경 실행은 미확인. 별도 연구 DB/API는 Task214이며 이 diff에 포함하지 않습니다.
- 기존 service/B2C/model/OPS 변경·실험·DB·CI를 수정하지 않았습니다.

## Jira 완료 연동

- MR 역할: 중간 반영 (원격 렌더링·교차환경 확인 남음)
- 완료 대상: 없음
- merge/배포/EC2/CI변경 미승인. 이 MR 생성은 그 권한을 의미하지 않습니다.

Push description의 newline escape는 [GitLab 공식 문서](https://docs.gitlab.com/topics/git/commit/#newlines-in-push-option-values)를 따릅니다. CI 기본 경로에 설정 파일은 없고 폐기된 research-review 호환 파일은 workflow never입니다. 서버 측 CI 설정은 인증 경계로 재검증하지 못했으며, 설정을 변경하지 않습니다. `ci.skip`은 branch pipeline용이고 MR pipeline 전체 차단을 보장하지 않습니다.
