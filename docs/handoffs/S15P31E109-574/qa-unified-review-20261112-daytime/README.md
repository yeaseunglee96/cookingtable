# 통합 검수 편집 작업과 검증

자동 판독 결과에서 단계 이름과 구간을 고친 뒤 확인할 수 있도록 기존 결과 화면을 확장했다. 삭제는 확인·취소를 거치며 단계만 지우고 원본 영상은 유지한다. 후기·영상 소개 동의 진입 버튼은 결과 화면에서 제거했으며 기존 동의 이력은 바꾸지 않았다. 회원가입 공통 동의는 별도 후속 작업이다.

## 저장과 재시도

확정한 편집의 전체 단계 전후와 종류를 기기 저널에 먼저 저장하고 초안에 반영한다. 종료 후 초안이 마지막 저널의 이전 상태라면 이후 상태로 복구하며, 어느 쪽과도 다르면 확인을 보류한다. 입력 중인 이름과 드래그 중 화면은 임시 상태이며 확정 전 강제 종료 시 마지막 확정 상태가 유지된다. 저널 저장이 실패하면 수정 성공으로 표시하지 않는다. 편집창이 열렸거나 저장 중일 때는 확인 버튼을 사용할 수 없다.

이전 확인이 오프라인으로 대기 중이어도 다음 수정을 기록하고 이전 확인부터 보낸다. 100건씩 수정 버전을 나누고 부모를 연결하며, 응답 유실이나 부분 실패에는 저장된 동일 식별자와 내용으로 재시도한다. 구서버가 `revision_audit_version: 1`을 제공하지 않거나 서버가 새 구간 이동 계약을 거절하면 기기에 보관하고 서버 접수 완료라고 표시하지 않는다.

## 검증

- `npm run typecheck` 통과. 기존 전체 `npm test` 194건 통과는 마지막 UI 안내 문구 수정 전 실행이다.
- 최종 관련 시험: `node --test tests/reviewqueue.integration.test.cjs` 7건 및 `npx tsx --test tests/reviewaudit.test.ts tests/domain.test.ts tests/reviewdecision.test.ts` 30건 통과. 실제 큐를 모의 저장소·서버에 연결해 연속 확인 순서, 응답 유실 재시도, 계정 변경 차단, 101건 중 두 번째 묶음 실패·재시도, 구서버, 저널 복구, 저장 실패를 확인했다.
- Git LFS 원본을 받지 않고 임시 복사본의 포인터 이미지만 합성 이미지로 바꾸어 웹 export 성공. 375px Playwright 합성 화면에서 라벨 편집, 경계 드래그, 구간 전체 이동 버튼, 삭제 취소·확정, 재진입과 이력 순서 네 건을 확인했다. 네트워크는 로컬만 허용했다.
- `360기본.png`는 360×780, `360글씨확대모사.png`는 CSS zoom 1.3으로 크기를 모사한 화면, `360짧은높이.png`는 360×500에서 입력란에 초점을 준 화면이다. 합성 이미지와 가짜 영상이며 실제 안드로이드 큰 글씨나 키보드 검증은 아니다. 세 조건에서 문서 가로 스크롤은 없었다. 타임라인의 44px 손잡이가 짧은 구간에서 겹칠 수 있어 별도 44px 이상 구간 이동 버튼을 제공한다.
- `브라우저조작검증.cjs`, `화면캡처.cjs`는 이번 PC의 임시 합성 빌드·로컬 서버 경로를 사용한 기록이다. 운영 API 호출은 차단했다.

## 남은 확인

서버의 양옆 경계를 포함한 `segment_move` 확장과 앱을 함께 띄운 종단 간 시험, 실제 안드로이드 터치·키보드·화면 읽기 확인은 아직 필요하다. 현재 앱 공통 테마에는 Pretendard 로딩이 확인되지 않아 화면은 시스템 글꼴이다. 배포·운영 쓰기·유료 호출은 하지 않았다.

## 시험한 앱 소스 SHA-256

| 파일 | SHA-256 |
|---|---|
| `src/app/result.tsx` | `888bbabfd0c8b18f94d43e955ad319b9bcbef25e5744370d6049c27d0ee6bce1` |
| `src/components/Timeline.tsx` | `20901ccffab3ea68085e338bce5dfcff6e7a62fe7c3cce7d1a85d54c6bcb1c52` |
| `src/components/ReviewFeedback.tsx` | `b0f003b56c4629837e9be5301eb56fd29e0b7089b17c03537711578303523911` |
| `src/lib/domain.ts` | `a924bb1d691583493fff5ab1b41c08abc9f23f9c6c21a34cf347b7a7ba590dfb` |
| `src/lib/reviewaudit.ts` | `55cdb61e287a5795424f99dcc049e83bbae7f7d033030f5b241b655ffa629970` |
| `src/lib/reviewqueue.ts` | `e276bd8e890bab9e339569ee017aa6c091a12907cefdcf9aeda10f67e8273894` |
| `tests/reviewqueue.integration.test.cjs` | `7402b9695e76721a17c0e135ed4d021c2f46a4fc8b33911cf789e91a06e83499` |
| `tests/reviewaudit.test.ts` | `e259b66a04b23fe2dae90d7cbb61b015ed4ba1be7104cab4fc6b45c98716f8a3` |
| `tests/domain.test.ts` | `43d01ac20ccf24bd5f5f905a56695469f939acb7811b37977ba890f4e897fb75` |
