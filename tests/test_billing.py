"""Billing + payment integration against a throwaway SQLite database."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import database
import models


class BillingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ewms_bill_")
        self.db_path = os.path.join(self.tmp, "test.db")
        database.init_db(self.db_path)
        self.db = database.connect(self.db_path)
        self.pid = database.active_project_id(self.db)

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _bill(self, **overrides):
        form = {
            "bill_no": "RA-01",
            "period_start": "2026-04-01",
            "period_end": "2026-04-10",
            "approved_cum": "100",
            "rate": "",
            "diesel_deduction": "10000",
            "other_deduction": "500",
            "gst_mode": "exclusive",
            "gst_rate": "18",
            "tds_rate": "2",
        }
        form.update(overrides)
        return models.save_bill(self.db, self.pid, form)

    def test_project_rate_fallback(self):
        bill_id, errors = self._bill()
        self.assertEqual(errors, [])
        row = models.get_row(self.db, "bills", bill_id, self.pid)
        self.assertEqual(row["rate"], 270.0)
        self.assertEqual(row["gross"], 27000.0)

    def test_exclusive_gst_and_tds(self):
        bill_id, _ = self._bill()
        b = models.get_row(self.db, "bills", bill_id, self.pid)
        self.assertEqual(b["gst_amount"], 4860.0)
        self.assertEqual(b["tds_amount"], 540.0)
        self.assertEqual(b["net_receivable"], 31860.0 - 10000 - 500 - 540)

    def test_inclusive_gst(self):
        bill_id, _ = self._bill(gst_mode="inclusive")
        b = models.get_row(self.db, "bills", bill_id, self.pid)
        self.assertEqual(b["gross"], 27000.0)
        self.assertAlmostEqual(b["gst_amount"], 4118.64, places=2)
        self.assertEqual(b["net_receivable"],
                         round(27000.0 - 10000 - 500 - 457.63, 2))

    def test_without_gst(self):
        bill_id, _ = self._bill(gst_mode="none", gst_rate="")
        b = models.get_row(self.db, "bills", bill_id, self.pid)
        self.assertEqual(b["gst_amount"], 0.0)
        self.assertEqual(b["net_receivable"], 27000.0 - 10000 - 500 - 540)

    def test_validation(self):
        _, errors = self._bill(approved_cum="")
        self.assertTrue(errors)
        _, errors = self._bill(period_start="2026-04-20", period_end="2026-04-10")
        self.assertTrue(any("pehle" in e for e in errors))

    def test_payment_updates_status(self):
        bill_id, _ = self._bill()
        b = models.get_row(self.db, "bills", bill_id, self.pid)
        net = b["net_receivable"]
        models.insert(self.db, "payments", self.pid,
                      {"bill_id": bill_id, "date": "2026-04-20", "amount": str(net)})
        models.refresh_bill_payment(self.db, bill_id, self.pid)
        b = models.get_row(self.db, "bills", bill_id, self.pid)
        self.assertEqual(b["status"], "paid")
        self.assertEqual(b["paid_amount"], net)

    def test_part_payment(self):
        bill_id, _ = self._bill()
        b = models.get_row(self.db, "bills", bill_id, self.pid)
        models.insert(self.db, "payments", self.pid,
                      {"bill_id": bill_id, "date": "2026-04-20", "amount": "5000"})
        models.refresh_bill_payment(self.db, bill_id, self.pid)
        b = models.get_row(self.db, "bills", bill_id, self.pid)
        self.assertEqual(b["status"], "part-paid")
        view = models.bill_view(self.db, self.pid, b)
        self.assertAlmostEqual(view["outstanding"], b["net_receivable"] - 5000, places=2)

    def test_edit_bill_keeps_paid_amount(self):
        bill_id, _ = self._bill()
        models.insert(self.db, "payments", self.pid,
                      {"bill_id": bill_id, "date": "2026-04-20", "amount": "5000"})
        models.refresh_bill_payment(self.db, bill_id, self.pid)
        models.save_bill(self.db, self.pid, {
            "bill_no": "RA-01", "period_start": "2026-04-01", "period_end": "2026-04-10",
            "approved_cum": "110", "gst_mode": "exclusive", "gst_rate": "18", "tds_rate": "2",
            "diesel_deduction": "10000", "other_deduction": "500",
        }, bill_id)
        b = models.get_row(self.db, "bills", bill_id, self.pid)
        self.assertEqual(b["approved_cum"], 110.0)
        self.assertEqual(b["paid_amount"], 5000.0)
        self.assertEqual(b["status"], "part-paid")


if __name__ == "__main__":
    unittest.main()
