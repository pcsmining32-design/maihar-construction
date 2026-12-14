"""Database integrity, multi-project isolation, audit trail, backup and restore."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import database
import models


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ewms_db_")
        self._old = (config.DB_PATH, config.BACKUP_DIR)
        config.DB_PATH = os.path.join(self.tmp, "test.db")
        config.BACKUP_DIR = os.path.join(self.tmp, "backups")
        os.makedirs(config.BACKUP_DIR, exist_ok=True)
        database.init_db()
        self.db = database.connect()
        self.pid = database.active_project_id(self.db)

    def tearDown(self):
        self.db.close()
        config.DB_PATH, config.BACKUP_DIR = self._old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_schema_has_all_tables(self):
        names = {r["name"] for r in self.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for table in ("projects", "vehicles", "machines", "trips", "diesel", "shifts",
                      "measurements", "expenses", "bills", "payments", "audit", "settings"):
            self.assertIn(table, names)

    def test_seed_project(self):
        p = models.get_project(self.db, self.pid)
        self.assertEqual(p["rate_per_cum"], 270.0)
        self.assertEqual(p["shift_hours"], 12.0)
        self.assertEqual(len(models.all_projects(self.db)), 1)

    def test_second_init_does_not_duplicate_seed(self):
        database.init_db()
        self.assertEqual(len(models.all_projects(self.db)), 1)

    def test_multi_project_isolation(self):
        second, errors = models.save_project(self.db, {
            "name": "Joda - Earthwork", "client": "TATA Steel", "site": "Joda",
            "rate_per_cum": "310", "contract_qty": "150000", "start_date": "2027-04-01",
            "is_active": "1",
        })
        self.assertEqual(errors, [])
        models.insert(self.db, "vehicles", self.pid,
                      {"reg_no": "OD-M-01", "kind": "tipper", "legal_payload_t": "22"})
        models.insert(self.db, "vehicles", second,
                      {"reg_no": "OD-J-01", "kind": "tipper", "legal_payload_t": "20"})
        mine = models.rows(self.db, "vehicles", self.pid)
        theirs = models.rows(self.db, "vehicles", second)
        self.assertEqual([r["reg_no"] for r in mine], ["OD-M-01"])
        self.assertEqual([r["reg_no"] for r in theirs], ["OD-J-01"])
        # same registration number allowed in a different project
        _, errors = models.insert(self.db, "vehicles", second,
                                  {"reg_no": "OD-M-01", "kind": "tipper"})
        self.assertEqual(errors, [])
        # but duplicate inside one project is blocked by the unique index
        with self.assertRaises(Exception):
            models.insert(self.db, "vehicles", self.pid,
                          {"reg_no": "OD-M-01", "kind": "tipper"})

    def test_active_project_switch(self):
        second, _ = models.save_project(self.db, {
            "name": "Joda", "rate_per_cum": "300", "contract_qty": "100000", "is_active": "1"})
        database.set_setting(self.db, "active_project_id", second)
        self.assertEqual(database.active_project_id(self.db), second)
        database.set_setting(self.db, "active_project_id", 99999)
        self.assertEqual(database.active_project_id(self.db), self.pid)

    def test_audit_written_on_insert_update_delete(self):
        vid, _ = models.insert(self.db, "vehicles", self.pid,
                               {"reg_no": "OD-AUD-1", "kind": "tipper"})
        models.update(self.db, "vehicles", vid, self.pid,
                      {"reg_no": "OD-AUD-1", "kind": "tipper", "owner": "Owner"})
        models.delete(self.db, "vehicles", vid, self.pid)
        actions = [r["action"] for r in self.db.execute(
            "SELECT action FROM audit WHERE entity='vehicles' ORDER BY id").fetchall()]
        self.assertEqual(actions, ["create", "update", "delete"])

    def test_backup_and_restore(self):
        models.insert(self.db, "vehicles", self.pid, {"reg_no": "OD-BK-1", "kind": "tipper"})
        path = database.backup_db("test")
        self.assertTrue(os.path.exists(path))
        self.assertTrue(database.is_sqlite_file(path))
        models.insert(self.db, "vehicles", self.pid, {"reg_no": "OD-BK-2", "kind": "tipper"})
        self.db.commit()
        before = self.db.execute("SELECT COUNT(*) c FROM vehicles").fetchone()["c"]
        self.assertEqual(before, 2)
        self.db.close()
        safety = database.restore_db(path)
        self.assertTrue(safety and os.path.exists(safety))
        conn = database.connect()
        after = conn.execute("SELECT COUNT(*) c FROM vehicles").fetchone()["c"]
        conn.close()
        self.assertEqual(after, 1)

    def test_restore_rejects_non_sqlite(self):
        bad = os.path.join(self.tmp, "bad.db")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("not a database")
        with self.assertRaises(ValueError):
            database.restore_db(bad)

    def test_project_totals_without_data(self):
        t = models.project_totals(self.db, self.pid)
        self.assertEqual(t["done_cum"], 0.0)
        self.assertIsNone(t["diesel_cost_per_cum"])
        self.assertEqual(t["completion"]["percent"], 0.0)

    def test_monthly_opex_uses_expense_period(self):
        # The project started months ago, but all operating expense data is recent.
        # The run-rate must be the booked amount, not the amount spread over idle months.
        from datetime import date
        today = date.today().isoformat()
        models.insert(self.db, "expenses", self.pid, {
            "date": today, "category": "staff", "head": "Salary", "amount": "100000"})
        models.insert(self.db, "expenses", self.pid, {
            "date": today, "category": "mobilisation", "head": "Setup", "amount": "500000"})
        t = models.project_totals(self.db, self.pid)
        self.assertEqual(t["mobilisation"], 500000.0)
        self.assertEqual(t["opex_total"], 100000.0)
        self.assertEqual(t["monthly_opex"], 100000.0)

    def test_diesel_totals_use_rate_fallback(self):
        models.insert(self.db, "diesel", self.pid, {
            "date": "2026-04-01", "entity_type": "vehicle", "entity_label": "OD-X",
            "consumed_l": "100", "rate": "",
        })
        t = models.diesel_totals(self.db, self.pid)
        self.assertEqual(t["litres"], 100.0)
        self.assertEqual(t["amount"], 9000.0)  # project diesel rate 90


if __name__ == "__main__":
    unittest.main()
