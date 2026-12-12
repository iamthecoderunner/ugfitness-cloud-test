CREATE UNIQUE INDEX IF NOT EXISTS uq_active_permanent_member_card
ON rfid_credentials(member_id)
WHERE card_type = 'PERMANENT' AND status = 'ACTIVE' AND member_id IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_assigned_temp_walkin_card
ON rfid_credentials(assigned_walkin_id)
WHERE card_type = 'TEMPORARY' AND status = 'ASSIGNED' AND assigned_walkin_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_rfid_scan_uid_time ON rfid_scan_events(uid, scanned_at DESC);

CREATE INDEX IF NOT EXISTS ix_manual_visit_checkout
ON visits(credential_id, check_out_at DESC) WHERE exit_method = 'MANUAL';

CREATE INDEX IF NOT EXISTS ix_comfort_readings_node_time
ON comfort_readings(node_id, recorded_at DESC, id DESC);
