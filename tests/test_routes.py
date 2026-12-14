"""Route smoke tests: every page renders, every write path works, exports download."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import database
import models

TMP = None
_OLD = None


def setUpModule():
    global TMP, _OLD
    TMP = tempfile.mkdtemp(prefix="ewms_routes_")
    _OLD = (config.DB_PATH, config.BACKUP_DIR, config.EXPORT_DIR, config.LOG_DIR)
    config.DB_PATH = os.path.join(TMP, "test.db")
    config.BACKUP_DIR = os.path.join(TMP, "backups")
    config.EXPORT_DIR = os.path.join(TMP, "exports")
    config.LOG_DIR = os.path.join(TMP, "logs")
    for d in (config.BACKUP_DIR, config.EXPORT_DIR, config.LOG_DIR):
        os.makedirs(d, exist_ok=True)


def tearDownModule():
    config.DB_PATH, config.BACKUP_DIR, config.EXPORT_DIR, config.LOG_DIR = _OLD
    shutil.rmtree(TMP, ignore_errors=True)


import app as appmod  # noqa: E402


class RouteTest(unittest.TestCase):
    def setUp(self):
        if os.path.exists(config.DB_PATH):
            os.remove(config.DB_PATH)
        database.init_db()
        appmod._database_ready = False
        self.app = appmod.app
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()
        self.db = database.connect()
        self.pid = database.active_project_id(self.db)

    def tearDown(self):
        self.db.close()

    def post(self, url, **data):
        return self.client.post(url, data=data, follow_redirects=False)

    # ------------------------------------------------------------------ pages
    def test_core_pages(self):
        for url in ("/", "/planner", "/working-capital", "/reports", "/projects", "/backup",
                    "/audit", "/api/dashboard", "/api/trip-preview"):
            with self.subTest(url=url):
                res = self.client.get(url)
                self.assertEqual(res.status_code, 200, url)

    def test_every_register_page(self):
        for entity in models.ENTITIES:
            with self.subTest(entity=entity):
                res = self.client.get(f"/{entity}")
                self.assertEqual(res.status_code, 200)

    def test_static_files(self):
        for name in ("app.css", "app.js", "charts.js"):
            res = self.client.get(f"/static/{name}")
            self.assertEqual(res.status_code, 200)

    def test_unknown_entity_404(self):
        self.assertEqual(self.client.get("/not-a-table").status_code, 404)

    def test_error_page_renders(self):
        res = self.client.get("/no-such-page")
        self.assertEqual(res.status_code, 404)
        self.assertIn(b"404", res.data)

    # ------------------------------------------------------------------ writes
    def _vehicle(self, reg="OD-TEST-01", payload="22"):
        return self.post("/vehicles/new", reg_no=reg, kind="tipper", make_model="Tata Signa",
                         empty_weight_t="16", gvw_t="38", legal_payload_t=payload,
                         body_cft="570", monthly_rent="95000")

    def _trip(self, vid, cum="16"):
        return self.post("/trips/new", date="2026-04-01", vehicle_id=str(vid), driver="Test Driver",
                         load_time="07:00", depart_time="07:15", arrive_time="08:15",
                         unload_time="08:30", one_way_km="7.5", trips="1",
                         measured_cum=cum, estimated_cum=cum, approved_cum=cum,
                         rejected_cum="0")

    def test_create_vehicle(self):
        res = self._vehicle()
        self.assertEqual(res.status_code, 302)
        rows = models.rows(self.db, "vehicles", self.pid)
        self.assertEqual(rows[0]["reg_no"], "OD-TEST-01")
        # body cum auto-computed on save? no -> entered explicitly or None; cft kept
        self.assertEqual(rows[0]["body_cft"], 570.0)

    def test_required_field_error_rerenders(self):
        res = self.post("/vehicles/new", reg_no="", kind="tipper")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"zaroori hai", res.data)

    def test_negative_number_rejected(self):
        res = self.post("/vehicles/new", reg_no="OD-NEG-1", kind="tipper",
                        legal_payload_t="-5")
        self.assertEqual(res.status_code, 200)
        self.assertIn("negative nahi ho sakta".encode("utf-8"), res.data)
        self.assertEqual(len(models.rows(self.db, "vehicles", self.pid)), 0)

    def test_create_trip_and_payable_cap(self):
        self._vehicle(payload="18")     # 18 t / 1.8 = 10 cum cap
        vid = models.rows(self.db, "vehicles", self.pid)[0]["id"]
        res = self._trip(vid, cum="16")
        self.assertEqual(res.status_code, 302)
        view = models.trip_view(self.db, self.pid)
        self.assertEqual(len(view), 1)
        self.assertEqual(view[0]["payable_cum"], 10.0)
        self.assertEqual(view[0]["cycle_min"], 108.0)

    def test_edit_and_delete_vehicle(self):
        self._vehicle()
        vid = models.rows(self.db, "vehicles", self.pid)[0]["id"]
        res = self.post(f"/vehicles/{vid}/edit", reg_no="OD-TEST-01", kind="tipper",
                         owner="New Owner")
        self.assertEqual(res.status_code, 302)
        self.assertEqual(models.get_row(self.db, "vehicles", vid, self.pid)["owner"], "New Owner")
        res = self.post(f"/vehicles/{vid}/delete", confirm_text="")
        self.assertEqual(res.status_code, 302)
        self.assertIsNone(models.get_row(self.db, "vehicles", vid, self.pid))

    def test_bill_and_payment_flow(self):
        res = self.post("/bills/new", bill_no="RA-01", period_start="2026-04-01",
                        period_end="2026-04-10", approved_cum="100", rate="",
                        diesel_deduction="10000", other_deduction="0",
                        gst_mode="exclusive", gst_rate="18", tds_rate="2")
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers["Location"].endswith("/bills/1"))
        bill = models.get_row(self.db, "bills", 1, self.pid)
        self.assertEqual(bill["net_receivable"], 31860.0 - 10000 - 540)
        res = self.client.get("/bills/1")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Net receivable", res.data)

        res = self.post("/bills/1/payments/new", date="2026-04-20",
                        amount=str(bill["net_receivable"]), mode="bank", ref="UTR-1")
        self.assertEqual(res.status_code, 302)
        bill = models.get_row(self.db, "bills", 1, self.pid)
        self.assertEqual(bill["status"], "paid")

    def test_bill_delete_requires_typed_confirmation(self):
        self.post("/bills/new", period_start="2026-04-01", period_end="2026-04-10",
                  approved_cum="10", gst_mode="none")
        res = self.post("/bills/1/delete", confirm_text="")
        self.assertEqual(res.status_code, 302)
        self.assertIsNotNone(models.get_row(self.db, "bills", 1, self.pid))
        res = self.post("/bills/1/delete", confirm_text="DELETE")
        self.assertEqual(res.status_code, 302)
        self.assertIsNone(models.get_row(self.db, "bills", 1, self.pid))

    def test_diesel_entry_amount(self):
        self.post("/diesel/new", date="2026-04-01", entity_type="vehicle",
                  entity_label="OD-TEST", consumed_l="100", rate="", issued_l="100")
        row = models.rows(self.db, "diesel", self.pid)[0]
        self.assertEqual(row["consumed_l"], 100.0)
        totals = models.diesel_totals(self.db, self.pid)
        self.assertEqual(totals["amount"], 9000.0)

    # ------------------------------------------------------------------ projects
    def test_create_and_switch_project(self):
        res = self.post("/projects/new", name="Joda Earthwork", client="TATA Steel",
                        site="Joda", rate_per_cum="310", contract_qty="150000",
                        start_date="2027-04-01", is_active="1")
        self.assertEqual(res.status_code, 302)
        projects = models.all_projects(self.db)
        self.assertEqual(len(projects), 2)
        self.assertEqual(database.active_project_id(self.db), projects[1]["id"])
        # data written in the new project is invisible to the old one
        self.post("/vehicles/new", reg_no="OD-JODA-1", kind="tipper")
        self.assertEqual(len(models.rows(self.db, "vehicles", self.pid)), 0)
        self.assertEqual(len(models.rows(self.db, "vehicles", projects[1]["id"])), 1)

    def test_project_delete_blocked_when_data_exists(self):
        self._vehicle()
        res = self.post(f"/projects/{self.pid}/delete", confirm_text="DELETE")
        self.assertEqual(res.status_code, 302)
        self.assertIsNotNone(models.get_project(self.db, self.pid))

    # ------------------------------------------------------------------ reports
    def test_all_reports_build_and_download(self):
        self._vehicle()
        vid = models.rows(self.db, "vehicles", self.pid)[0]["id"]
        self._trip(vid)
        for key in appmod.exports.REPORT_KEYS:
            with self.subTest(report=key, fmt="xlsx"):
                res = self.client.get(f"/reports/{key}.xlsx")
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.data[:2], b"PK")
            with self.subTest(report=key, fmt="pdf"):
                res = self.client.get(f"/reports/{key}.pdf")
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.data[:4], b"%PDF")
        self.assertEqual(self.client.get("/reports/bogus.xlsx").status_code, 404)
        self.assertEqual(self.client.get("/reports/daily_production.txt").status_code, 404)
        files = os.listdir(config.EXPORT_DIR)
        self.assertGreaterEqual(len(files), 20)

    # ------------------------------------------------------------------ demo / backup
    def test_demo_load_and_clear(self):
        res = self.post("/demo/load", confirm_text="DEMO")
        self.assertEqual(res.status_code, 302)
        self.assertGreater(len(models.rows(self.db, "trips", self.pid)), 0)
        self.assertIn(b"DEMO data loaded", self.client.get("/").data)
        res = self.post("/demo/clear", confirm_text="DEMO")
        self.assertEqual(res.status_code, 302)
        self.assertEqual(len(models.rows(self.db, "trips", self.pid)), 0)
        # demo vehicles/machines removed as well
        self.assertEqual(len(models.rows(self.db, "vehicles", self.pid)), 0)

    def test_backup_create_and_list(self):
        self.post("/backup/create")
        backups = database.list_backups()
        self.assertGreaterEqual(len(backups), 1)
        res = self.client.get("/backup")
        self.assertEqual(res.status_code, 200)
        res = self.client.get(f"/backup/download/{backups[0]['name']}")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data.startswith(b"SQLite format 3"))

    def test_backup_restore_needs_typed_confirmation(self):
        self._vehicle()
        self.post("/backup/create")
        name = database.list_backups()[0]["name"]
        self.post(f"/backup/restore/{name}", confirm_text="no")
        self.assertEqual(len(models.rows(self.db, "vehicles", self.pid)), 1)
        self.db.close()
        self.post(f"/backup/restore/{name}", confirm_text="RESTORE")
        self.db = database.connect()
        self.assertIsNotNone(models.get_project(self.db, self.pid))

    def test_api_trip_preview(self):
        self._vehicle(payload="18")
        vid = models.rows(self.db, "vehicles", self.pid)[0]["id"]
        res = self.client.get(f"/api/trip-preview?vehicle_id={vid}&measured_cum=16"
                              "&load_time=07:00&depart_time=07:15&arrive_time=08:15"
                              "&unload_time=08:30&one_way_km=10")
        data = res.get_json()
        self.assertEqual(data["payable_cum"], 10.0)
        self.assertEqual(data["times"]["cycle_min"], 114.0)

    def test_audit_page_records_actions(self):
        self._vehicle()
        res = self.client.get("/audit")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"vehicles", res.data)


if __name__ == "__main__":
    unittest.main()
