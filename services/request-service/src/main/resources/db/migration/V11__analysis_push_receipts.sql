-- A ticket only acknowledges receipt by Expo. A receipt acknowledges FCM/APNs,
-- never display or reading on the recipient device.
ALTER TABLE robotable_service.analysis_push_outbox
 ADD COLUMN expo_ticket_id text,
 ADD COLUMN ticket_at timestamptz,
 ADD COLUMN receipt_next_at timestamptz,
 ADD COLUMN receipt_expires_at timestamptz,
 ADD COLUMN receipt_checked_at timestamptz,
 ADD COLUMN receipt_status text;

ALTER TABLE robotable_service.analysis_push_outbox DROP CONSTRAINT analysis_push_outbox_state_check;
-- Older "sent" rows lack ticket IDs, so their delivery cannot be verified.
UPDATE robotable_service.analysis_push_outbox
 SET state='receipt_terminal', receipt_status='legacy_ticket_missing', last_error='legacy_ticket_missing', delivered_at=NULL
 WHERE state='sent';
ALTER TABLE robotable_service.analysis_push_outbox
 ADD CONSTRAINT analysis_push_outbox_state_check
 -- Keep "sent" writable while an older service binary may still be draining.
 -- Such rows have no ticket ID and must never be reported as receipt-confirmed.
 CHECK (state IN ('pending','sent','ticket','receipt_terminal','cancelled'));
CREATE INDEX analysis_push_receipt_due
 ON robotable_service.analysis_push_outbox(receipt_next_at,id)
 WHERE state='ticket';
CREATE UNIQUE INDEX analysis_push_ticket_id
 ON robotable_service.analysis_push_outbox(expo_ticket_id)
 WHERE expo_ticket_id IS NOT NULL;
