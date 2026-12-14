-- Earthwork Project Management System - SQLite schema
-- One database can hold MANY projects (Meramandali today, Joda later).
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS projects (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT NOT NULL,
    client              TEXT,
    site                TEXT,
    work_type           TEXT,
    rate_per_cum        REAL,
    contract_qty        REAL,
    qty_low             REAL,
    qty_high            REAL,
    start_date          TEXT,
    end_date            TEXT,
    lead_km             REAL,
    lead_km_min         REAL,
    lead_km_max         REAL,
    shift_hours         REAL DEFAULT 12,
    soil_density        REAL DEFAULT 1.8,
    swell_factor        REAL DEFAULT 0.25,
    compaction_factor   REAL DEFAULT 0.90,
    gst_mode            TEXT DEFAULT 'exclusive',
    gst_rate            REAL DEFAULT 18,
    tds_rate            REAL DEFAULT 2,
    diesel_rate         REAL DEFAULT 90,
    payment_cycle_days  REAL DEFAULT 10,
    payment_delay_days  REAL DEFAULT 30,
    is_active           INTEGER NOT NULL DEFAULT 1,
    created_at          TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS vehicles (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id       INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    reg_no           TEXT NOT NULL,
    kind             TEXT NOT NULL DEFAULT 'tipper',     -- tipper | camper | other
    owner            TEXT,
    make_model       TEXT,
    year             INTEGER,
    empty_weight_t   REAL,
    gvw_t            REAL,
    legal_payload_t  REAL,
    body_cft         REAL,
    body_cum         REAL,
    insurance_expiry TEXT,
    fitness_expiry   TEXT,
    permit_expiry    TEXT,
    puc_expiry       TEXT,
    driver_name      TEXT,
    driver_phone     TEXT,
    monthly_rent     REAL,
    emi              REAL,
    notes            TEXT,
    is_active        INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_vehicle_reg ON vehicles(project_id, reg_no);

CREATE TABLE IF NOT EXISTS machines (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id    INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    kind          TEXT NOT NULL DEFAULT 'excavator',     -- excavator | dozer | loader | other
    model         TEXT,
    bucket_cum    REAL,
    cycle_sec     REAL,
    blade_cum     REAL,
    hp            REAL,
    hourly_rate   REAL,
    monthly_rent  REAL,
    emi           REAL,
    notes         TEXT,
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS trips (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id     INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    date           TEXT NOT NULL,
    vehicle_id     INTEGER REFERENCES vehicles(id) ON DELETE SET NULL,
    driver         TEXT,
    load_time      TEXT,
    depart_time    TEXT,
    arrive_time    TEXT,
    unload_time    TEXT,
    load_point     TEXT,
    dump_point     TEXT,
    one_way_km     REAL,
    trips          REAL DEFAULT 1,
    measured_cum   REAL,
    estimated_cum  REAL,
    approved_cum   REAL,
    rejected_cum   REAL DEFAULT 0,
    delay_reason   TEXT,
    notes          TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_trips_project_date ON trips(project_id, date);

CREATE TABLE IF NOT EXISTS diesel (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id        INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    date              TEXT NOT NULL,
    entity_type       TEXT NOT NULL DEFAULT 'vehicle',  -- vehicle | machine
    entity_id         INTEGER,
    entity_label      TEXT,
    opening_l         REAL,
    issued_l          REAL,
    consumed_l        REAL,
    closing_l         REAL,
    hours             REAL,
    km                REAL,
    slip_no           TEXT,
    rate              REAL,
    deduction_amount  REAL,
    reconciled        INTEGER NOT NULL DEFAULT 0,
    notes             TEXT,
    created_at        TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_diesel_project_date ON diesel(project_id, date);

CREATE TABLE IF NOT EXISTS shifts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id     INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    date           TEXT NOT NULL,
    scheduled_h    REAL DEFAULT 12,
    productive_h   REAL,
    break_h        REAL DEFAULT 0,
    maintenance_h  REAL DEFAULT 0,
    breakdown_h    REAL DEFAULT 0,
    weather_h      REAL DEFAULT 0,
    other_h        REAL DEFAULT 0,
    notes          TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS measurements (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id    INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    date          TEXT NOT NULL,
    method        TEXT NOT NULL DEFAULT 'survey',  -- survey | weighbridge | body | cross_section | levels
    location      TEXT,
    loose_cum     REAL,
    bank_cum      REAL,
    compacted_cum REAL,
    tonnes        REAL,
    approved_cum  REAL,
    notes         TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS expenses (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    date       TEXT NOT NULL,
    category   TEXT NOT NULL DEFAULT 'operating',
    head       TEXT NOT NULL,
    amount     REAL NOT NULL DEFAULT 0,
    paid_to    TEXT,
    mode       TEXT,
    is_capex   INTEGER NOT NULL DEFAULT 0,
    notes      TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_expenses_project_date ON expenses(project_id, date);

CREATE TABLE IF NOT EXISTS bills (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id        INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    bill_no           TEXT,
    period_start      TEXT NOT NULL,
    period_end        TEXT NOT NULL,
    approved_cum      REAL NOT NULL DEFAULT 0,
    rate              REAL,
    gross             REAL,
    diesel_deduction  REAL DEFAULT 0,
    other_deduction   REAL DEFAULT 0,
    gst_mode          TEXT,
    gst_rate          REAL,
    gst_amount        REAL,
    tds_rate          REAL,
    tds_amount        REAL,
    net_receivable    REAL,
    submitted_on      TEXT,
    certified_on      TEXT,
    expected_on       TEXT,
    paid_on           TEXT,
    paid_amount       REAL DEFAULT 0,
    status            TEXT DEFAULT 'draft',   -- draft | submitted | certified | paid | part-paid
    notes             TEXT,
    created_at        TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS payments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    bill_id    INTEGER REFERENCES bills(id) ON DELETE CASCADE,
    date       TEXT NOT NULL,
    amount     REAL NOT NULL DEFAULT 0,
    mode       TEXT,
    ref        TEXT,
    notes      TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS audit (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    at         TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    action     TEXT NOT NULL,
    entity     TEXT NOT NULL,
    entity_id  INTEGER,
    project_id INTEGER,
    detail     TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
