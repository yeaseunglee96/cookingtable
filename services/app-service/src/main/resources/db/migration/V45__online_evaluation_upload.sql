-- The online participation campaign is booked in participation_document/capacity,
-- not in reward.campaign. Retain the reward FK for every other evaluation campaign.
ALTER TABLE app_service.evaluation_record DROP CONSTRAINT evaluation_record_campaign_id_fkey;
ALTER TABLE app_service.evaluation_record ADD COLUMN reward_campaign_id text
  GENERATED ALWAYS AS (CASE WHEN campaign_id='ssafy-20261113-online' THEN NULL ELSE campaign_id END) STORED
  REFERENCES reward.campaign(id);
ALTER TABLE app_service.record_video DROP CONSTRAINT record_video_campaign_id_fkey;
ALTER TABLE app_service.record_video ADD COLUMN reward_campaign_id text
  GENERATED ALWAYS AS (CASE WHEN campaign_id='ssafy-20261113-online' THEN NULL ELSE campaign_id END) STORED
  REFERENCES reward.campaign(id);
