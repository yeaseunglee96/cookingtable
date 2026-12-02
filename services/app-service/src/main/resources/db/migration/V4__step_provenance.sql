-- S15P31E109-335: 분석 결과 형식 v1(S15P31E109-309) 5절. 사용자 수정이 어느 AI 결과를, 어떤 기기·촬영 조건에서 고쳤는지 남긴다.
-- 예전 행은 그대로 둔다(새 칸은 모두 비워 둘 수 있음).
ALTER TABLE app_service.step_revision
  ADD COLUMN request_id  uuid,   -- 고친 AI 결과의 분석 요청. 앱 임시 분할(analyzer='app-placeholder')이면 NULL
  ADD COLUMN artifact_id text,   -- 고친 AI 결과 한 벌의 번호. 앱 임시 분할이면 NULL
  ADD COLUMN device      jsonb,  -- {model, os, app_version}: 기종명·OS·앱 버전만(웹은 model=null, os='web')
  ADD COLUMN capture     jsonb;  -- {width_px, height_px, orientation, fps}: fps는 모르면 null
