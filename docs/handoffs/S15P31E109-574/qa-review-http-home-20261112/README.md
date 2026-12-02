# 합성 검수 버튼과 격리 서버 접수 QA

2026-11-12 19:02~19:06 KST, Windows x64, Chrome 360×780, Node 24.14.0, Java Temurin 21.0.10, 임시 PostgreSQL 16.13. 앱·서버 시험 기준 `e5d7ae17d205ec7700b9515c5bdbf300384ec26a`; 이후 `c52b66fb95`까지 앱·서버 `src` 변경이 없음을 확인했다. 판독·소유자·단계는 합성 fixture이며 외부 모델과 운영 서버를 사용하지 않았다.

## 실제 웹 화면에서 격리 HTTP까지

Expo 웹과 로컬 프록시(127.0.0.1:18974), Spring(127.0.0.1:18975), 독립 embedded PostgreSQL(V40)을 연결했다. 프록시는 `/api/app/v1/`만 이 Spring으로 전달하고 나머지 `/api/`와 가짜 영상은 404를 돌려줬다. Chrome에서 HTTPS와 운영 호스트를 차단했다. 인증은 합성 `X-Owner-Id` dev-header이고, 브라우저의 실제 AsyncStorage 웹 저장과 앱 `appsvc`·`reviewqueue`를 사용했다. 영상은 재생할 수 없는 가짜 URL이다.

| 사용자 동작 | 로컬 HTTP와 서버 확인 | 화면 |
|---|---|---|
| 두 단계 무수정 `모두 맞아요` | 검수 생성 201, 이벤트 201; owner GET에서 `accepted_unchanged` 1건 | 서버 접수 문구. [화면](accepted-ui.png) |
| 1단계 `재료 손질`을 `양파 손질`로 수정 후 `수정한 내용이 좋아요` | 새 검수·revision·이벤트 각각 201; owner GET에서 `corrected`, `label_change` revision 1개와 이전 검수 연결 확인 | 서버 접수 문구 |
| 이유를 입력하고 `이유와 함께 다시 나누기 요청` | 새 검수 201, `dissatisfied`와 `relabel_requested` 각각 201; owner GET에서 요청이 해당 의견을 참조하고 이전 수정 검수에 연결됨 | 접수됐으나 완료가 아니라는 문구. [화면](relabel-ui.png) |

재라벨은 요청 접수만이다. 새 판독 결과를 만들거나 모델을 호출하지 않았다. HTTP 상태는 프록시 관찰이며 이벤트 종류·연결은 별도 owner GET 응답으로 대조했다. 화면·전송은 진짜 웹 앱이지만 합성 사용자와 개발 인증이지 OAuth·물리 기기·운영 환경이 아니다.

첫 시도는 fixture의 `postVer`를 빠뜨려 서버에 저장된 `fixture`와 다르게 `unknown`을 보내 초안 POST가 409였고, 화면은 기기 보관·접수 미확인을 표시했다. 후처리 버전을 맞추고 새로운 판독 fixture 578로 시도해 위 결과가 나왔다. 테스트 데이터 불일치로 분류하며 원시 실패를 제품 결함이나 접수 성공으로 세지 않는다. 사용한 격리 origin의 브라우저 저장소에 합성 초안·서비스 설정·큐가 남는다.

## 오프라인 재시도: 실제 큐와 HTTP 서버

[run.cjs](run.cjs)는 실제 `reviewqueue.ts`를 번들하고 저장소·인증/전송 어댑터를 모의해 같은 격리 Spring에 연결한다. 세 개의 합성 판독에서 수락, 라벨 수정, 의견과 재라벨 요청을 각각 수행했다. 수락 요청 전 모의 오프라인 오류를 주입했을 때 HTTP 전송은 0건이었고 오류가 반환됐다. 연결을 복구해 같은 저장 큐를 다시 전송하자 완료됐다. 4종 이벤트 `accepted_unchanged`, `corrected`, `dissatisfied`, `relabel_requested`가 각 201이며 서버 GET에서 세 검수의 이벤트와 수정 revision 1개를 확인했다. 총 HTTP 21건, assertion 종료 0. 이 회차는 브라우저·실제 기기 저장소의 네트워크 단절 시험이 아니며, 응답 유실 뒤 같은 ID 201→200 시험은 [기존 별도 근거](../../S15P31E109-573/backend/qa-local-review-e2e-20261112/README.md)다.

## 재현과 범위

1. `services/app-service`를 새 임시 폴더에 `target` 제외 복사한다. JDK 17 이상에서 Maven offline `./mvnw.cmd -o test-compile exec:java '-Dexec.mainClass=com.robotable.app.LocalReviewRun' '-Dexec.classpathScope=test'` 실행 후 `REVIEW_FIXTURE_READY`를 기다린다. 기존 target의 과거 migration 잔존물을 사용하지 않는다. 두 실행은 각각 새 embedded DB를 사용했다.
2. 저장소 루트에서 `node docs/handoffs/S15P31E109-574/qa-review-http-home-20261112/run.cjs`를 실행한다. 573·580·576 판독을 쓰므로 이미 사용된 DB를 재사용하지 않는다.
3. 별도의 새 fixture 서버를 시작하고 `apps/cooking_app`에서 `npm run web -- --host localhost --port 19076`, 저장소 루트에서 `node docs/handoffs/S15P31E109-574/qa-review-http-home-20261112/ui-proxy.cjs`를 실행한다. 격리 브라우저에서 외부 요청을 차단하고 `http://127.0.0.1:18974/fixture`를 열어 화면을 조작한다. proxy는 서버 seed와 일치하는 판독 578·후처리 버전 `fixture`를 사용한다. 기존 브라우저 origin 데이터와 섞이지 않도록 별도 프로필을 사용한다.
4. 종료 시 이번 시험의 세 프로세스에만 Ctrl+C를 보냈고 포트 18974·18975·19076 및 두 번째 임시 DB 포트 63533에서 LISTEN이 없음을 확인했다. 첫 서버와 DB(52723)도 종료 확인했다.

서버 소스는 `target` 제외 사본 `C:\Users\rlead\AppData\Local\Temp\robotable-review-http-67683a9d5cd045db85e72c99ee191f26`에서 실행했다. SHA-256: `reviewqueue.ts` `dbc6fc26b281d88828ec4c86c255ce783acb5daff065d8829e456aafea43af0b`; `ReviewApi.java` `04ba4d8a0fb03e1d273fc0ec7c5bc48c54c68529d15af4bb35c8b5d441ccb201`; `LocalReviewRun.java` `b2f60da9ff7b9421780c4c7dff192f87ec842228aeee93cf210e8b67ceba2900`; `run.cjs` `f3e1d6f2bf7a14e3d9aee74ef5af9a41eccb7dd515890ae9b66b0d62dd5d4006`; `ui-proxy.cjs` `af13d63194400adbbd298f11f453f5d20be709eedd8e36a766e424e648900a32`. 첫 웹 서버 재기동 시 JAVA_HOME에 슬래시 형태를 쓴 실행이 실패했고 Windows 경로 형태로 정정해 시작했다.
