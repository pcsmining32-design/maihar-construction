"""Configuration for the Earthwork Project Management System.

Everything is local. No cloud, no paid API, no internet needed after setup.
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
EXPORT_DIR = os.path.join(BASE_DIR, "exports")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
LOG_DIR = os.path.join(BASE_DIR, "logs")

DB_PATH = os.environ.get("EWMS_DB", os.path.join(DATA_DIR, "earthwork.db"))
SECRET_KEY = os.environ.get("EWMS_SECRET", "local-only-not-a-network-app")

# Upload limit for restore (SQLite file).
MAX_CONTENT_LENGTH = 128 * 1024 * 1024

for _d in (DATA_DIR, EXPORT_DIR, BACKUP_DIR, LOG_DIR):
    os.makedirs(_d, exist_ok=True)

DEFAULT_PROJECT = {
    "name": "TATA Steel Meramandali - Earth Cutting",
    "client": "TATA Steel",
    "site": "Meramandali, Odisha",
    "work_type": "Earth cutting / excavation",
    "rate_per_cum": 270.0,
    "contract_qty": 300000.0,
    "qty_low": 200000.0,
    "qty_high": 400000.0,
    "start_date": "2026-04-01",
    "end_date": "2029-03-31",
    "lead_km": 7.5,
    "lead_km_min": 6.0,
    "lead_km_max": 9.0,
    "shift_hours": 12.0,
    "soil_density": 1.8,          # tonnes per cubic metre, bank volume
    "swell_factor": 0.25,         # loose = bank * (1 + swell)
    "compaction_factor": 0.90,    # compacted = bank * compaction
    "gst_mode": "exclusive",      # none | inclusive | exclusive
    "gst_rate": 18.0,             # percent
    "tds_rate": 2.0,              # percent (1% individual/HUF, 2% company/firm)
    "diesel_rate": 90.0,          # Rs per litre for Tata Steel deduction
    "payment_cycle_days": 10,
    "payment_delay_days": 30,
}
