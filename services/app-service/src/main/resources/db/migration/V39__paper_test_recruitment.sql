-- 종이 동의 시험은 새 모집에만 명시하며 기존 모집과 개인 동의 이력을 바꾸지 않는다.
ALTER TABLE reward.campaign ADD COLUMN paper_test boolean NOT NULL DEFAULT false;
ALTER TABLE reward.campaign ADD CONSTRAINT paper_test_scope CHECK (
  NOT paper_test OR (consent_basis='recruitment_only' AND evaluation_expires_at IS NULL
    AND ends_at <= TIMESTAMPTZ '2026-11-19 00:00:00+09'));
CREATE FUNCTION reward.campaign_paper_test_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.paper_test IS DISTINCT FROM OLD.paper_test THEN
    RAISE EXCEPTION 'paper test policy is immutable' USING ERRCODE='check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER campaign_paper_test_immutable BEFORE UPDATE OF paper_test ON reward.campaign
  FOR EACH ROW EXECUTE FUNCTION reward.campaign_paper_test_immutable();
