"""현재 PC의 Git 공통 hooks에 한국어 커밋 제목 검사만 설치합니다."""
from pathlib import Path
import shlex
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
hooks = Path(subprocess.check_output(['git', 'rev-parse', '--path-format=absolute', '--git-path', 'hooks'], cwd=root, text=True).strip())
hook = hooks / 'commit-msg'
marker = '# robotable-korean-title-policy'
if hook.exists() and marker not in hook.read_text(encoding='utf-8'):
    raise SystemExit('기존 commit-msg 검사가 있어 덮어쓰지 않았습니다. 기존 검사와 연결해야 합니다.')
checker = hooks / 'title_check.py'
if checker.exists() and not checker.read_bytes().startswith(b'"""Git'):
    raise SystemExit('동일 이름의 기존 검사 파일이 있어 덮어쓰지 않았습니다.')
hooks.mkdir(parents=True, exist_ok=True)
checker.write_bytes((Path(__file__).parent / 'check.py').read_bytes())
python = shlex.quote(sys.executable.replace('\\', '/'))
hook.write_bytes(('#!/bin/sh\n' + marker + '\nexec ' + python + ' "$(dirname "$0")/title_check.py" --kind commit --file "$1"\n').encode())
hook.chmod(hook.stat().st_mode | 0o111)
print('한국어 커밋 제목 검사 설치: ' + str(hook))
print('기존 다른 훅과 core.hooksPath 설정은 유지했습니다.')
