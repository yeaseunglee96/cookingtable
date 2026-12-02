# 움직이는 웹 문서 작성 표준

상태: 2026-10-26 사용자 지시 반영 · 새 문서와 수정 문서에 적용. 배포·원격 반영 완료를 뜻하지 않습니다.

## 1. 공통 형식

2026-10-27 사용자 요청: 대시보드에서 방법론을 읽는 화면에는 공용 P 렌더러의 **R 읽기 변형**을 선택할 수 있습니다. R은 내장 Pretendard와 같은 원고·도식 계약을 사용하면서 PC와 휴대폰에서 단일 본문, 큰 글자와 넉넉한 간격을 제공합니다. `node tools/reports/md_report/build.js report/body.md --html --theme R`로 생성합니다. 대시보드의 보안 정책 아래서는 `--static`을 추가합니다. 기존 P 보고서는 변경하지 않으며 다른 문서에 대한 기본 양식도 그대로 P입니다. R은 대시보드 방법론 읽기 시안이며 팀 전체의 최종 디자인 합의를 뜻하지 않습니다.

E안은 폐기합니다. P 양식을 공용 변환기로 생성합니다. 흰 지면, 중앙 제목, 제목 아래 전폭 도식, 2단 본문, 보라색 단계 강조가 기본입니다. 모바일 본문은 1단, 큰 도식은 내부 가로 스크롤입니다. 목차 카드와 회색 배경을 다시 추가하지 않습니다.

글꼴은 **언제나 Pretendard**입니다. 제목·본문·표·캡션·코드·SVG 텍스트·재생 버튼을 포함합니다. SVG 작성 시에도 `font-family="Pretendard,sans-serif"`를 사용합니다. 변환기는 Pretendard Variable v1.3.9를 HTML 안에 내장하므로 인터넷이나 로컬 글꼴 설치 없이 표시됩니다. 벡터를 이미지로 바꾸거나 글자를 path로 바꾸면 공통 글꼴을 강제할 수 없으므로 텍스트는 SVG `<text>`로 작성합니다. 글자가 포함된 기존 래스터 자료는 원본 증거로 유지하되 새 도식은 SVG로 만듭니다.

## 2. 에이전트 시작 순서

1. 저장소 `AGENTS.md`, `docs/team-convention.md`, 이 표준을 읽습니다.
2. 팀 경로 수정 전 axMap으로 원고·SVG·산출물 경로를 선점합니다.
3. 연구 문서는 `report_template.md`의 머리 표·쉽게 말하면·1~10절을 채웁니다. 모르는 값은 미기록으로 남기고 성과를 만들어 넣지 않습니다.
4. `moving-web-example/flow.svg`를 참고해 문서의 실제 흐름을 도식화합니다. 공용 변환기나 CSS/JS를 복제하지 않습니다.
5. 검사·생성·브라우저 확인 후 경로를 전달하고 선점을 반납합니다. 커밋·푸시·배포는 사용자 승인 범위를 따릅니다.

## 3. 파일 구성과 호출 명령

```text
report/
  body.md
  figures/
    flow.svg
  body.html            # 변환기가 생성, 직접 수정하지 않음
```

원고의 첫 그림이 제목 아래 전폭 도식으로 올라갑니다. 다음 그림은 본문 순서에 남습니다. 캡션은 이미지 바로 뒤에 둡니다. 그림을 승격해도 참조 라벨 성격·실험 메타데이터는 삭제하지 않습니다.

```markdown
# 문서가 답할 질문

![전체 처리 흐름](figures/flow.svg)

**그림 1.** 단계와 화살표의 의미. 제안이면 제안으로 명시합니다.

<!-- 이 아래에 공통 머리 표와 기존 1~10절을 작성합니다. -->
```

저장소 루트 `S15P31E109`에서 실행합니다. Node.js가 필요하며 HTML 생성에는 npm 설치가 필요하지 않습니다.

```sh
# 실제 연구·방법론 문서: 내용 검사
node tools/reports/md_report/check.js report/body.md --strict

# P + Pretendard + 움직임, body.html 생성
node tools/reports/md_report/build.js report/body.md --html

# 정적 열람본이 필요할 때: SVG는 그대로, 움직임 JS를 넣지 않음
node tools/reports/md_report/build.js report/body.md --html --static

# 이 저장소의 동작 예시 생성 (실험 보고서가 아닌 양식 시연)
node tools/reports/md_report/build.js docs/templates/benchmark_report/moving-web-example/body.md --html --rules none
```

`--rules none`은 위 양식 시연에만 씁니다. 실제 연구 문서의 필수 항목 검사를 회피하지 않습니다. `build.js`는 검사 경고가 있어도 생성하므로 제출 전 `check.js --strict`를 별도로 실행합니다. 기본 출력은 HTML이며 P는 기본값입니다. `--theme A`는 과거 재현용이고 E는 지원하지 않습니다. Word는 별도 요청에만 사용하며 P 웹 레이아웃을 그대로 재현하는 형식이 아닙니다.

## 4. SVG 애니메이션 계약

애니메이션을 호출하기 위한 별도 API나 외부 라이브러리는 필요 없습니다. Markdown에 SVG를 참조하고 단계 속성을 붙이면 변환기가 SVG를 HTML에 삽입하고 공통 런타임을 붙입니다. PNG/JPEG와 속성 없는 SVG는 정적입니다.

| 표기 | 필수 여부 | 의미 |
|---|---|---|
| `viewBox` | 필수 | 반응형 도식 좌표, 고정 화면 너비 가정 금지 |
| `<title>` / `<desc>` | 필수 | 전체 흐름의 제목과 텍스트 설명 |
| `data-step="1"` | 움직일 단계에 필수 | 양의 정수. 같은 도식 안에서 숫자 오름차순으로 재생 |
| `data-label="원본 등록"` | 단계에 필수 | 버튼 옆에 표시할 짧은 단계 설명 |
| `class="flow-line"` | 연결선에 선택 | 재생 중 점선의 이동. 방향 화살표는 별도 SVG marker로 작성 |
| `<rect>` | 강조 상자에 사용 | 현재 단계는 보라색 배경·테두리로 강조 |

동일 단계의 상자·연결선·하단 요약은 같은 `data-step`으로 묶습니다. 같은 번호를 여러 그룹에 쓰면 같은 `data-label`을 사용합니다. 번호는 도식마다 독립적이며 각 도식에 별도 컨트롤이 생깁니다. 중첩 단계 그룹은 쓰지 않습니다. SVG ID는 `flow-original-title`, `flow-original-arrow`처럼 문서 내 다른 그림과 겹치지 않게 접두사를 붙입니다.

```xml
<g data-step="1" data-label="원본 등록">
  <rect x="20" y="30" width="180" height="85"
        fill="white" stroke="#302638"/>
  <text x="110" y="80" text-anchor="middle"
        font-family="Pretendard,sans-serif">원본 등록</text>
  <path class="flow-line" d="M200 72H260"
        fill="none" stroke="#8050b9"
        marker-end="url(#flow-original-arrow)"/>
</g>
```

marker 정의를 포함한 완전한 파일은 [실행 예제](moving-web-example/flow.svg)에 있습니다. 검증되지 않은 외부 SVG·스크립트를 삽입하지 않습니다. 도식은 이 저장소에서 직접 작성한 정적인 SVG 노드로 구성하며 SVG 안에 JS·이벤트 핸들러·외부 리소스를 넣지 않습니다.

## 5. 공통 런타임 동작

- 자동 단계 전환 간격: 1.8초. 연결선 이동 주기: 1.2초. 문서별로 복제하거나 임의 변경하지 않습니다.
- 일시정지와 이전/다음 버튼을 제공합니다. 이전/다음은 재생을 멈추고 해당 단계를 표시합니다.
- OS의 움직임 줄이기 설정이면 자동 재생하지 않습니다. 사용자가 명시적으로 재생할 수 있으나 점선 이동은 줄이기 설정을 따릅니다.
- JS가 없거나 `--static`이면 모든 도식 내용이 그대로 보입니다. 인쇄 시 모든 단계가 강조 없이 보입니다.
- 문서의 수치·정답·진행률을 애니메이션 때문에 바꾸지 않습니다. 실제 실행 상태를 구독하는 도구가 아니며 이 애니메이션은 설명용입니다.

## 6. 제출 전 확인

실제 보고서는 내용 검사 오류 0을 확인합니다. HTML을 열어 첫 도식·2단 본문·Pretendard 적용, 재생/정지/단계 이동, 모바일 본문 1단, 도식 잘림·라벨 겹침, 움직임 줄이기, 정적/인쇄 표시를 확인합니다. 브라우저 콘솔 오류가 없어야 합니다. HTML과 원고·SVG를 함께 보관하고 생성된 HTML만 고치지 않습니다.

렌더러는 `tools/reports/md_report/to_html.js`, 지면·글꼴은 `paper.js`, 움직임은 `motion.js`가 원본입니다. 폰트와 배포 라이선스는 `fonts/`에 있으며 결과 HTML에 폰트와 라이선스가 포함됩니다. 예제는 디자인 시연이므로 연구 수행·성능 검증으로 보고하지 않습니다.

## 7. 다른 에이전트에 전달할 지시문

문서에서 코드 읽기 기능을 연결하려면 [코드 읽기 API 표준](../../code-reading-standard.md)의 `code_reading.open` action 또는 `/read/<실제Jira키>` 링크를 사용합니다. 설명을 코드 실행 권한으로 해석하지 않습니다. 예: [이 양식의 코드를 따라 읽기](http://127.0.0.1:8766/read/S15P31E109-191). 이 주소는 각 PC에서 코드 읽기 서버를 시작해야 열립니다.

> AGENTS.md와 docs/team-convention.md 및 docs/templates/benchmark_report/moving-web-standard.md를 읽고 P 양식으로 작성하세요. 폰트는 SVG·코드까지 Pretendard입니다. report_template.md의 내용 규칙을 유지하고 첫 SVG에 전체 흐름을 담으세요. data-step/data-label/flow-line은 실행 예제와 공통 런타임 계약을 따르세요. 직접 HTML/CSS/JS 양식을 만들지 말고 공용 build.js --html로 생성한 뒤 브라우저에서 확인하세요. 경로 수정 전 axMap으로 선점하고 완료 후 반납하세요. 커밋·푸시·게시 권한을 이 지시만으로 확대하지 마세요.
