# 소형 VLM의 일주일 실험 계획

팀원이 비용 집행 전에 목적·비교 조건·평가 자료·예산·중단 조건을 읽는 제안서입니다. 새 GPU 실험 결과가 아닙니다.

- Jira: [S15P31E109-427](https://ssafy.atlassian.net/browse/S15P31E109-427)
- 대표 Story: [S15P31E109-38](https://ssafy.atlassian.net/browse/S15P31E109-38), Epic S3
- 열기: `index.html` 하나만 복사해 브라우저에서 열 수 있습니다. 글꼴·SVG·CSS·스크립트를 내장했습니다.
- 스크립트 없는 열람본: `index-static.html`. 계산기·저장 버튼 대신 고정 표와 도식으로 읽습니다.
- 별도 벡터: `assets/gates.svg`, `assets/flow.svg`, `assets/overlap.svg`, `assets/budget.svg`, `assets/transfer.svg`
- SVG를 별도 파일로 열 때는 같은 폴더의 Pretendard와 OFL.txt도 보관합니다. HTML의 SVG 저장 버튼은 글꼴까지 내장한 파일을 만듭니다.
- 단일 HTML을 위한 인터넷·서버·npm 설치는 필요하지 않습니다. 출처 링크를 열 때만 외부로 이동합니다.

## 디자인과 원본

사용자가 지정한 [claude.dev 글](https://claude.dev/blog/solving-code-review-at-anthropic/)의 편집형 구성, 미색 지면, 왼쪽 목차, 얇은 선과 절제된 주황색 도식을 참고했습니다. 사용자 지시를 기본 P 지면보다 우선했습니다. 원문·로고·도식을 복제하지 않았고, 본문과 SVG는 이 계획을 위해 새로 작성했습니다.

`index.template.html`이 본문 원본이며 `style.css`, `app.js`, `build.cjs`가 지면·읽기 기능·SVG 생성과 묶기를 담당합니다. 생성된 `index.html`만 직접 고치지 않습니다. 공용 `tools/reports/md_report/motion.js`의 움직임을 재사용하며 기본 자동 재생은 끕니다. 사용자가 재생·이전·다음 단계를 선택할 수 있습니다. OS의 움직임 줄이기와 인쇄에서는 정적으로 표시합니다. Pretendard와 SIL OFL 1.1을 포함합니다.

## 재생성

저장소 루트에서 Node.js로 실행합니다.

```powershell
node docs/reports/20261105_S15P31E109-427_small_vlm_plan/build.cjs
```

같은 저장소의 공용 글꼴·움직임 런타임을 사용합니다. 새 의존성 설치가 필요하지 않습니다. `build-manifest.json`에 공용 런타임과 HTML의 SHA-256을 남깁니다.

## 근거의 범위

402 7판, 408, 410의 과거 관측과 이번 공동 설계 검토를 구분했습니다. 402의 시험20과 408의 시험37을 대조해 중복10을 확인했습니다. Dataset의 16영상·302구간은 개별 reviewed:true지만 경계 라벨이며 재관측 정책 정답이 아닙니다. 산출물의 `evidence.json`에 원본 목록·해시와 계산 결과를 남깁니다.

첫 1~2일 30달러와 전체 300달러는 팀에 제안하는 비용 상한입니다. 초기 비용도 전체에 포함됩니다. 신규 GPU 생성, 학습, 유료 API 실험, 데이터 업로드, 기존 라벨·검수 상태 변경은 하지 않았습니다. 계산기는 가정만 계산하며 실행·결제·승인 기능이 없습니다. 세부 실행 조건과 허용 품질 손실, 담당자는 미확정입니다.

## 검증

완료한 검증과 실제 화면은 `verification.md`에서 확인합니다. 문서 제작 완료를 모델 성능 검증이나 팀 승인으로 해석하지 않습니다.

## 공동 검토 개정

`joint-review.md`에 실제 Claude 대화의 요청·공개 답변·Codex 반론과 채택/보류 이유를 남깁니다. `model-metadata.json`은 공식 모델의 고정 리비전과 설정이며 가중치 다운로드나 성능 측정이 아닙니다. 출력 증류/LoRA와 직접 이식, EG2 차원 비교, 검수 업무량과 초기 예산을 구분한 도식을 추가했습니다. 이전 Jira 첨부는 당시 판을 보존합니다.
