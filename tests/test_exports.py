"""Report builders and Excel/PDF writers."""
import io
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import database
import demo
import exports
import models


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ewms_exp_")
        self._old = (config.DB_PATH, config.BACKUP_DIR, config.EXPORT_DIR)
        config.DB_PATH = os.path.join(self.tmp, "test.db")
        config.BACKUP_DIR = os.path.join(self.tmp, "backups")
        config.EXPORT_DIR = os.path.join(self.tmp, "exports")
        os.makedirs(config.BACKUP_DIR, exist_ok=True)
        os.makedirs(config.EXPORT_DIR, exist_ok=True)
        database.init_db()
        self.db = database.connect()
        self.pid = database.active_project_id(self.db)
        demo.load(self.db, self.pid)

    def tearDown(self):
        self.db.close()
        config.DB_PATH, config.BACKUP_DIR, config.EXPORT_DIR = self._old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_all_ten_reports_build(self):
        self.assertEqual(len(exports.REPORTS), 10)
        for meta in exports.REPORTS:
            with self.subTest(report=meta["key"]):
                rep = exports.build(self.db, self.pid, meta["key"])
                self.assertEqual(rep["title"], meta["title"])
                self.assertTrue(rep["summary"])
                self.assertTrue(rep["tables"])
                self.assertIn("project", rep)
                self.assertIn("generated", rep)

    def test_xlsx_is_a_real_workbook(self):
        from openpyxl import load_workbook
        rep = exports.build(self.db, self.pid, "daily_production")
        buf = exports.to_xlsx(rep)
        data = buf.getvalue()
        self.assertTrue(data.startswith(b"PK"))
        wb = load_workbook(io.BytesIO(data))
        ws = wb.active
        values = [c.value for row in ws.iter_rows() for c in row if c.value]
        self.assertIn("Daily Production Report", values)

    def test_pdf_is_a_real_pdf(self):
        rep = exports.build(self.db, self.pid, "financial_summary")
        data = exports.to_pdf(rep).getvalue()
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertGreater(len(data), 2000)

    def test_indian_number_format(self):
        self.assertEqual(exports.inr(1234567), "12,34,567")
        self.assertEqual(exports.inr(1234567.5, 2), "12,34,567.50")
        self.assertEqual(exports.inr(-1000), "-1,000")
        self.assertEqual(exports.inr(None), "NOT ENTERED")
        self.assertEqual(exports.money(270), "Rs. 270")

    def test_missing_data_marked_not_entered(self):
        # a fresh project with no registers
        second, _ = models.save_project(self.db, {
            "name": "Empty project", "rate_per_cum": "270", "contract_qty": "300000",
            "is_active": "1"})
        rep = exports.build(self.db, second, "working_capital")
        text = " ".join(str(v) for label, v in rep["summary"])
        self.assertIn("NOT ENTERED", text)
        rep = exports.build(self.db, second, "daily_production")
        self.assertEqual(rep["tables"][0]["rows"], [])

    def test_running_bill_includes_gst_and_tds(self):
        rep = exports.build(self.db, self.pid, "running_bill")
        header = rep["tables"][0]["columns"]
        self.assertIn("GST amount", header)
        self.assertIn("TDS", header)
        self.assertIn("Diesel deduction", header)

    def test_financial_sensitivity_has_three_quantities(self):
        rep = exports.build(self.db, self.pid, "financial_summary")
        sens = [t for t in rep["tables"] if "sensitivity" in t["title"].lower()][0]
        self.assertEqual(len(sens["rows"]), 3)
        self.assertEqual([r[0] for r in sens["rows"]], ["200,000", "300,000", "400,000"])

    def test_unknown_report(self):
        with self.assertRaises(KeyError):
            exports.build(self.db, self.pid, "nope")


if __name__ == "__main__":
    unittest.main()
