# 웹앱·모집 페이지 기기별 안내(B안) 운영 배포

2026-11-16 15:17 KST(06:17:39 UTC)에 운영 `/app/`과 `/participate/`에 반영했다. 운영 Chrome으로 PC·Android·iPhone 세 기기를 흉내 내 네 페이지씩 열었을 때 콘솔 오류 0, 404 0이었다. 띠는 기기마다 기대한 대로 나오거나 숨었고, 닫은 띠는 새로고침 뒤에도 다시 나오지 않았다. 실제 아이폰 사파리 확인은 박재현·모진성 실기기 QA로 진행 중이다.

## 왜 바꿨나

웹앱(`/app/`)은 PC에서도 화면이 깨지지 않는다. 다만 영상 녹화, 화면을 꺼도 계속 올리기, 분석이 끝났다는 알림은 휴대폰 앱에서만 된다. PC로 들어온 사람은 이를 모르고 막힐 수 있었다. 또 모집 페이지는 아이폰이 아니면 모두 Android로 보았기 때문에, PC 접수 화면의 큰 버튼이 휴대폰용 APK 내려받기였다. 사용자(장효준)가 기기별로 안내하는 B안을 승인했다.

## 기기별 동작

| 기기 | 판별 기준 | 웹앱 `/app/` | 모집 페이지 접수 화면 |
|---|---|---|---|
| PC | 아이폰·Android가 아니고, 터치가 없고, 마우스 같은 정밀 포인터와 hover가 있다. 웹앱은 여기에 창 폭 840px 이상을 더 본다 | 위쪽 띠: "휴대폰에서 더 잘 돼요", 지금 주소의 QR 코드, Android 앱 받기 링크. 닫을 수 있다 | QR 상자("휴대폰으로 이어서 하세요") → 큰 버튼 "이 컴퓨터에서 웹으로 보내기" → 글자 링크 "Android 앱 받기" |
| Android 브라우저 | User-Agent에 Android가 있다 | 위쪽 띠: "앱을 설치하면 화면을 꺼도 뒤에서 분석되고, 끝나면 알림이 와요" + 앱 받기. 닫을 수 있다 | 이전과 같다(큰 버튼 APK, 웹 보내기는 글자 링크) |
| iPhone·iPad | iPhone/iPad/iPod User-Agent, 또는 Mac User-Agent에 터치가 있는 경우(데스크톱 모드 iPad) | 띠 없음. 웹이 정식 경로다 | 이전과 같다(큰 버튼 웹 보내기, APK 없음) |
| 설치형 앱 | `Platform.OS !== "web"` | 띠 없음. 화면 구조도 이전과 같다 | 해당 없음 |

- 닫기는 기기마다 `localStorage`에 남는다(`cooking-device-guide:pc:closed`, `cooking-device-guide:android:closed`). 저장소가 막힌 브라우저에서는 오류 없이 다음 방문에 다시 보인다.
- QR에는 주소의 쿼리와 해시를 뺀 `origin + pathname`만 넣는다. 로그인 링크의 일회용 토큰이 QR에 실리지 않게 하려는 것이다.
- QR은 새 패키지 없이 `apps/cooking_app/src/lib/qrcode.ts`로 만든다. `/app/` 보안 정책(CSP)이 외부 이미지를 막아 외부 QR 서비스를 쓸 수 없다. 모집 페이지의 `qr.js`는 같은 파일을 esbuild로 묶은 것이다. 독립된 파이썬 구현과 데이터·오류 정정 코드워드·형식 비트를 36개 문자열(버전 1~10)에서 비교해 모두 일치했고, 화면에 그린 QR을 OpenCV로 읽어 실제 주소와 같은지도 확인했다.
- 글자 크기는 본문 16px, 제목 18px이다. 닫기 버튼은 44×44 크기이고 화면 읽기 이름은 "휴대폰 안내 닫기"다.

## 함께 실린 master 앱 변경

운영 웹은 818 커밋(e48bb9d758)에 머물러 있었다. 이번 웹은 master(4969f946d4) 위에서 만들었으므로 아래 변경도 웹에 처음 실린다. 839까지는 오늘 APK(앱 코드 c6d6362bef)에 이미 들어 있었다. 852·857은 APK에도 없던 변경이다. 두 변경 모두 앱 안에서만 동작하며 새 서버 API가 필요 없다.

- 838: 아이콘이 있는 버튼의 화면 읽기 이름이 쉼표로 시작하지 않게 했다(C-02).
- 841: 판독 마지막 단계의 끝을 영상 길이로 자르고, 영상 끝 여유를 1초로 통일했다.
- 843: 분석 진행 원이 12시 방향에서 시계 방향으로 채워진다.
- 839: 영상 길이에 비례하는 포인트 화면이 추가됐다. 서버는 11-16 04:28 UTC에 V52로 반영됐다.
- 852: 서버가 거절한 확인 완료를 결과 화면 밖에서도 다시 보낸다.
- 857: 확인 완료 자동 재전송이 후속 답변까지 보내고, 실패한 기록은 간격을 두어 다시 보낸다.
- 825: 단계를 고칠 때마다 되돌리기 하나를 "완료" 옆에 둔다.
- 821·824: 설치형 앱의 알림 포장·알림 아이콘 변경이라 웹 동작은 같다.

852·857이 닿는 결과 화면과 확인 완료 재전송은 로그인과 분석된 기록이 있어야 열린다. 이번 3기기 화면 확인으로는 열 수 없었고, `npm test` 635개(reviewaudit·reviewresend 통합 시험 포함)로만 확인했다.

## 검증

| 항목 | 결과 |
|---|---|
| `npm test` | 배포한 코드(master 4969f946d4 + 이 변경): 635개 통과, 새 시험 13개는 따로 실행해 통과. 병합 직전(master 862 포함, 새 시험 목록 추가): 667개 중 666개 통과·실패 0(1개 건너뜀) |
| `npx tsc --noEmit` | 오류 0 |
| 포장 도구 시험 `tools/test-web-release.py` | 2개 통과 |
| 결과물 참조 검사 `web-release-check.py refs` | 파일 96개. index.html과 번들이 가리키는 `/app/_expo`·`/app/assets` 파일 87개가 모두 있음. 빠진 파일 0, LFS 포인터 0 |
| 운영과 비교 `compare`(배포 전) | 운영 167개 기준: 추가 21, 교체 1(index.html), 그대로 74, 새 결과물에 없지만 남는 파일 92(예전 번들·APK·예전 경로의 글꼴), 해시 이름인데 내용이 바뀌는 파일 0 |
| 배포 후 운영 파일 | 167 → 188개. 이전 파일 중 사라진 것 0, 내용이 바뀐 것 index.html 1개. 새 96개 모두 해시 일치 |
| 모집 페이지 | 운영 `a-participation.js`·`qr.js`·`index.html` 3개 해시 일치 |
| 로컬 3기기 × 4페이지(`/app/`, `/app/explore`, `/app/login`, `/participate/`) | 콘솔 오류 0, 페이지 오류 0, 4xx·5xx 0, 가로 넘침 0. 띠 기대값과 일치. 닫기 뒤 새로고침에도 숨김 유지 |
| 로컬 모집 접수 화면(가짜 로그인 API) | PC: QR + 웹 보내기 큰 버튼 + APK 링크. Android: 큰 버튼 APK. iPhone: 큰 버튼 웹 보내기, APK 없음. PC QR 디코딩이 페이지 주소와 일치 |
| 운영 3기기 × 4페이지(배포 전·후) | 배포 전·후 모두 콘솔 오류 0, 4xx·5xx 0. 배포 뒤 띠 기대값과 일치, 닫기 유지, PC 띠 QR이 운영 주소 `https://k15e109.p.ssafy.io/app/welcome`로 읽힘 |
| 기존 경로 | `/app/recipick.apk` 200, `/participate/` 200, `/legal/privacy`·`/legal/terms` 200(`/legal/`은 원래 색인 파일이 없어 404), `/admin/` 401 |

시작 화면(`/app/` → welcome)에서 아이콘 글꼴을 아직 받지 않은 것(`ionicons=false`)은 배포 전 운영과 같다. 그 화면에 아이콘이 없어 글꼴을 요청하지 않는 것이며, 다른 페이지는 모두 true였다.

증거 파일:

- `manifest-compare.json`, `refs.json`: 배포 전 결과물 검사
- `local-devices.json`, `prod-after-devices.json`: 기기별 측정값
- `devices.py`, `serve.py`, `qrdecode.py`: 3기기 확인 스크립트와 로컬 nginx 대역(가짜 API 포함, 시험 전용)

![운영 PC 둘러보기](prod-pc-explore.png)
![운영 Android 둘러보기](prod-android-explore.png)
![운영 iPhone 둘러보기](prod-iphone-explore.png)
![로컬 PC 모집 접수 화면](local-pc-participate-receipt.png)

## 배포 방법과 되돌리기

- 빌드는 짧은 경로 `C:/w/bp/apps/cooking_app`에서 했다(가장 긴 결과물 경로 145자). `tools/pack-web-release.py`(S15P31E109-827에서 가져옴)로 tar를 만들었고, 96개 모두 바이트가 일치함을 확인했다.
- 서버에서 임시 폴더에 풀어 해시를 확인한 뒤, 두 폴더를 통째로 복사해 백업하고 원본과 같은지 `diff -rq`로 확인했다. 그다음 겹쳐 올렸다(지우는 파일 없음). 새 번들을 먼저 올리고 index.html은 마지막에 바꿨다.
- 백업:
  - `/var/www/cooking_app.bak-863-20261116T061724Z`
  - `/var/www/robotable_participate.before-863-20261116T061724Z`
- 되돌리기(겹쳐 올린 새 파일은 남아도 index.html이 이전 번들을 가리키므로 무해하다):

```sh
sudo cp -a /var/www/cooking_app.bak-863-20261116T061724Z/index.html /var/www/cooking_app/index.html
sudo cp -a /var/www/robotable_participate.before-863-20261116T061724Z/. /var/www/robotable_participate/
# 완전히 같게 하려면: sudo rm -rf /var/www/cooking_app && sudo cp -a /var/www/cooking_app.bak-863-20261116T061724Z /var/www/cooking_app
```

- Nginx 설정은 바꾸지 않았다. APK는 다시 만들지 않았다.

## 저장소와 운영의 차이 (맞출 것)

- 운영 모집 페이지 `index.html`과 `memo.css`에는 master에 없는 S15P31E109-840 수정이 올라가 있다. 바뀐 것은 마감 문구 "화요일(11/17)", `memo.css?v=840.1`, 스크롤 overflow다. 이 수정은 미병합 브랜치 `origin/fix/S15P31E109-840-participate-scroll`에 있다. 이번 배포는 운영 파일을 기준으로 script 줄만 바꿨다(`qr.js?v=863`, `a-participation.js?v=863`). 저장소 `a.html`에도 같은 script 줄만 바꿨으므로, 840을 병합하면 운영과 저장소가 같아진다.

## 남은 일과 위험

- 새 시험 두 파일은 처음에 `package.json` 선점(이예승, 862) 때문에 따로 실행했다. 862 병합 뒤 `npm test` 목록에 넣었고, master(862 포함)를 합친 상태에서 667개 중 666개 통과·실패 0(1개 건너뜀)이다. 운영 웹에는 862(카페 후기 말투)가 아직 실리지 않았다. 862 담당이 웹에 반영할지 따로 정한다.
- 터치 화면이 있는 Windows 노트북은 PC로 보지 않아 띠가 나오지 않는다(보수적 판단).
- 실제 아이폰 사파리와 실제 Android 브라우저 확인은 아직 하지 않았다. 이번 확인은 Chrome의 기기 흉내다.
- S15P31E109-834(`/app/result` 새로고침 문제)는 이번 범위 밖이며 그대로 열려 있다.
