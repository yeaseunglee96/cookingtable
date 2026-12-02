# 한국어 제목 필수 검사

이 사용자가 작성하는 Git 커밋 제목·PR/MR 제목·Jira 제목은 **변경 내용을 한국어로 설명**해야 합니다. Jira 키, API·제품명, 함수·파일 이름은 원래 표기를 유지할 수 있습니다. `[S1][기준합의]` 같은 한글 분류만 붙인 영어 제목은 검사에서 거부합니다. 한국어가 들어 있다는 사실만 검사하므로 문장의 의미·가독성은 작성자가 별도로 확인해야 합니다.

```powershell
python tools/title_policy/check.py --kind commit --title "S15P31E109-198: Git과 Jira 제목 한국어 검사"
python tools/title_policy/check.py --kind mr --title "[S15P31E109-234] 함수 위치 이동과 코드 간격 개선"
python tools/title_policy/check.py --kind jira --title "[S1][기준합의] 작업 제목을 한국어로 작성하도록 검사"
python -m unittest discover -s tools/title_policy -p 'test_*.py'
```

## 이 PC의 커밋 자동 검사

```powershell
python tools/title_policy/install.py
```

Git의 공통 hooks 폴더에 `commit-msg` 검사를 설치합니다. 이 PC의 같은 저장소 작업트리에서 영어 커밋 제목은 기본 커밋 절차상 실패합니다. 다른 훅·Git 설정은 유지하고, 기존 `commit-msg`가 있으면 덮어쓰지 않습니다. 훅은 Git으로 자동 배포되지 않으므로 다른 PC에는 별도 설치가 필요합니다. `--no-verify`나 훅 무시 옵션으로 검사를 우회하지 마세요.

PR/MR·Jira는 에이전트가 원격 작성 직전에 같은 검사 명령을 실행해야 합니다. 이 도구가 Jira/GitLab 서버 설정을 바꾸거나 모든 클라이언트의 원격 작성을 차단하는 것은 아닙니다. 저장 후 원격 제목을 다시 확인하고, 재조회할 수 없으면 미확인으로 기록합니다. 과거 커밋 이력·타인 제목·작업 중인 브랜치 이름은 일괄 변경하지 않습니다.
