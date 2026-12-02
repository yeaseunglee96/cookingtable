-- S15P31E109-923: every record is used for training (장효준 결정 2026-11-17). The app is handed out only through the recruitment link and
-- everyone who has it agreed to training use, so the app no longer asks (no switch on the card, none in 설정). This adds one train=true
-- event to every record whose latest event is not already true: records with no event, records switched off earlier, and the recruitment
-- evaluation records (S15P31E109-923 lifts their training block). Nothing is deleted or rewritten: the earlier events stay as they were.
-- A deleted record (record_tombstone) keeps its last event: deleting switches consent off so its delivered video is removed (VideoRetention).
INSERT INTO app_service.consent_event(record_id, seq, train)
SELECT r.id, coalesce(c.seq, 0) + 1, true
  FROM app_service.record r
  LEFT JOIN LATERAL (SELECT e.seq, e.train FROM app_service.consent_event e WHERE e.record_id = r.id ORDER BY e.seq DESC LIMIT 1) c ON true
 WHERE coalesce(c.train, false) = false
   AND NOT EXISTS (SELECT 1 FROM app_service.record_tombstone t WHERE t.user_id = r.user_id AND t.client_id = r.client_id);
