# 검수 수정 이력 API 계약

`GET /api/app/v1/reviews/{review_id}`와 기록 경로의 검수 조회는 `revision_audit_version: 1`과 `revisions`를 반환한다. 클라이언트는 이 필드가 없으면 서버가 이력을 보존한다고 가정하지 않고, 기기에 대기시킨 이력을 전송 완료 처리하지 않는다. 기존 서버는 알 수 없는 요청 필드를 무시할 수 있기 때문이다.

`POST /api/app/v1/reviews/{review_id}/revisions`의 기존 `client_revision_id`, `steps`에 선택적으로 `parent_revision_id`, `changes`를 추가한다. `parent_revision_id`가 없으면 최초 판독 결과가 기준이다. 지정할 때는 같은 사용자와 판독의 현재 검수 또는 `previous_review_id`로 연결된 이전 검수에 속한 수정본이어야 한다. 기존 요청에 두 필드가 없으면 종전처럼 스냅샷만 보관한다. 과거에 수집하지 않은 동작은 추정하지 않는다.

`changes`는 1~100개이며 각 항목은 고유한 `client_change_id`, `kind`, `before`, `after`를 갖는다. `before`, `after`는 각각 전체 단계 배열이며 한 단계는 `label`, `start_s`, `end_s`로 구성한다. 첫 `before`는 기준 수정본 또는 최초 판독과 같아야 하고, 각 `after`는 다음 `before`와, 마지막 `after`는 `steps`와 같아야 한다. 모든 목록은 시간순이고 겹치지 않아야 하며 빈 구간은 허용된다. 기존 계약에 따라 단계가 전부 삭제된 빈 목록은 허용되지 않는다. 재시도에는 동일한 식별자와 동일한 내용을 사용한다.

- `label_change`: 한 단계의 라벨만 변경한다.
- `boundary_move`: 한 단계의 한쪽 경계를 움직이거나 서로 맞닿은 두 단계의 공통 경계를 움직인다.
- `segment_move`: 한 단계의 길이를 유지하며 시작과 끝을 같은 양만큼 움직인다. 원래 맞닿은 양옆 단계는 접한 경계만 함께 움직일 수 있다.
- `delete`: 단계 하나를 삭제하며 나머지 순서를 보존한다. 원본 영상 삭제가 아니다. 삭제한 단계의 시간을 이웃이 이어받은 모양을 받는다(S15P31E109-905). 앞 단계가 있으면 앞 단계가 `end_s`를 삭제한 단계의 `end_s`까지 늘리고, 첫 단계를 삭제했다면 다음 단계가 `start_s`를 삭제한 단계의 `start_s`까지 당긴다. 이름과 나머지 단계는 그대로여야 한다. 삭제한 단계의 시간을 통째로 받으므로 두 단계 사이에 이미 있던 빈 구간은 함께 메워지고 반대쪽의 빈 구간은 남는다. 이웃을 바꾸지 않고 시간이 비는 이전 앱의 모양도 계속 받는다.
- `split`과 `merge`: 맞닿은 구간의 시간 범위를 보존한다. 분할은 라벨을 유지하고, 병합은 첫 구간의 라벨을 유지한다.

기존 `accepted_unchanged`와 `corrected`는 최초 판독과 최종 결과의 비교를 유지한다. 이는 사람의 명시적 수락이며 로봇 실행 성공 검증을 뜻하지 않는다. 재라벨 결과의 원본 영상 일치는 확인하지 않으며 `video_match: unverified`로 기록한다. 후속 불만 `dissatisfied`는 같은 검수 세션의 직전 `relabel_result`를 `reference_event_id`로 참조하고, 새 `relabel_requested`는 그 불만을 참조한다. 최초 불만에는 참조가 없다. 새 결과 등록에는 원본과 이 세션의 기존 결과에 쓰이지 않은 `result_read_id`가 필요하다. 같은 이벤트의 재전송은 허용한다. 접수는 자동 판독 실행이나 호출 예산의 승인을 뜻하지 않는다. `V34`는 신규 마이그레이션이며 운영 적용 여부를 뜻하지 않는다.

조작별 `client_changed_at`은 선택적인 ISO 8601 시각이다. 기기에서 조작한 시각을 그대로 보존하며 수정본의 서버 `created_at`과 구분한다. 과거 요청에 없던 시각을 추정해 채우지 않는다. `read_id`로 판독 결과와 그 모델·프롬프트 버전을 이어서 확인한다.

두축 평가는 기존 `POST /records/{clientId}/ratings`에서 `rating_schema: segment_label_v1`, `segment_score`, `label_score` 각 1~5점, `scale: 5`, `read_id`, `rated_at`, `client_rating_id`를 보낸다. `score`는 보내지 않으며 평균으로 합치지 않는다. `rated_revision`을 보낼 때 같은 판독의 단계 버전이어야 한다. 기존 단일평가는 `legacy_single_v1`로 보존하고 두축 점수는 NULL이다. 같은 요청 ID의 본문이 바뀌면 409이다. 새 서버 이전에 저장해 요청 원문이 없는 평가의 재전송도 검증 없이 성공으로 처리하지 않고 409를 반환한다. 원본 평가 행은 유지한다.

참여등록은 기존 S15P31E109-709의 `GET /participation/document`, `GET·POST /participation/me` 계약을 인수했다. 기능 기본값은 비활성이며 운영 확정 문서가 없으면 503이다. 문서 버전·항목 해시와 전 항목 명시 선택을 저장하고, 종이 모집 이력을 온라인 동의로 복사하지 않는다. 소개 활용의 두 동의와 참여등록은 별도이다. `usage-consents` 응답은 종이 모집을 이유로 개인 동의를 effective=true로 표시하지 않는다.

조회 응답의 `timestamp_audit_version: 1`은 조작별 `client_changed_at` 저장 지원을 뜻한다. 기기에서 조작 시각을 수집한 클라이언트는 이 값을 확인한 뒤에만 시각 포함 이력을 전송 완료로 표시한다. 기존 `revision_audit_version: 1`은 유지한다.
