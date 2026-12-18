-- Runs automatically the first time the postgres container starts.
CREATE TABLE IF NOT EXISTS vehicle_events (
    id           BIGSERIAL PRIMARY KEY,
    vehicle_id   INTEGER      NOT NULL,            -- tracker ID
    vehicle_type VARCHAR(20)  NOT NULL,            -- car / truck / bus / motorcycle
    color        VARCHAR(20)  NOT NULL,
    direction    VARCHAR(10)  NOT NULL,            -- down / up (relative to the counting line)
    confidence   REAL,                             -- detector confidence at crossing
    event_time   TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_events_time  ON vehicle_events (event_time DESC);
CREATE INDEX IF NOT EXISTS idx_events_color ON vehicle_events (color);
