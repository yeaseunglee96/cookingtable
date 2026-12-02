# 팀 서버 배포 (k15e109)

목표 주소: `https://k15e109.p.ssafy.io/app/` (카메라 촬영은 https에서만 켜집니다)

서버 네트워크·Nginx 담당은 진미리, API(request-service)·DB 담당은 장효준입니다. 이 폴더는 **예시와 스크립트**이며 서버 설정을 바꾸지 않습니다. 서버 반영은 담당자와 협의 후 진행합니다.

## 1. Nginx (한 번만)
`nginx-cooking-app.conf`를 서버의 443 server 블록에 include 합니다. 예: `/etc/nginx/snippets/cooking-app.conf`로 두고 `include snippets/cooking-app.conf;` 추가 → `sudo nginx -t && sudo systemctl reload nginx`.

## 2. 파일 올리기 (업데이트마다)
```sh
git lfs pull --include="apps/cooking_app/assets/feed/*"
(cd apps/cooking_app && npm ci)
SSH_KEY=~/.ssh/<키 파일> DEPLOY_USER=<계정> sh apps/cooking_app/deploy/deploy.sh
```
- 새 버전을 `/var/www/cooking_app.new`에 올린 뒤 한 번에 교체하고, 직전 버전은 `.old`로 남깁니다.
- 스크립트가 웹 버전을 `dist/`로 빌드(`expo export`, 주소 `/app`)한 뒤 올립니다.
- 휴대폰 앱(Android·iOS) 설치본은 이 스크립트와 별개입니다(EAS 빌드 또는 Expo Go, README 참고).

## 3. 업로드 연결 (API가 뜬 뒤)
앱의 **설정 → 서버로 보내기**에서 API 주소(비워 두면 팀 서버 `/api` 사용)와 계정을 넣고 연결 확인을 누릅니다. 계약은 `services/request-service/MEDIA_API.md`를 따릅니다. 현재 API 제한(영상 60초·720p·32MB·MP4 h264 이하) 때문에 긴 요리 영상은 아직 올라가지 않으며, 앱이 이유를 표시합니다.
