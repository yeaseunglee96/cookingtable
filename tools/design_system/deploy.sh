#!/usr/bin/env bash
# 디자인 시스템 페이지를 팀 서버 /var/www/design_system/ 에 올린다(https://k15e109.p.ssafy.io/design/, 관리자와 같은 Nginx 비밀번호).
# 이전 판은 /var/www/design_system.bak-<시각>/ 으로 남긴다. 되돌리기: 두 폴더 이름을 바꾼다.
#
#   K15_KEY=<서버 키 파일 경로> bash deploy.sh
#
# 먼저 node tools/build.cjs 로 data.js를 새로 만든다. 키 경로와 비밀번호는 여기에 적지 않는다.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HOST="${K15_HOST:-ubuntu@k15e109.p.ssafy.io}"
: "${K15_KEY:?K15_KEY 에 서버 키 파일 경로를 넣어 주세요}"
FILES=(index.html app.css app.js wire.js data.js assets/fonts/GoogleSansFlex-latin.woff2 assets/fonts/LINESeedKR-Rg.woff2 assets/fonts/LINESeedKR-Bd.woff2 assets/fonts/GoogleSansFlex-OFL.txt
  kits/blogdeck/blogdeck.css kits/blogdeck/blogdeck.js kits/blogdeck/README.md kits/blogdeck/fonts/Pretendard-Regular.woff2 kits/blogdeck/fonts/Pretendard-Bold.woff2 kits/blogdeck/fonts/Pretendard-LICENSE.txt
  kits/blogdeck/example/index.html kits/blogdeck/example/content.js
  kits/progress/progress.css kits/progress/progress.js kits/progress/README.md kits/progress/example/index.html kits/progress/example/example.css kits/progress/example/example.js)
STAMP="$(date +%Y%m%d-%H%M%S)"
TMP="/tmp/design_system-$STAMP"

cd "$HERE"
node --check app.js && node --check wire.js && node --check data.js && node --check kits/blogdeck/blogdeck.js && node --check kits/blogdeck/example/content.js && node --check kits/progress/progress.js && node --check kits/progress/example/example.js
tar -cf - "${FILES[@]}" | ssh -i "$K15_KEY" "$HOST" "mkdir -p '$TMP' && tar -xf - -C '$TMP'"
ssh -i "$K15_KEY" "$HOST" "set -e
  sudo chown -R root:root '$TMP'; sudo find '$TMP' -type d -exec chmod 755 {} +; sudo find '$TMP' -type f -exec chmod 644 {} +
  if [ -d /var/www/design_system ]; then sudo mv /var/www/design_system /var/www/design_system.bak-$STAMP; fi
  sudo mv '$TMP' /var/www/design_system
  ls -d /var/www/design_system.bak-* 2>/dev/null | sort | head -n -3 | xargs -r sudo rm -rf"
echo "올림: /var/www/design_system ($STAMP)"
