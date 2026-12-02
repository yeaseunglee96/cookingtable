# CI/CD 제안 (보관 — CI는 켜지 않음)

담당: 진미리. 근거: 장효준 -194 인계 문서("네트워크와 CI/CD는 진미리의 자율 범위"). 상태: **CI는 보류, 수동 배포 계정만 설치.**
초안 파일 `gitlab-ci.draft.yml`은 저장소 루트가 아니어서 실행되지 않는다.

## 현재 결정 (2026-10-29)

- **CI는 당분간 쓰지 않는다.** 장효준 결정: 팀 서버(vCPU 4개·GPU 없음)에서 빌드·시험을 돌리면 운영 중인 auth·request·app 서비스에 부담이 간다. 빌드는 각자 PC에서 하고 결과물만 올린다(request-service도 같은 방식). 서버를 늘리거나 빌드 전용 러너가 생기면 이 초안을 다시 꺼낸다.
- **서버에 러너·자동 파이프라인 없음** 확인: gitlab-runner 미설치, 프로젝트 파이프라인은 모두 `skipped`.
- **`/app` 수동 배포 계정은 설치했다.** 예승님이 미리 PC를 거치지 않고 직접 배포하도록, `server/k15e109-deploy-web`을 `/usr/local/sbin`에 설치하고 `deploy` 계정을 만들었다.
  - sudoers는 이 스크립트 한 줄만 허용한다(`/etc/sudoers.d/k15e109-deploy`).
  - `authorized_keys`는 root 소유이고, 받은 공개키를 `restrict,command=...`로 등록해 웹 묶음 교체·되돌리기만 된다.
  - 확인한 것: 시험 11개 통과(WSL), 서버에서 SHA가 아닌 요청 거부, 다른 sudo 거부, 운영본 유지.
  - 아직 등록된 키는 없다(예승님 공개키 대기).
- 같은 계정은 나중에 CI 배포 버튼에도 그대로 쓴다. 그때 Maintainer가 키를 protected·masked 변수로 넣는다.

## 쉽게 말하면

코드를 push하면 GitLab이 대신 **테스트하고(CI)**, 통과한 코드를 **서버에 올리는(CD)** 자동화다. v2는 지금 master에 실제로 있는 세 가지에 맞췄다.

- 효준님 API(`services/request-service`)와 예승님 앱 서비스(`services/app-service`)는 push마다 **테스트만** 한다.
- 요리기록 앱 웹(`apps/cooking_app`)은 master에서 **버튼 한 번으로 `/app/`에 배포**한다. 지금은 예승님이 병합할 때마다 진미리가 손으로 올리고 있다(10/27~28에 3번).
- 연구 push(영상·라벨·실험)에는 아무것도 돌지 않고, CI는 연구 영상(LFS)을 받지 않는다.

## v1(10/26)에서 바뀐 것

| | v1 자리표시자 | v2 (2026-10-28 master 기준) |
|---|---|---|
| API 폴더 | `services/api/` | `services/request-service/`, `services/app-service/` |
| 빌드 | Gradle · Java 21 | Maven wrapper · Java 17 · Spring Boot 4.1 |
| 서버 실행 | Docker 이미지 | systemd + jar (10/27 결정, Docker 없음) |
| 배포 대상 | API | 요리기록 앱 웹 `/app/` 먼저. Spring 서비스는 효준님 배포 절차가 정해진 뒤 |

## 흐름

```text
push (서비스 폴더가 바뀐 경우만)
  → request_service:test / app_service:test   ./mvnw verify (내장 PostgreSQL로 통합 시험)
  → cooking_app:test                           npm ci · npm test · tsc
master에 병합되면
  → services:jar                               jar 두 개를 7일 보관(배포는 아직 손으로)
  → cooking_app:web                            피드 영상 4편(28MB)만 LFS로 받고 expo export → 묶음 파일
master에서 사람이 버튼을 누르면
  → cooking_app:deploy                         SSH로 묶음을 서버에 보냄 → k15e109-deploy-web가 검사 후 교체
                                               → https://k15e109.p.ssafy.io/app/ 200 확인
```

## 배포 키를 안전하게 쓰는 방법

GitLab에 서버 키를 넣으면 키가 새어 나갔을 때가 문제다. 그래서 키가 **한 가지 일만** 하게 묶는다.

- 서버에 `deploy` 계정을 따로 만들고, 그 키는 `authorized_keys`에서 `restrict,command="sudo /usr/local/sbin/k15e109-deploy-web ..."`로 고정한다. 키로 접속해도 셸이 열리지 않고, 포트 전달도 안 되고, 웹 묶음 교체만 할 수 있다.
- sudo도 그 스크립트 하나만 허용한다. 스크립트는 받은 버전 값(커밋 SHA 형식만), 크기(200MiB 이하), 내용(`index.html` 있음, 소스맵·심볼릭 링크 없음)을 검사하고 나서만 교체한다.
- 교체는 기존 `deploy.sh`와 같다. 옆에 풀고 한 번에 이름을 바꾸며, 이전 판은 `.old`로 남긴다. `k15e109-deploy-web rollback`으로 바로 되돌린다.
- GitLab 쪽 키·서버 지문은 Maintainer가 **protected·masked 변수**(`DEPLOY_WEB_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`)로 넣는다. 저장소·채팅에는 넣지 않는다. 서버 지문을 확인하지 않는 옵션(`StrictHostKeyChecking=no`)은 쓰지 않는다.

## 확인한 것 (2026-10-28)

| 항목 | 결과 |
|---|---|
| `server/test_deploy_web.sh` (WSL, 서버·root 없이) | **11개 모두 통과**: 정상 교체·`.old` 보관, SHA가 아닌 값·인자 없음·짧은 SHA 거부, 소스맵·심볼릭 링크·`index.html` 없는 묶음 거부, 거부해도 운영본 그대로, 되돌리기 |
| 초안 YAML 구조 | YAML로 읽힘, 작업 6개(`request_service:test`, `app_service:test`, `services:jar`, `cooking_app:test`, `cooking_app:web`, `cooking_app:deploy`) |
| GitLab CI 문법 검사(CI Lint, 2026-10-28) | **통과**: 프로젝트 CI Lint API에 커밋 `943fb9ac6`의 초안을 넣음 — `valid: true`, 오류·경고 0, 작업 6개를 GitLab이 인식(test 3 · build 2 · deploy 1). 검사만 했고 파이프라인은 만들지 않음 |
| 실제 파이프라인 실행 | 미실행(초안이라 켜지 않음) |

## 정해야 할 것

| 질문 | 제안 | 누가 |
|---|---|---|
| 켜는 범위 | 1단계: 테스트 작업 + `/app/` 배포만. Spring 배포는 2단계 | 팀 |
| 배포 키 등록 | Maintainer가 protected·masked 변수 2개 등록 | Maintainer |
| 서버 `deploy` 계정·스크립트 설치 | 위 방식대로 진미리가 설치(서버 변경이라 팀 확인 뒤) | 진미리 |
| Spring 서비스 배포 | systemd 단위·DB 계정·마이그레이션 절차가 정해지면 같은 방식(한 가지 일만 하는 키)으로 추가 | 장효준·진미리 |
| 공용 러너 사용량 | 테스트가 무거워지면(내장 PostgreSQL) 시간 확인 | 진미리 |

## 켜기 전 확인할 것

- 연구 폴더만 바꾼 push와 새 브랜치에서 파이프라인이 생기지 않는지(`workflow: rules`, `compare_to: master`)
- CI 작업이 연구 영상을 받지 않는지(`GIT_LFS_SKIP_SMUDGE=1`, 앱 피드 4편만 `--include`)
- 내장 PostgreSQL 시험이 root가 아닌 사용자로 도는지(PostgreSQL은 root 실행을 거부한다 — 첫 실행에서 확인)
- 배포 작업이 master·수동에서만 보이는지
- 같은 SHA를 손으로 올린 판과 CI가 올린 판이 같은지(첫 배포 때 `/app/` 파일 해시 비교)
