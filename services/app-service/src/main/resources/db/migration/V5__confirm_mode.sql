-- S15P31E109-363 (진미리 요청): 단계 확인을 어떻게 했는지. 'all' = 결과 화면 맨 아래 "모두 맞아요" 한 번, 'step' = 단계마다 본 확인.
-- 둘은 검수 후보로서 증거 무게가 달라 나눠 볼 수 있게 남긴다. 예전 행과 모름은 NULL.
ALTER TABLE app_service.step_revision ADD COLUMN confirm_mode text CHECK (confirm_mode IN ('all', 'step'));
