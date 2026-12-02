-- S15P31E109-941: iPhone users run the web app (/app/). Safari on iOS 16.4+ delivers Web Push to a web app
-- added to the Home Screen. A web subscription is an installation like a phone one: one owner, the same
-- outbox, the same revocation. expo_token holds "WebPush[<sha256 of endpoint>]" for web rows so the existing
-- one-active-token index and token lock also cover a subscription moving between accounts.
ALTER TABLE robotable_service.analysis_push_device DROP CONSTRAINT analysis_push_device_platform_check;
ALTER TABLE robotable_service.analysis_push_device
 ADD CONSTRAINT analysis_push_device_platform_check CHECK (platform IN ('android','ios','web')),
 -- The endpoint URL is itself a send capability, so revocation clears these three columns.
 ADD COLUMN web_endpoint text,
 ADD COLUMN web_p256dh text,
 ADD COLUMN web_auth text;
ALTER TABLE robotable_service.analysis_push_device
 ADD CONSTRAINT analysis_push_device_web_fields CHECK (
  revoked_at IS NOT NULL
  OR (platform='web' AND web_endpoint IS NOT NULL AND web_p256dh IS NOT NULL AND web_auth IS NOT NULL)
  OR (platform<>'web' AND web_endpoint IS NULL AND web_p256dh IS NULL AND web_auth IS NULL));
