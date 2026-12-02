-- S15P31E109-930 후속: 서버가 원본 영상을 판독하다 끝내지 못한 까닭을 남긴다.
-- 지금까지는 판독 시도(analysis_processing_attempt)가 실패하면 결과(artifact_bytes)가 빈 채로 남을 뿐이라,
-- "AI가 요리 영상이 아니라고 봤다"와 "판독이 실패했다"를 app-service에서 구분할 수 없었다(둘 다 request-service에만 남았다).
-- 모집 리워드 화면은 단계 없는 기록을 모두 "AI 판독 중"으로 셌고, 운영에서 판독이 끝난 지 오래인 영상까지 판독 중으로 보였다.
-- 더하기만 한다. 옛 행은 NULL(까닭 모름)이고, 결과가 저장된 시도에는 까닭을 쓰지 않는다.
ALTER TABLE app_service.analysis_processing_attempt
  ADD COLUMN failed_reason text CHECK (failed_reason IS NULL OR char_length(failed_reason) BETWEEN 1 AND 80),   -- 'not_cooking' = AI가 요리 영상이 아니라고 봄, 그 밖 = 판독 실패 코드
  ADD COLUMN failed_at     timestamptz,
  ADD CONSTRAINT analysis_attempt_failure_pair CHECK ((failed_reason IS NULL) = (failed_at IS NULL)),
  ADD CONSTRAINT analysis_attempt_failure_or_result CHECK (failed_reason IS NULL OR artifact_bytes IS NULL);
