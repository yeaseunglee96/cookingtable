-- 기존 클릭 동의는 그대로 두고 종이 테스트의 정책 적용과 개인 동의 시각을 구분한다.
ALTER TABLE app_service.my_voice ALTER COLUMN consent_text DROP NOT NULL;
ALTER TABLE app_service.my_voice ALTER COLUMN consent_at DROP NOT NULL;
ALTER TABLE app_service.my_voice ADD COLUMN consent_source text NOT NULL DEFAULT 'app_click'
  CHECK (consent_source IN ('app_click','paper_test'));
ALTER TABLE app_service.my_voice ADD COLUMN policy_campaign_id text REFERENCES reward.campaign(id);
ALTER TABLE app_service.my_voice ADD COLUMN policy_applied_at timestamptz;
ALTER TABLE app_service.my_voice ADD CONSTRAINT voice_consent_provenance CHECK (
  (consent_source='app_click' AND consent_text IS NOT NULL AND consent_at IS NOT NULL AND policy_campaign_id IS NULL AND policy_applied_at IS NULL)
  OR (consent_source='paper_test' AND consent_text IS NULL AND consent_at IS NULL AND policy_campaign_id IS NOT NULL AND policy_applied_at IS NOT NULL));
