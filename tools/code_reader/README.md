# 코드 따라 읽기 (code reader)

프로그램이 안에서 어떻게 도는지 **기술 글처럼 읽는** 로컬 도구입니다. 본문은 문제 → 설계 → 코드 → 효과 순서의 이야기이고, 밑줄 친 말에 마우스를 올리면 그 문장의 근거가 된 코드 줄이 카드로 뜹니다. 누르면 카드가 고정되고 Esc로 닫습니다. 긴 코드는 접혀 있다가 필요할 때만 펼칩니다. 목차는 화면 왼쪽 끝의 짧은 막대 묶음입니다(지금 읽는 장은 흰색). 마우스를 올리거나 Tab으로 들어오면 장 제목이 펼쳐지고, Esc로 닫습니다.

틀리면 사고가 나는 코드(보안·데이터 쓰기·한도·실패 처리)에는 ⚠ **확인 지점**이 붙습니다. 본문 맨 앞의 "이 자료의 확인 지점 N개" 목록을 누르면 그 자리로 이동해 코드가 열리고, 호버 카드 맨 위에 분류와 한 줄 이유가 나옵니다. 목차 막대 옆 숫자는 그 장의 ⚠ 개수입니다. 흐름은 글로 읽고, ⚠ 지점만은 코드를 직접 확인하자는 표시입니다. 작성 규칙은 [코드 따라 읽기 표준](../../docs/code-reading-standard.md#확인-지점-작성-규칙)에 있습니다.

이 저장소 전용이 아닙니다. 소스 루트와 자료 폴더를 실행 인자로 받으므로, AI 도구가 바꾼 다른 저장소의 동작을 확인할 때도 그대로 씁니다. Jira 같은 이슈 키는 선택 메타데이터입니다.

표준: [코드 따라 읽기 표준](../../docs/code-reading-standard.md).

## 실행

```sh
python tools/code_reader/server.py                     # 이 저장소, tools/code_reader/lessons
python tools/code_reader/server.py --root ../my-repo --lessons ../my-repo/docs/walkthroughs --brand "MY REPO"
```

브라우저: http://127.0.0.1:8766/read/upload-resumable-story (시연 자료) · 예전 자료도 같은 주소 형식으로 열립니다.

| 인자 | 뜻 |
|---|---|
| `--root PATH` | 자료가 고정한 파일을 읽을 저장소. 기본값은 이 저장소 |
| `--lessons DIR` | 자료 JSON 폴더. 여러 번 줄 수 있음. 기본값은 `tools/code_reader/lessons` |
| `--brand TEXT` | 화면 왼쪽 위 이름 |
| `--no-git-snapshots` | 체크아웃된 파일만 보여 줌. 고정 커밋에서 읽지 않음 |
| `--lesson-worktree ID=PATH` | 자료 하나를 다른 worktree의 파일로 열기(기존 기능) |
| `--port` | 기본 8766. 항상 127.0.0.1에만 바인딩 |

## 무엇이 고정되나

- 자료의 각 코드 조각은 **파일 전체 바이트의 SHA-256**과 줄 범위로 고정됩니다.
- 체크아웃된 파일이 그 해시와 같으면 그 파일을 보여 줍니다. 파일이 이후에 바뀌었으면 자료의 고정 커밋(`snapshot.head`, 조각별 `commit`)에서 고정 인자 `git cat-file blob`으로 같은 바이트를 찾습니다. 둘 다 아니면 `409 source_changed`로 보여 주지 않습니다. 해시가 다른 코드를 예전 설명과 함께 보여 주는 일은 없습니다.
- 카드와 코드 블록에는 파일 이름·줄 범위·SHA-256 앞 12자리·어디서 읽었는지(체크아웃 파일 / 커밋)를 늘 표시합니다.

## 보안 경계

loopback 전용, Host·Origin 검사, 선언된 소스 ID만, 숨김 경로·`..`·저장소 밖·허용되지 않은 확장자 거부, 소스는 `textContent`로만 넣기(HTML 해석 없음), CSP `self`, CDN 없음. Git은 위의 읽기 한 가지에만 고정 인자로 쓰며 셸·훅·호출자 인자를 거치지 않습니다. 코드 실행·자동 Jira 완료·MR 승인 기능은 없습니다.

## 파일

- `server.py`: 읽기 전용 HTTP API·자료 검증·고정 해시 확인.
- `web/`: 어두운 기술서형 화면. `markup.js`(본문 표시 해석), `syntax.js`(보수적 색 입히기), `app.js`, `style.css`.
- `fonts/`: 본문은 LINE Seed KR Rg·Bd woff2(LINE 공식 배포 zip 원본)와 `OFL.txt`. 코드 블록과 호버 카드는 JetBrains Mono Regular woff2(JetBrains 공식 GitHub 릴리스 v2.304 원본)와 `JetBrainsMono-OFL.txt`. 둘 다 SIL Open Font License 1.1이고 출처·zip 해시를 적었습니다. JetBrains Mono에는 한글이 없어 코드 속 한글은 LINE Seed KR로 대신 표시됩니다.
- `lessons/`: 자료. `upload-resumable-story.json`이 본문형 시연 자료입니다.
- `walkthrough.schema.json`·`openapi.json`: `make_contract.py`로 생성하는 계약.
- `make_examples.py`: Task 191·192 예제 작성기.

## 검증

```sh
python -m pip install -r tools/code_reader/requirements-dev.txt
python -m unittest discover -s tools/code_reader -p test_reader.py -v
node tools/code_reader/test_highlight.cjs
node tools/code_reader/test_story.cjs --screenshot reader.png   # Playwright + Edge/Chromium 필요. 없으면 실패로 끝남
```

`test_story.cjs`는 실제 브라우저에서 호버 미리보기·클릭 고정·Esc와 포커스 복귀·부분 줄 범위·접힌 코드·예전 자료의 단계형 표시·`--root`/`--brand`·HTML처럼 생긴 소스의 문자 그대로 표시와 확인 지점(목록 이동·카드 맨 위 이유·목차 개수)을 확인합니다. 확인 지점 배치 규칙(선언한 지점은 정확히 한 곳, 장마다 최대 3개, 분류 네 가지, 이유 한 줄)은 `test_reader.py`가 서버 검증으로 확인합니다. 화면 표시와 보안 경계 검증이며, 코드를 이해했다는 판정이나 MR 승인이 아닙니다.
