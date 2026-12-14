"""SQLite access, schema creation, backups and the audit trail."""
import os
import shutil
import sqlite3
from datetime import datetime

import config

SCHEMA_FILE = os.path.join(config.BASE_DIR, "schema.sql")


def connect(path=None):
    path = path or config.DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA busy_timeout = 5000")
    return con


def init_db(path=None):
    """Create all tables and seed the first project once (no demo rows)."""
    path = path or config.DB_PATH
    con = connect(path)
    try:
        with open(SCHEMA_FILE, "r", encoding="utf-8") as fh:
            con.executescript(fh.read())
        con.commit()
        n = con.execute("SELECT COUNT(*) c FROM projects").fetchone()["c"]
        if n == 0:
            p = dict(config.DEFAULT_PROJECT)
            cols = ", ".join(p.keys())
            marks = ", ".join("?" for _ in p)
            con.execute(f"INSERT INTO projects ({cols}) VALUES ({marks})", tuple(p.values()))
            con.commit()
        return con
    finally:
        con.close()


def audit(db, action, entity, entity_id=None, project_id=None, detail=""):
    try:
        db.execute(
            "INSERT INTO audit(action, entity, entity_id, project_id, detail) VALUES (?,?,?,?,?)",
            (action, entity, entity_id, project_id, str(detail)[:500]),
        )
        db.commit()
    except sqlite3.Error:
        # An audit failure must never break a save; it is written to the log file instead.
        log_error(f"audit failed: {action} {entity} {entity_id} {detail}")


def log_error(message):
    try:
        os.makedirs(config.LOG_DIR, exist_ok=True)
        with open(os.path.join(config.LOG_DIR, "errors.log"), "a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now().isoformat(timespec='seconds')} {message}\n")
    except OSError:
        pass


def backup_db(label="manual", path=None):
    """Copy the database with a timestamped name. WAL is checkpointed first."""
    path = path or config.DB_PATH
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    con = connect(path)
    try:
        con.execute("PRAGMA wal_checkpoint(FULL)")
    finally:
        con.close()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe = "".join(ch for ch in label if ch.isalnum() or ch in "-_")[:30] or "manual"
    target = os.path.join(config.BACKUP_DIR, f"earthwork_{safe}_{stamp}.db")
    shutil.copy2(path, target)
    return target


def list_backups():
    if not os.path.isdir(config.BACKUP_DIR):
        return []
    out = []
    for name in sorted(os.listdir(config.BACKUP_DIR), reverse=True):
        if not name.endswith(".db"):
            continue
        full = os.path.join(config.BACKUP_DIR, name)
        st = os.stat(full)
        out.append({"name": name, "size_kb": round(st.st_size / 1024, 1),
                    "created": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")})
    return out


def maybe_auto_backup(max_age_hours=24):
    """Once-a-day safety copy. Never raises: a backup failure must not stop the app."""
    try:
        if not os.path.exists(config.DB_PATH):
            return None
        backups = list_backups()
        if backups:
            newest = os.path.join(config.BACKUP_DIR, backups[0]["name"])
            age = datetime.now().timestamp() - os.stat(newest).st_mtime
            if age < max_age_hours * 3600:
                return None
        return backup_db("auto")
    except Exception as exc:  # noqa: BLE001 - backup is best effort
        log_error(f"auto backup failed: {exc}")
        return None


def is_sqlite_file(path):
    try:
        with open(path, "rb") as fh:
            return fh.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def restore_db(source_path, keep_safety_backup=True):
    """Replace the live database with a backup. A safety copy of the current DB is kept."""
    if not is_sqlite_file(source_path):
        raise ValueError("Yeh valid SQLite database file nahi hai")
    safety = backup_db("before_restore") if keep_safety_backup else None
    shutil.copy2(source_path, config.DB_PATH)
    for suffix in ("-wal", "-shm"):
        extra = config.DB_PATH + suffix
        if os.path.exists(extra):
            os.remove(extra)
    # Fail early if the restored file is corrupt.
    con = connect(config.DB_PATH)
    try:
        con.execute("SELECT COUNT(*) FROM projects").fetchone()
    finally:
        con.close()
    return safety


def get_setting(db, key, default=None):
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(db, key, value):
    db.execute(
        "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )
    db.commit()


def active_project_id(db):
    """The project the UI is currently working on. Falls back to the first project."""
    raw = get_setting(db, "active_project_id")
    if raw:
        row = db.execute("SELECT id FROM projects WHERE id=?", (raw,)).fetchone()
        if row:
            return row["id"]
    row = db.execute("SELECT id FROM projects ORDER BY id LIMIT 1").fetchone()
    if not row:
        raise RuntimeError("No project exists. Create one first.")
    return row["id"]
