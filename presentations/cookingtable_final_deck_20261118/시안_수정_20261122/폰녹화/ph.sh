#!/bin/bash
# 폰 조작 도우미. 사용: ph.sh shot <이름> | ui | tap x y | swipe x1 y1 x2 y2 ms | back | key <code>
export MSYS_NO_PATHCONV=1
D=${PHONE_SERIAL:?adb 일련번호를 PHONE_SERIAL에 넣으세요}
DISP=${DISP:-4630947123231501204}
SP="${PHONE_WORK:-$PWD/phone_work}"; mkdir -p "$SP"
case "$1" in
  shot)
    adb -s $D exec-out screencap -p -d $DISP > "$SP/$2.png" && ffmpeg -v error -y -i "$(cygpath -w "$SP/$2.png")" -vf scale=416:-1 "$(cygpath -w "$SP/$2_s.jpg")" && echo "$SP/$2_s.jpg" ;;
  ui)
    adb -s $D shell rm -f /sdcard/ui.xml; rm -f "$SP/ui.xml"; adb -s $D shell uiautomator dump --display $DISP /sdcard/ui.xml >/dev/null 2>&1 || adb -s $D shell uiautomator dump /sdcard/ui.xml >/dev/null
    adb -s $D exec-out cat /sdcard/ui.xml > "$SP/ui.xml"
    PYTHONIOENCODING=utf-8 python -I - "$(cygpath -w "$SP/ui.xml")" <<'EOF'
import re,sys; sys.stdout.reconfigure(encoding="utf-8")
x=open(sys.argv[1],encoding='utf-8').read()
for m in re.finditer(r'<node [^>]*>',x):
    n=m.group(0); t=re.search(r' text="([^"]*)"',n).group(1); d=re.search(r'content-desc="([^"]*)"',n).group(1); b=re.search(r'bounds="([^"]*)"',n).group(1); c='C' if 'clickable="true"' in n else ' '
    if t or d: print(c, b, (t or d)[:40])
EOF
    ;;
  tap) adb -s $D shell input tap $2 $3 ;;
  swipe) adb -s $D shell input swipe $2 $3 $4 $5 $6 ;;
  back) adb -s $D shell input keyevent 4 ;;
  key) adb -s $D shell input keyevent $2 ;;
esac
