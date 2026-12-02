# 가입 후 활용 동의 로컬 검증 인수

2026-11-12 10:13 KST, Windows 로컬 작업 트리. 기준 원격 커밋은 조율자가 전달한 f6e72a60ad. 운영 서버 호출, 배포 및 유료 호출은 수행하지 않았다.

로그인 완료 뒤 `/usage-consent?next=<앱 내부 경로>`로 이동한다. 서버에서 후기·영상 정책 및 기존 상태를 조회해 미응답과 이전 버전 동의만 선택받는다. 철회 상태와 현 정책 동의는 유지한다. 각 항목은 동의와 비동의 중 명시적으로 선택하며, 비동의는 `withdrawn`으로 기록한다. 전송 결과가 불명확하면 동일 이벤트 ID를 재사용하고, 409는 정책을 다시 불러온다. 요청은 안내를 본 계정의 토큰에 묶인다. 기존 계정 첫 참여 진입은 조율자 후속 작업이다.

다음 화면에 상태 파라미터는 전달하지 않는다. 저장 완료 또는 기존 선택 확인 시 이동하며, 안내 조회 실패에는 사용자가 별도로 '나중에 선택하기'를 누를 수 있다. 이는 보류이며 동의가 아니다. 전송 결과 불명확 시에는 재확인만 허용한다. 참여 기능에서 동의 여부가 필요하면 서버를 재조회해야 한다. 일반 서비스 이용을 동의 여부로 제한하지 않는다.

## 검증

- 10:12 KST, `apps/cooking_app`에서 `npx tsx --test src/lib/participationConsent.test.ts`: 3개 통과. 미응답·이전 정책·철회, 불완전 응답, 복귀 경로를 확인했다.
- 10:13 KST, 같은 위치에서 `npx tsc --noEmit`: 종료 코드 0.
- 최초 테스트 파일 작성 시 잘못된 상대 경로로 실패했다. 경로를 고쳐 위 명령이 통과했다.
- 실제 OAuth/이메일 인증, 네트워크 단절·중복 전송·계정 교체의 UI/HTTP 통합, 모바일 화면, 운영 서버 및 정책 버전 변경 중 전송은 실행하지 않았다. 타입·단위 검사만으로 이 동작들의 실행 성공을 주장하지 않는다.

## SHA-256

- `apps/cooking_app/src/app/login.tsx` AAA5A61444A8696C5E25E3F202804FED4D1B021582546F2876EB8AE011BB506A
- `apps/cooking_app/src/app/auth.tsx` BCA190370C260625528FC27E274AD4B27ABB1B8297714F6D579E6C787DFB8532
- `apps/cooking_app/src/app/usage-consent.tsx` 7D730A92B5F5EFE858909CCF231FBA9FB64D2B9E691F51D39A2210AC962E1191
- `apps/cooking_app/src/lib/participationConsent.ts` E08AB5502A949FBBCFA1EADC65A217CAF6B600638F6625C5B8513990FEC213AE
- `apps/cooking_app/src/lib/participationConsent.test.ts` 1EB05E089C98B3D483CD682A6EEC72B186907446FE198EE3499F024BAFFA23B6

커밋·푸시·Jira 게시와 첫 참여 연결은 조율자 담당이며 이 기록 시점에 완료하지 않았다.

- 10:15 KST, `npm test`: 기존 목록과 reviewaudit, reviewqueue.integration, 참여 동의 시험 포함 207개 통과, 실패 0. package.json SHA-256: 236B13D606E2D1D4E2B3099CBF145B8BDA549B760FEE06766837047D1F4147B5

## 합성 웹 화면 검증 추가

2026-11-12 10:20 KST, Windows Chrome headless와 Playwright, 360×780. 임시 복사본에서 Git LFS 포인터 이미지를 대체한 합성 웹 export를 로컬 `127.0.0.1:18745`에서 제공했다. 인증과 동의 API는 브라우저 라우트에서 모의했으며 그 밖의 외부 요청은 차단했다. `브라우저검증.cjs`를 실행하여 다음을 확인했다.

- 후기 동의·영상 비동의 선택 후 각각 granted와 withdrawn 전송: 통과.
- 첫 POST가 저장된 후 응답 유실: 재확인에서 같은 client_event_id 재전송 후 두 번째 항목을 전송, 통과.
- 첫 POST 409: 새 안내를 다시 불러오며 이후 항목 전송 중단, 통과.
- 정책 조회 후 토큰을 다른 계정으로 변경: 안내를 표시하고 POST 0건, 통과.
- 실제 서버의 정책 문구를 모사하고 CSS zoom 1.3, 가로 360: 문서 너비 360, 가로 넘침 없음. `360큰글씨모사.png`는 이 조건의 캡처이며 실제 Android 글꼴 크기 설정 검증이 아니다. 스크롤이 필요한 긴 화면이다.

첫 임시 export 시 복사 명령의 작업 폴더가 달라 파일을 찾지 못해 새 화면이 포함되지 않았다. 절대 경로로 복사한 후 다시 export하고 위 시험을 실행했다. 실제 OAuth·이메일, 실제 운영 서버, 실제 기기 접근성 및 장애 중 앱 강제종료는 검증하지 않았다. fixture는 이벤트 중복 판정을 서버처럼 구현하지 않아, 동일 ID가 재전송된 사실을 확인한 것이며 서버 중복 처리 자체는 이 시험의 범위가 아니다.
