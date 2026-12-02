# 사람 평가 반복 요청 검증

2026-11-12 10:42~10:49 KST, Windows x64. 기준 HEAD `dd1b033104c08f22b745447743e7e087ecc73e43` 위 미커밋 변경이다. 이 시험은 합성 자료이며 사람 평가, 학습 동의 또는 `reviewed:true`를 만들지 않는다. 자동 모델 호출과 학습 데이터 내보내기는 수행하지 않았다.

## 결과

- 실제 앱 큐를 모의 의존성으로 번들한 `node --test tests/repeatrequest.integration.test.cjs tests/reviewqueue.integration.test.cjs`: 10/10 통과. 두 번의 재요청, 결과 보존, 응답 유실 동일 ID, 계정 전환 차단, 완료 후 새 검수 연결 및 기존 수정 이력 회귀를 검증했다. `npx tsc --noEmit` 종료 0.
- `http.cjs`는 실제 `reviewqueue.ts`와 로컬 Spring `LocalReviewRun`, 임시 PostgreSQL 16.13/V35를 사용한다. 두 차례 재요청 및 세 결과 연결, 각 대기 상태, 응답 유실 뒤 동일 본문 HTTP 201→200, 다른 계정 전송 차단, 원본 단계 불변, 서버 결과 `video_match=unverified`를 확인했다. 최종 코드에서 10:48 재실행 종료 0이며 요청·응답은 `http-result.json`이다. 최초 요청 입력은 fixture 코드로 생성했다.
- `ui.cjs`는 실제 `result.tsx`와 `ReviewFeedback.tsx`를 렌더링하되 상태·큐·다수 컴포넌트와 버튼을 모의한다. Chrome에서 아쉬워요 답변 뒤 별도 요청 버튼, 빈 사유 제출 비활성, 사유 입력·요청 뒤 이전 결과를 유지한 대기 문구를 확인했다. 최초 의견 화면의 빈 입력 비활성과 사유 입력 후 두 선택 활성화도 확인했다. 이 시험은 실제 버튼 크기·폰트·360px 화면·기기·실제 네트워크를 검증하지 않는다.

## 재현과 한계

저장소 루트에서 `node docs/handoffs/S15P31E109-574/qa-repeat-request-20261112/ui.cjs`를 실행해 `127.0.0.1:18974`를 연다. HTTP 시험은 `services/app-service/src/main/resources/application.properties`의 loopback 설정과 포트가 비어 있는지 확인한 후, `services/app-service`에서 JDK 17로 `./mvnw.cmd test-compile exec:java -Dexec.mainClass=com.robotable.app.LocalReviewRun -Dexec.classpathScope=test`를 실행한다. `REVIEW_FIXTURE_READY` 뒤 루트에서 `node docs/handoffs/S15P31E109-574/qa-repeat-request-20261112/http.cjs`를 실행한다. 매번 새 임시 DB가 필요하다. 두 서버는 이 시험에서 실행한 프로세스에만 Ctrl+C를 보냈으며 18974, 18975, 54470의 LISTEN이 없음을 확인했다. 운영 DB·실제 인증·실제 사용자·실기기·배포는 미검증이다.

실패 이력: 합성 화면 첫 빌드는 esbuild 별칭의 상대 경로 해석 실패, 다음 빌드는 모의하지 않은 UI 의존성의 JSX 파싱 실패였다. 하네스의 별칭과 UI 대체를 고쳐 통과했다. 두 차례 편집 명령은 작업 디렉터리 상대경로 오류로 파일을 수정하지 못했으며 경로를 정정했다. 이 실패는 제품 동작 실패로 판정하지 않는다.

## 소스 SHA-256

- `result.tsx`: `83767ecd3945c09fdbaf156d3057a858d18563283c0a640d0b7ca6df6a1eeB2c`
- `ReviewFeedback.tsx`: `d83263414175e0ce4cfb87ee196195f910c6c701103fd860f258955d09467dce`
- `reviewqueue.ts`: `0c9f28f399503795cdbcff863e818f1c4e647accee746660f2d30bd3e50eacb5`
- `reviewaudit.ts`: `66600b80b7c6cc32185828d008164b4c3254db8fdd1b8014ad9ace3a2cd18e8d`
- `repeatrequest.integration.test.cjs`: `9228026e872ecea5bb82f3fdcbd53a47b4ab403fc039452dff3ade24ee1f822f`
- `http.cjs`: `e31780c14c8c3277b8f675e2723d5c430566ee7855889c7702bd33479b3fbda2`
- `ui.cjs`: `f0cad54b182d8d525010209aa2f5f96a41594ce751ad4857c878f316aba1a876`
- `ReviewApi.java`: `136a265255d3c1fd775be48e4c1f0027d92e170ab79af60eddf4e821a48a7334`; `LocalReviewRun.java`: `b2f60da9ff7b9421780c4c7dff192f87ec842228aeee93cf210e8b67ceba2900`.

조율 담당자가 새 테스트를 package 스크립트에 등록하고 전체 `npm test` 210건 및 `npm run typecheck` 통과를 확인했다. 실제 버튼·360px·기기 화면 추가 검증과 운영 검증은 남아 있다.

`status.json`과 `중단된구현.patch.json`은 범위 확인 전 중단 시점의 보존 자료다. 사용자가 학습 환류만 제외하고 사람 평가는 유지한다고 확정해 재개했으며, 현재 결과는 이 문서와 HTTP 증거를 따른다.
