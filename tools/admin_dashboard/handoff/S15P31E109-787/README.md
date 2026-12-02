# 대시보드 기존 인증으로 모집 관리 연결

기존 `/admin/` Basic 인증을 통과하면 추가 Google 로그인 없이 신청자 이름·전화번호와 모집 상태를 조회하고 우수 선정·취소를 사용할 수 있게 준비했습니다. 운영 서버 반영은 조율 세션이 수행합니다. 이 기록은 배포 완료나 실제 신청자 조회 성공을 뜻하지 않습니다.

## 요청과 권한 경계

| 브라우저 경로 | 허용 동작 | 서버 내부 경로 |
| --- | --- | --- |
| `/admin/api/participation` | GET | `/internal/dashboard/v1/participation` |
| `/admin/api/participation/selections/{UUID}` | POST·DELETE | `/internal/dashboard/v1/participation/selections/{UUID}` |

Nginx가 각 경로에서 기존 htpasswd로 Basic 인증을 검사합니다. 그 뒤 브라우저의 요청 헤더를 버리고 서버 파일의 키·실제 `$remote_user`·Origin·콘텐츠 형식만 다시 넣습니다. 내부 endpoint는 loopback 연결, 키의 일정 시간 비교, 단일 Basic 사용자 헤더를 확인합니다. 선정·취소에는 정확한 사이트 Origin과 JSON도 요구합니다. 직접 공개된 내부 경로와 임의 API 경로는 Nginx에서 404입니다.

기존 `/api/app/v1/admin/participation`과 Caller의 ADMIN JWT 검사는 수정하지 않았습니다. 서버 키는 다른 API의 관리자 토큰으로 쓸 수 없습니다. 개인정보 복호화·폐기, 선정 상한·중복 처리·거래·감사 기록은 기존 ParticipationAdmin bean에 위임합니다. 감사 주체는 Google 사용자를 가장하지 않는 `dashboard-basic:<Basic 사용자>`입니다.

## 검증

- Docker Java 17 / Maven 3.9.11에서 신규 보안·설정 11개와 기존 ProdJwt 7개 통과. 키 없음·위조·중복, 외부 peer의 X-Forwarded-For 위조, actor 위조, 외부 Origin, Origin 없는 변경, JSON 외 변경, 공개 ADMIN 경로 우회 거부를 확인했습니다.
- 실제 Nginx 컨테이너와 합성 upstream의 4개 검증 통과. Basic 없음/오류 거부, 위조 헤더 교체, Authorization/Cookie 제거, Set-Cookie 차단, no-store, 선정·취소 JSON/Origin/UUID 전달, 임의 경로·메서드 차단을 확인했습니다. 생성한 컨테이너만 정리했습니다.
- 프론트 기존 검증 통과. 갱신 토큰 요청·Bearer 헤더 없이 단일 Basic 보호 경로를 조회하며, 기존 표시·선정 5명 상한과 실패 시 연락처 비표시를 확인했습니다.
- 독립 읽기 전용 보안 검토에서 차단할 인증 우회를 찾지 못했습니다. 이는 운영 보안 점검이나 사람의 승인으로 해석하지 않습니다.
- 기존 mvnw의 Maven 배포 체크섬 검사는 이 PC에서 실패했습니다. 검사나 저장소 wrapper를 끄지 않고 공식 Maven 컨테이너를 사용했습니다.

테스트는 합성 키·신청자와 격리 컨테이너만 사용했습니다. 실제 Google 로그인·신청자 개인정보 조회·운영 DB 변경·유료 모델 호출은 하지 않았습니다. 운영 Nginx와 app-service의 실제 조합은 아래 인수 절차에서 별도로 확인해야 합니다.

## 운영 후보의 소스

현재 작업 폴더의 예전 app-service JAR를 배포하지 마세요. `build_candidate.py`는 조율 세션이 확인한 운영 소스 `a2f8e2a677accc934a84653b1c429cf38b024292`에서 **services/app-service만** 임시 폴더에 추출하고 새 DashboardParticipation 클래스·검증 클래스만 더해 테스트·package합니다. 이 소스의 서비스 바이트는 운영 JAR 빌드 직전 `78871dff4c`와 같다는 조율 확인을 받았습니다. 전체 worktree는 만들지 않습니다. 결과 경로·JAR SHA-256·소스 및 overlay 해시는 후보 폴더의 `candidate.json`으로 확인합니다.

이 작업의 Git 브랜치는 별도 origin/master 기준의 변경만 담습니다. 후보 JAR의 운영 기준과 MR 기준은 다르므로 같은 HEAD에서 JAR를 만들었다고 표현하지 않습니다. DB 마이그레이션은 없습니다.

## 운영 담당자의 반영 순서

1. 현재 JAR·환경 파일·Nginx 설정·recruitment.js를 owner-controlled 백업으로 보존합니다. 다른 세션의 27B 설정·DB·작업지도 파일을 바꾸지 않습니다.
2. Linux 서버에서 이 폴더의 `prepare_server_key.py`를 sudo로 실행합니다. `/etc/robotable-dashboard/participation.key`는 root:robotable-app 0640, 전용 디렉터리는 0750입니다. Nginx용 `/etc/nginx/snippets/robotable-dashboard-participation-key.conf`는 root 0600입니다. 키는 로그·터미널·채팅·Git·정적 폴더에 출력하지 않습니다. 기존 키가 있으면 재사용합니다.
3. 기존 `/etc/robotable-app/app-service.env`의 다른 값을 보존하며 다음 두 설정만 추가합니다. `APP_AUTH_MODE=prod-jwt`와 기존 JWT 설정은 유지합니다.

```text
APP_DASHBOARD_KEY_FILE=/etc/robotable-dashboard/participation.key
APP_DASHBOARD_PUBLIC_ORIGIN=https://k15e109.p.ssafy.io
```

4. 전달한 후보 JAR의 SHA-256을 확인하고 기존 서비스 절차로 app-service에 반영합니다. app-service는 계속 `127.0.0.1:8010`에만 바인딩합니다. 기존 health와 783 분석 흐름을 확인합니다. 키 미설정이면 내부 경로는 503으로 닫히며 기존 앱은 유지됩니다.
5. 저장소의 `k15e109-dashboard-participation.conf`를 서버의 동명 snippet으로 설치하고 기존 HTTPS server 블록에 include를 한 번 추가합니다. 기존 `/admin/` Basic과 `k15e109_admin` rate zone은 보존합니다. private 키 include가 먼저 준비돼 있어야 합니다. `sudo nginx -t`가 성공한 뒤 운영 담당자가 reload합니다. `nginx -T`는 private 헤더 내용을 출력하므로 도구 로그·채팅으로 실행하지 않습니다. 포트·방화벽·JWT 권한은 넓히지 않습니다.
6. **정적 파일은 recruitment.js 하나만** 현재 운영 대시보드 snapshot에 교체합니다. 운영의 새 작업지도·글꼴·data 파일을 옛 master의 파일로 덮지 않습니다. 새 프론트와 프록시가 모두 준비된 뒤 `/admin/#/recruitment`를 새로 읽습니다.
7. Basic 없는 API 요청 401, 임의 내부 공개 경로 404, 기존 `/api/app/` JWT 없는 요청 거부를 확인합니다. 기존 Basic 인증 브라우저에서 추가 Google 로그인 없이 모집 조회가 되는지 확인하되 신청자 연락처나 서버 키를 캡처·로그로 남기지 않습니다. 선정·취소는 운영 담당자가 실제 근거를 검토한 경우에만 수행합니다. 테스트 목적으로 실제 신청자를 선정하거나 취소하지 않습니다.

## 복귀와 제한

실패하면 정적 파일·Nginx include·JAR를 기록한 백업으로 되돌립니다. 새 키 파일은 임의 삭제하지 않고 owner-controlled 보존합니다. DB 복원이나 데이터 삭제가 필요한 변경은 없습니다. 앱 공개 JWT 경로는 계속 유지됩니다. 키 교체는 Nginx와 app-service를 일관되게 재설정해야 하며 중간에는 거부되는 것이 정상입니다. 사용자가 공유 Basic 계정을 쓰면 감사 이력도 그 공유 계정 단위이므로 개인별 식별로 해석하지 않습니다.

## 용어 설명

- 내부 프록시: 브라우저 대신 인증된 Nginx가 loopback 서버에 허용된 요청만 전달하는 경로입니다.
- Origin: 변경 요청이 시작된 사이트의 주소입니다. 서버가 지정된 대시보드 사이트와 정확히 같은지 검사합니다.
- overlay: 검증된 운영 서비스 소스에 이번 새 클래스만 추가한 것입니다. 기존 27B 서비스 변경을 되돌리지 않기 위해 사용합니다.

## 2026-11-16 이어받기와 운영 상태

- 이 브랜치를 최신 master(6ce739c979) 위로 다시 쌓았다. 충돌 없음. 이 PC에서 `mvnw test`로 `DashboardParticipationTest` 11개·`ProdJwtTest` 7개 통과.
- 운영 서버 확인(값은 출력하지 않음): 키 파일 `/etc/robotable-dashboard/participation.key`, Nginx 키 snippet, `app-service.env`의 `APP_DASHBOARD_KEY_FILE`·`APP_DASHBOARD_PUBLIC_ORIGIN`, 사이트 설정의 `k15e109-dashboard-participation.conf` include가 이미 있다. 운영 snippet은 저장소 파일과 SHA-256이 같다.
- 빠진 것은 app-service JAR 하나다. 11/16 03:03(UTC)에 다시 배포된 JAR에는 `DashboardParticipation`이 없어 내부 경로가 404다. **master의 app-service를 다시 배포하면 켜진다.**
- 그 사이에 화면이 막히지 않도록 `recruitment.js`는 대시보드 인증 경로가 404·502·503이면 예전 앱 운영자 로그인 경로로 한 번 더 시도한다. 401·403에서는 넘어가지 않는다. JAR 배포 뒤에는 첫 요청에서 끝난다.
