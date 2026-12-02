#!/bin/sh
# S15P31E109-839 시안 PNG 만들기: 요소 4개 × 안 3개 = 12장(390×844 화면, 2배 해상도) + 요소별 비교표 4장.
# 사용: sh render.sh   (Chrome 필요. 결과는 이 폴더에 덮어쓴다)
set -e
cd "$(dirname "$0")"
CHROME="${CHROME:-/c/Program Files/Google/Chrome/Application/chrome.exe}"
HERE="$(cygpath -m "$PWD" 2>/dev/null || pwd)"
shot() { "$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 --window-size="$3" --screenshot="$HERE/$1" "file:///$HERE/$2" >/dev/null 2>&1; }
for el in summary row note apply; do
  for v in A B C; do
    case $el in
      summary) qs="summary=$v&row=A&note=B&apply=C" ;;
      row)     qs="summary=A&row=$v&note=B&apply=C" ;;
      note)    qs="summary=A&row=A&note=$v&apply=C" ;;
      apply)   qs="summary=A&row=A&note=B&apply=$v" ;;
    esac
    shot "$el-$v.png" "mockup.html?$qs&focus=$el" 390,844
  done
  shot "compare-$el.png" "compare.html?el=$el" 1290,1040
done
