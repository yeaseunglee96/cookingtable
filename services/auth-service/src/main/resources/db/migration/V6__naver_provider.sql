-- 네이버 로그인 (S15P31E109-691): the provider checks now allow 'naver' next to kakao and google.
ALTER TABLE owner_link DROP CONSTRAINT IF EXISTS owner_link_provider_check;
ALTER TABLE owner_link ADD CONSTRAINT owner_link_provider_check CHECK (provider IN ('kakao', 'naver', 'google'));
ALTER TABLE oauth_attempt DROP CONSTRAINT IF EXISTS oauth_attempt_provider_check;
ALTER TABLE oauth_attempt ADD CONSTRAINT oauth_attempt_provider_check CHECK (provider IN ('kakao', 'naver', 'google'));
