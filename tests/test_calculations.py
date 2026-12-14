"""Formula tests. Every number here is checked by hand in the docstring/comment."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import calculations as calc


class TestNumbers(unittest.TestCase):
    def test_indian_number_parsing(self):
        self.assertEqual(calc.num("1,20,000"), 120000.0)
        self.assertEqual(calc.num("₹ 270.50"), 270.5)
        self.assertEqual(calc.num("Rs. 1,000"), 1000.0)
        self.assertIsNone(calc.num(""))
        self.assertIsNone(calc.num("NOT ENTERED"))
        self.assertIsNone(calc.num(None))

    def test_div_never_crashes(self):
        self.assertIsNone(calc.div(10, 0))
        self.assertIsNone(calc.div(None, 5))
        self.assertEqual(calc.div(10, 4), 2.5)

    def test_percent(self):
        self.assertEqual(calc.pct(25, 200), 12.5)
        self.assertIsNone(calc.pct(1, 0))


class TestVolumes(unittest.TestCase):
    def test_loose_bank_roundtrip(self):
        loose = calc.loose_volume(100, 0.25)          # 125
        self.assertEqual(loose, 125.0)
        self.assertEqual(calc.bank_volume(loose, 0.25), 100.0)

    def test_compacted(self):
        self.assertEqual(calc.compacted_volume(100, 0.9), 90.0)

    def test_tonnes(self):
        self.assertEqual(calc.tonnes_from_cum(10, 1.8), 18.0)
        self.assertEqual(calc.cum_from_tonnes(18, 1.8), 10.0)
        self.assertIsNone(calc.cum_from_tonnes(18, 0))

    def test_body_cft_to_cum(self):
        self.assertAlmostEqual(calc.body_volume_cum(353.147), 10.0, places=3)

    def test_payload_volume(self):
        # 18 t legal payload at 1.8 t/cum = 10 cum, not one full body
        self.assertAlmostEqual(calc.payload_volume_cum(18, 1.8), 10.0)

    def test_payable_uses_lowest_and_payload_cap(self):
        # measured 12, estimated 11, approved 10 -> 10
        self.assertEqual(calc.trip_payable_cum(12, 11, 10), 10.0)
        # payload 18 t / 1.8 = 10 cum caps measured 12
        self.assertEqual(calc.trip_payable_cum(12, 12, 12, 0, 18, 1.8), 10.0)
        # rejection is subtracted
        self.assertEqual(calc.trip_payable_cum(10, 10, 10, 2), 8.0)
        # never negative
        self.assertEqual(calc.trip_payable_cum(1, 1, 1, 5), 0.0)
        # nothing entered -> None, not zero
        self.assertIsNone(calc.trip_payable_cum(None, None, None))

    def test_reconcile(self):
        r = calc.reconcile({"trip": 100, "weighbridge": 102, "survey": 98, "client": 95})
        self.assertEqual(r["reference"], "client")
        self.assertEqual(r["max_variance_percent"], round((102 - 95) / 95 * 100, 2))


class TestTime(unittest.TestCase):
    def test_parse_hhmm(self):
        self.assertEqual(calc.parse_hhmm("07:30"), 450)
        self.assertEqual(calc.parse_hhmm("7.30"), 450)
        self.assertIsNone(calc.parse_hhmm("25:00"))
        self.assertIsNone(calc.parse_hhmm(""))

    def test_midnight_rollover(self):
        self.assertEqual(calc.minutes_between("23:30", "00:30"), 60)

    def test_trip_times(self):
        t = calc.trip_times("07:00", "07:15", "08:15", "08:30", 10, 30)
        self.assertEqual(t["loading_min"], 15)
        self.assertEqual(t["loaded_travel_min"], 60)
        self.assertEqual(t["unloading_min"], 15)
        self.assertEqual(t["empty_return_min"], 20.0)
        self.assertEqual(t["cycle_min"], 110.0)

    def test_trips_per_shift_rounds_down(self):
        self.assertEqual(calc.trips_per_shift(110, 12, 1.0), 6)
        self.assertEqual(calc.trips_per_shift(110, 10, 0.8), 4)
        self.assertIsNone(calc.trips_per_shift(0, 12))

    def test_shift_effective_hours(self):
        self.assertEqual(calc.shift_effective_hours(12, 1, 0.5, 0.5, 0.5, 0), 9.5)
        self.assertEqual(calc.shift_effective_hours(12, 20), 0.0)


class TestMachines(unittest.TestCase):
    def test_excavator_realistic(self):
        # 1 cum bucket, 24 s cycle, 0.85 fill, 0.75 efficiency -> 95.625 cum/h
        self.assertAlmostEqual(calc.excavator_hourly(1, 24, 0.85, 0.75), 95.625, places=3)
        self.assertIsNone(calc.excavator_hourly(1, 0))

    def test_dozer(self):
        v = calc.dozer_hourly(4, 60, 0.8, 0.9, 0.9, 0.75)
        self.assertAlmostEqual(v, 3600 / 60 * 4 * 0.8 * 0.9 * 0.9 * 0.75, places=3)

    def test_fleet_tonnes(self):
        self.assertEqual(calc.fleet_hourly_tonnes(100, 1.8), 180.0)


class TestDiesel(unittest.TestCase):
    def test_efficiency(self):
        self.assertEqual(calc.fuel_efficiency(300, 60), 5.0)
        self.assertIsNone(calc.fuel_efficiency(300, 0))

    def test_litres_per_hour(self):
        self.assertEqual(calc.litres_per_hour(90, 9), 10.0)

    def test_standard_and_deduction(self):
        self.assertEqual(calc.standard_fuel(10, 9), 90.0)
        self.assertEqual(calc.diesel_deduction(100, 90), 9000.0)
        self.assertEqual(calc.diesel_variance(100, 90), {"litres": 10.0, "percent": 11.11})


class TestBilling(unittest.TestCase):
    def test_exclusive_gst(self):
        # 100 cum x 270 = 27000 gross; GST 18% = 4860; TDS 2% of 27000 = 540
        b = calc.bill_totals(100, 270, "exclusive", 0.18, 0.02)
        self.assertEqual(b["gross"], 27000.0)
        self.assertEqual(b["taxable"], 27000.0)
        self.assertEqual(b["gst"], 4860.0)
        self.assertEqual(b["invoice_total"], 31860.0)
        self.assertEqual(b["tds"], 540.0)
        self.assertEqual(b["net_receivable"], 31320.0)

    def test_inclusive_gst(self):
        b = calc.bill_totals(100, 270, "inclusive", 0.18, 0.02)
        # gross already contains GST -> taxable = gross / 1.18
        self.assertEqual(b["gross"], 27000.0)
        self.assertAlmostEqual(b["taxable"], 22881.36, places=2)
        self.assertAlmostEqual(b["gst"], 4118.64, places=2)
        self.assertEqual(b["invoice_total"], 27000.0)
        self.assertAlmostEqual(b["tds"], 457.63, places=2)

    def test_none_gst(self):
        b = calc.bill_totals(100, 270, "none", 0.18, 0.0)
        self.assertEqual(b["gst"], 0.0)
        self.assertEqual(b["net_receivable"], 27000.0)

    def test_diesel_and_other_deduction(self):
        b = calc.bill_totals(100, 270, "exclusive", 0.18, 0.02, 10000, 500)
        self.assertEqual(b["net_receivable"], 31860.0 - 10000 - 540 - 500)
        # TDS is on taxable value, never on the diesel deduction
        self.assertEqual(b["tds"], 540.0)

    def test_missing_quantity(self):
        self.assertIsNone(calc.bill_totals(None, 270))

    def test_status_and_overdue(self):
        from datetime import date
        s = calc.bill_status(1000, 0, None, "2000-01-01", date(2026, 1, 1))
        self.assertEqual(s["status"], "submitted")
        self.assertEqual(s["outstanding"], 1000.0)
        self.assertTrue(s["overdue"])
        s = calc.bill_status(1000, 400, "2025-01-01", None)
        self.assertEqual(s["status"], "part-paid")
        self.assertEqual(s["outstanding"], 600.0)
        s = calc.bill_status(1000, 1000)
        self.assertEqual(s["status"], "paid")


class TestWorkingCapital(unittest.TestCase):
    def test_normal(self):
        # 10 lakh mobilisation, 9 lakh/month, 30 + 10 = 40 gap days -> 12 lakh operating
        w = calc.working_capital(1000000, 900000, 30, 10, 0, 10)
        self.assertEqual(w["daily_opex"], 30000.0)
        self.assertEqual(w["cash_gap_days"], 40)
        self.assertEqual(w["operating_cash_need"], 1200000.0)
        self.assertEqual(w["reserve"], 220000.0)
        self.assertEqual(w["required_working_capital"], 2420000.0)

    def test_missing_monthly_cost_is_not_zero(self):
        self.assertIsNone(calc.working_capital(1000000, None))

    def test_scenarios_ordered(self):
        s = calc.wc_scenarios(1000000, 900000, 10, 10)
        self.assertLess(s["best"]["required_working_capital"],
                        s["normal"]["required_working_capital"])
        self.assertLess(s["normal"]["required_working_capital"],
                        s["worst"]["required_working_capital"])

    def test_normal_scenario_matches_direct_calculation(self):
        direct = calc.working_capital(1000000, 900000, 30, 10, 0, 10)
        scenarios = calc.wc_scenarios(1000000, 900000, 10, 10)
        self.assertEqual(scenarios["normal"]["total_gap_days"], 40)
        self.assertEqual(scenarios["normal"]["required_working_capital"],
                         direct["required_working_capital"])


class TestFinance(unittest.TestCase):
    def test_summary(self):
        # 300000 cum contract, 0 done, rate 270, fixed 10 lakh, variable 150/cum, diesel 20/cum
        f = calc.finance_summary(300000, 0, 270, 1000000, 150, 20)
        self.assertEqual(f["contribution_per_cum"], 100.0)
        self.assertEqual(f["breakeven_cum"], 10000.0)
        self.assertEqual(f["projected_revenue"], 81000000.0)
        self.assertEqual(f["projected_profit"], 30000000.0 - 1000000.0)

    def test_breakeven_none_when_negative_contribution(self):
        f = calc.finance_summary(1000, 0, 100, 500, 120, 0)
        self.assertIsNone(f["breakeven_cum"])

    def test_sensitivity(self):
        rows = calc.sensitivity([200000, 300000, 400000], 270, 1000000, 150, 20)
        self.assertEqual(len(rows), 3)
        self.assertLess(rows[0]["profit"], rows[1]["profit"])
        self.assertLess(rows[1]["profit"], rows[2]["profit"])


class TestPlanner(unittest.TestCase):
    def test_transport_bottleneck(self):
        r = calc.planner(10, 20, 7.5, 30, 12, 6, 10, 10, 16, 0.8, 500)
        # cycle = 12 + 6 + 10 + 2*(7.5/30*60) = 58 min; 10h*80% = 480 min -> 8 trips
        self.assertEqual(r["cycle_min"], 58.0)
        self.assertEqual(r["trips_per_tipper"], 8)
        self.assertEqual(r["trips_total"], 80.0)
        self.assertEqual(r["daily_cum"], 1280.0)
        self.assertEqual(r["bottleneck"], "transport")

    def test_excavator_bottleneck(self):
        r = calc.planner(20, 1, 7.5, 30, 12, 6, 10, 10, 16, 0.8, 50)
        self.assertEqual(r["bottleneck"], "excavator")
        self.assertEqual(r["daily_cum"], 400.0)   # 50 * 10 * 0.8 * 1
        self.assertLess(r["daily_cum"], r["transport_cum"])

    def test_missing_input(self):
        self.assertIsNone(calc.planner(None, 2, 7.5, 30, 12, 6, 10, 10, 16))

    def test_fleet_comparison(self):
        rows = calc.fleet_comparison([6, 10], excavators=2, lead_km=7.5, speed_kmph=30,
                                     load_min=12, unload_min=6, wait_min=10,
                                     productive_hours=10, cum_per_trip=16, efficiency=0.8,
                                     excavator_hourly_cum=90)
        self.assertLess(rows[0]["daily_cum"], rows[1]["daily_cum"])


class TestCompletion(unittest.TestCase):
    def test_forecast(self):
        from datetime import date
        # 10 production days counted inclusively (1 Jan to 10 Jan), 500 done of 1000
        f = calc.completion_forecast(1000, 500, "2026-01-01", date(2026, 1, 10))
        self.assertEqual(f["percent"], 50.0)
        self.assertEqual(f["remaining_cum"], 500.0)
        self.assertEqual(f["daily_rate"], 50.0)
        self.assertEqual(f["eta_date"], "2026-01-20")

    def test_zero_contract(self):
        f = calc.completion_forecast(0, 100, "2026-01-01")
        self.assertIsNone(f["percent"])
        self.assertIsNone(f["eta_date"])

    def test_rate_measured_from_first_activity(self):
        from datetime import date
        # 1000 cum done in 10 working days inside a project that started 100 days ago
        f = calc.completion_forecast(300000, 1000, "2026-01-01", date(2026, 4, 10),
                                     active_since="2026-04-01")
        self.assertEqual(f["daily_rate"], 100.0)
        self.assertIsNotNone(f["eta_date"])

if __name__ == "__main__":
    unittest.main()
