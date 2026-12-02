# 평가 영상과 신청의 저장 지연 보호 QA

## 결과와 남은 작업

2026-11-12 15:20 KST 기준 합성 시험 264개가 통과했다. 저장이나 영상 읽기가 제한 시간 내 끝나지 않으면 화면에 안내하지만, 실제 작업이 끝날 때까지 같은 기록에 새 작업을 실행하지 않는다. 늦은 작업은 다음 업로드·신청 단계로 진행하지 않는다. 실제 화면, 기기, 서버 및 운영 환경 검증은 하지 않았다. 이 변경은 고정 APK `ebd1`에 포함되지 않는다.

확정 응답 `screened_out`의 장부는 현재 보존되어 수정 후 새 신청까지 막을 수 있다. 이번 마디의 미완료 기능이다. 후속 서버 v1 연동에서 당시 `request_id`, `step_revision` 등 입력 지문을 보존하고, 입력 변경과 사용자의 명시적인 새 신청을 구분해야 한다. 같은 입력의 중복 신청은 계속 막는다.

## 범위와 복구

- 저장 장벽 기준 커밋 `82efe3e23c`; 시험 당시 HEAD `2d1270cea8c970fed33824daeb348d39ca6bf8d1`. 다른 담당자의 서버 변경은 이 QA 범위에 포함하지 않았다.
- 기록별 실행 장벽은 시간 초과 후에도 실제 비동기 작업 종료까지 유지된다. 조건부 저장은 기록 삭제·변경을 감지하며 다른 기록을 되돌리지 않는다. 저장 검증은 직렬화된 실제 저장소 읽기와 예상 상태를 사용한다.
- 업로드 pending은 저장 확인 전 제거하지 않는다. 상태 조회나 저장이 늦으면 기존 요청의 저장을 다시 확인하며 전송을 반복하지 않는다.
- 신청 장부는 `prepared`, `started`, `confirmed`와 소유자·모집·기록·동작 ID를 보존한다. 이 실행에서 POST가 시작되지 않았음을 확인한 경우에만 장부를 정리한다. POST 이후 응답 유실은 결과 불명으로 남고 자동 재전송하지 않는다. 확정된 결과 장부는 보존한다.
- 비동기 장부 저장 뒤 POST 직전 계정 토큰과 화면 세대를 다시 확인한다. 모집 전환과 StrictMode cleanup/setup으로 오래된 결과가 현재 화면을 덮거나 후속 POST를 실행하지 않도록 한다.
- 기존 `started` 또는 protocol 없는 장부는 후속 서버가 v1을 지원하더라도 legacy 결과 불명으로 해석한다. 새 UUID 요청으로 승격하지 않는다. 후속 연동은 명시적 서버 기능 표시를 확인하고 요청 당시 protocol·고정 키·소유자·모집을 보존해야 한다. 필드를 보냈다는 사실만으로 멱등 지원을 추정하지 않는다.

## 실행과 근거

Windows PowerShell, Node/로컬 의존성, 격리 합성 응답. 외부 API·모델 호출 없음. `apps/cooking_app`에서 실행:

```powershell
npx --no-install tsx --test tests/rewardApplyBounded.test.ts
npx --no-install tsc --noEmit
npm test
```

15:20 KST 화면 로직 합성 12/12 통과, 전체 264/264 통과. 화면 로직 시험은 실제 컴포넌트를 번들링하되 React hooks, 저장소와 네트워크를 대체한 합성 시험이며 실제 렌더링이나 접근성·기기 검증이 아니다. 영상 읽기와 저장·확인 읽기 지연, 같은 pending 복구, 상태 저장 지연, 삭제·변경 기록, 모집 전환, StrictMode, 응답 유실 및 확정 결과 보존을 확인했다. 신청 테스트는 장부 저장 중 계정 변경과 만료에 대해 POST 0을 확인한다. 타입 검사 결과는 아래에 별도 기록한다.

구현 중 `finally`가 비동기 신청 완료 전에 실행되어 장부를 조기 제거할 수 있는 실패를 발견했고, 내부 Promise를 await하도록 수정한 후 응답 유실·정상 결과 회귀가 통과했다. 이 기록은 수정 전 실패를 보존한다.

## 소스 SHA-256

| 파일 | SHA-256 |
| --- | --- |
| `src/components/RewardApply.tsx` | `031e5df4eeef34632ebf4e5b50b9bd24c6881e6446f96bbb6afb490d96026ce8` |
| `src/lib/upload.ts` | `a68b5675201f1101f29d78fda50f63cbf505dcf45706f7243694559089695404` |
| `src/lib/rewardParticipation.ts` | `c4e09183f22b62ca8b84547bcc1b8356f7f42f0cfcbffd9d7dd76a56de163609` |
| `src/lib/evaluationGuard.ts` | `fe56ad9962f723ebba8af9cd7b2fd1c5cdfae5a36f5b390893cc12462dee1065` |
| `src/lib/state.tsx` | `9b07d36b795d5fc289471ced8f929f010d6e091a63510f05c0b1c28463629031` |
| `package.json` | `bc846b55650f9a6a03cce77e57660ac21cc458cd29518aca366f170baa892b6a` |
| `tests/evaluationGuard.test.ts` | `3c75465a9e1a6bd3f1a05482713a658ed43271334b2e16f5578a02e0a480b832` |
| `tests/evaluationUpload.test.ts` | `61d0bf520813487f8e7054e10c9f83e28f00d7da5817727be98060745004f99b` |
| `tests/rewardParticipation.test.ts` | `febf324a7884c21b1941f290c88a4294a62ae84c63e0f43c565e52cce15d31a7` |
| `tests/rewardApplyBounded.test.ts` | `9c71e1935751735715ed26f8690cc4f0ad233855e055b5f5b59d6ae44043c3a3` |

StrictMode 사례의 replay는 실제 React 렌더가 아닌 cleanup/setup 순서 모사다. 실제 React StrictMode 및 화면에서의 동작은 검증하지 않았다.

15:22 KST 타입 검사 `npx --no-install tsc --noEmit` 종료 코드 0, 진단 없음.
