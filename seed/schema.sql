CREATE TABLE IF NOT EXISTS aw_dashboard_snapshot (
    snapshot_date date PRIMARY KEY,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
