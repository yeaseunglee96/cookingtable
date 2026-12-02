-- 포드 판독의 1초 간격을 추가한다. 기존 3·6·9·12초 기록과 허용 범위는 유지한다.
ALTER TABLE app_service.step_read DROP CONSTRAINT step_read_every_s_check;
ALTER TABLE app_service.step_read
  ADD CONSTRAINT step_read_every_s_check CHECK (every_s IN (1, 3, 6, 9, 12));
