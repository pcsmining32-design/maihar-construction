"""Clearly-marked DEMO data.

Every inserted row carries "[DEMO]" in its notes column, and the dashboard shows a banner
while demo rows exist. `clear()` removes only those marked rows. No real project result is
ever presented as this data.

The numbers are internally consistent: 4 tippers x 6 trips x 10 days, realistic diesel
litres per trip, and two short running-bill periods that together cover the same 10 days.
"""
from datetime import date, timedelta

import calculations as calc
import database
import models

TAG = "[DEMO]"

TIPPERS = [
    # reg_no, owner, model, year, empty_t, gvw_t, payload_t, body_cft, rent, driver
    ("OD-14-DEMO-01", "DEMO Owner A", "Tata Signa 3118.T", 2021, 16.0, 38.0, 22.0, 570, 95000, "Demo Driver 1"),
    ("OD-14-DEMO-02", "DEMO Owner B", "Tata Signa 2823.K", 2020, 15.2, 35.0, 19.8, 510, 90000, "Demo Driver 2"),
    ("OD-14-DEMO-03", "DEMO Owner C", "Ashok Leyland 3520", 2022, 17.0, 40.0, 23.0, 610, 105000, "Demo Driver 3"),
    ("OD-14-DEMO-04", "DEMO Owner D", "BharatBenz 3532", 2019, 16.5, 37.0, 20.5, 540, 92000, "Demo Driver 4"),
]
CAMPERS = [
    ("OD-14-DEMO-05", "DEMO Owner E", "Bolero Camper", 2022, "Demo Driver 5"),
    ("OD-14-DEMO-06", "DEMO Owner F", "Bolero Camper", 2023, "Demo Driver 6"),
]
MACHINES = [
    # name, kind, model, bucket, cycle, blade, hp, monthly rent
    ("DEMO-EXC-01", "excavator", "Tata Hitachi EX 210", 1.0, 24, None, 140, 180000),
    ("DEMO-DOZ-01", "dozer", "Caterpillar D6", None, None, 4.2, 350, 260000),
]


def _has_demo(db, pid):
    for table in ("trips", "diesel", "expenses", "bills", "payments", "vehicles", "machines"):
        if db.execute(f"SELECT 1 FROM {table} WHERE project_id=? AND notes LIKE ? LIMIT 1",
                      (pid, f"%{TAG}%")).fetchone():
            return True
    return False


def demo_active(db, pid):
    return _has_demo(db, pid)


def _hhmm(total_minutes):
    return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"


def _sum(db, table, column, pid, a, b):
    row = db.execute(
        f"SELECT COALESCE(SUM({column}),0) s FROM {table} "
        "WHERE project_id=? AND notes LIKE ? AND date BETWEEN ? AND ?",
        (pid, f"%{TAG}%", a, b)).fetchone()
    return calc.num(row["s"], 0) or 0


def load(db, pid, start=None):
    if _has_demo(db, pid):
        return {"vehicles": 0, "trips": 0, "expenses": 0, "bills": 0, "diesel": 0,
                "skipped": True}
    p = models.get_project(db, pid)
    rate = calc.num(p["rate_per_cum"], 270) or 270
    diesel_rate = calc.num(p["diesel_rate"], 90) or 90
    density = calc.num(p["soil_density"], 1.8) or 1.8
    start = start or (date.today() - timedelta(days=9))
    notes = f"{TAG} Sample data for training and UI check only."
    days = [(start + timedelta(days=i)).isoformat() for i in range(10)]

    vids = {}
    for reg, owner, model, year, empty, gvw, payload, cft, rent, driver in TIPPERS:
        cur = db.execute(
            "INSERT INTO vehicles(project_id,reg_no,kind,owner,make_model,year,empty_weight_t,"
            "gvw_t,legal_payload_t,body_cft,body_cum,driver_name,monthly_rent,insurance_expiry,"
            "fitness_expiry,permit_expiry,puc_expiry,notes) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, reg, "tipper", owner, model, year, empty, gvw, payload, cft,
             round(cft / 35.3147, 2), driver, rent,
             (date.today() + timedelta(days=120)).isoformat(),
             (date.today() + timedelta(days=200)).isoformat(),
             (date.today() + timedelta(days=90)).isoformat(),
             (date.today() + timedelta(days=45)).isoformat(), notes))
        vids[reg] = cur.lastrowid
    for reg, owner, model, year, driver in CAMPERS:
        cur = db.execute(
            "INSERT INTO vehicles(project_id,reg_no,kind,owner,make_model,year,empty_weight_t,"
            "gvw_t,legal_payload_t,body_cft,body_cum,driver_name,monthly_rent,insurance_expiry,"
            "fitness_expiry,permit_expiry,puc_expiry,notes) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, reg, "camper", owner, model, year, 1.8, 2.8, 1.0, 0, 0,
             driver, 32000,
             (date.today() + timedelta(days=150)).isoformat(),
             (date.today() + timedelta(days=210)).isoformat(),
             (date.today() + timedelta(days=100)).isoformat(),
             (date.today() + timedelta(days=60)).isoformat(), notes))
        vids[reg] = cur.lastrowid

    for name, kind, model, bucket, cycle, blade, hp, rent in MACHINES:
        db.execute(
            "INSERT INTO machines(project_id,name,kind,model,bucket_cum,cycle_sec,blade_cum,"
            "hp,hourly_rate,monthly_rent,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (pid, name, kind, model, bucket, cycle, blade, hp, round(rent / 300, 2), rent, notes))

    # ---------------- trips: 4 tippers x 6 trips x 10 days
    trip_count = 0
    for day in days:
        for reg, *_ in TIPPERS:
            payload = [t for t in TIPPERS if t[0] == reg][0][6]
            per_trip = round(min(payload / density * 0.92, 12.5), 2)
            for trip_no in range(6):
                base = 7 * 60 + trip_no * 95      # 07:00, 08:35, 10:10, 11:45, 13:20, 14:55
                db.execute(
                    "INSERT INTO trips(project_id,date,vehicle_id,driver,load_time,depart_time,"
                    "arrive_time,unload_time,load_point,dump_point,one_way_km,trips,measured_cum,"
                    "estimated_cum,approved_cum,rejected_cum,notes) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (pid, day, vids[reg], [t for t in TIPPERS if t[0] == reg][0][9],
                     _hhmm(base), _hhmm(base), _hhmm(base + 55), _hhmm(base + 75),
                     "DEMO Pit-1", "DEMO Fill-2", 7.5, 1,
                     round(per_trip + 0.3, 2), round(per_trip + 0.1, 2), per_trip, 0, notes))
                trip_count += 1

    # ---------------- diesel: realistic litres, all marked DEMO
    diesel_count = 0
    tipper_litres = 20      # 6 trips x ~3.3 L per 15 km round trip
    camper_litres = 8
    for reg in list(vids):
        is_tipper = reg.startswith("OD-14-DEMO-0") and reg[-1] in "1234"
        litres = tipper_litres if is_tipper else camper_litres
        km = 90 if is_tipper else 70
        for day in days:
            db.execute(
                "INSERT INTO diesel(project_id,date,entity_type,entity_id,entity_label,opening_l,"
                "issued_l,consumed_l,closing_l,hours,km,slip_no,rate,deduction_amount,reconciled,notes)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, day, "vehicle", vids[reg], reg, 40, litres + 5, litres, 45,
                 9.0 if is_tipper else 6.0, km,
                 f"DEMO-SLIP-{day[5:].replace('-', '')}-{vids[reg]}",
                 diesel_rate, litres * diesel_rate, 1, notes))
            diesel_count += 1
    for name, kind, *_rest in MACHINES:
        hours = 9.0
        litres = 100 if kind == "excavator" else 70
        for day in days:
            db.execute(
                "INSERT INTO diesel(project_id,date,entity_type,entity_id,entity_label,opening_l,"
                "issued_l,consumed_l,closing_l,hours,slip_no,rate,deduction_amount,reconciled,notes)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, day, "machine", None, name, 60, litres + 10, litres, 70, hours,
                 f"DEMO-SLIP-M-{day[5:].replace('-', '')}-{name[-2:]}",
                 diesel_rate, litres * diesel_rate, 1, notes))
            diesel_count += 1

    for day in days:
        db.execute(
            "INSERT INTO shifts(project_id,date,scheduled_h,productive_h,break_h,maintenance_h,"
            "breakdown_h,weather_h,other_h,notes) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (pid, day, 12, 9.5, 1.0, 0.5, 0.5, 0.5, 0, notes))
        db.execute(
            "INSERT INTO measurements(project_id,date,method,location,loose_cum,bank_cum,"
            "compacted_cum,tonnes,approved_cum,notes) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (pid, day, "survey", f"DEMO CH 0+{days.index(day) * 30}", 620, 496, 446.4, 892.8, 480, notes))

    expenses = [
        ("mobilisation", "DEMO Tipper advance (4 vehicles)", 400000, "DEMO Transport Co"),
        ("mobilisation", "DEMO Excavator mobilisation", 150000, "DEMO Equipment Co"),
        ("mobilisation", "DEMO Dozer mobilisation", 120000, "DEMO Equipment Co"),
        ("mobilisation", "DEMO Site establishment + office", 180000, "DEMO Supplier"),
        ("mobilisation", "DEMO Safety equipment", 45000, "DEMO Safety Mart"),
        ("mobilisation", "DEMO Labour mobilisation", 60000, "DEMO Labour Contractor"),
        ("vehicle", "DEMO Tipper monthly rent (4)", 382000, "DEMO Owners"),
        ("vehicle", "DEMO Camper rent (2)", 64000, "DEMO Owners"),
        ("staff", "DEMO Driver salary (6)", 150000, "DEMO Staff"),
        ("staff", "DEMO Operator salary (3)", 105000, "DEMO Staff"),
        ("staff", "DEMO Supervisor salary", 35000, "DEMO Staff"),
        ("maintenance", "DEMO Tyre and maintenance", 85000, "DEMO Tyre House"),
        ("statutory", "DEMO Insurance and permit", 42000, "DEMO Agent"),
        ("rent", "DEMO Site office rent", 25000, "DEMO Landlord"),
        ("operating", "DEMO Food and accommodation", 90000, "DEMO Mess"),
        ("operating", "DEMO Emergency reserve used", 30000, "DEMO Misc"),
        ("operating", "DEMO Diesel handling charges", 12000, "DEMO Supplier"),
        ("operating", "DEMO Water and electricity", 18000, "DEMO Utility"),
    ]
    for cat, head, amount, paid_to in expenses:
        db.execute(
            "INSERT INTO expenses(project_id,date,category,head,amount,paid_to,mode,is_capex,notes)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (pid, start.isoformat(), cat, head, amount, paid_to, "bank",
             1 if cat == "mobilisation" else 0, notes))

    # ---------------- two running bills that together cover the 10 demo days
    total_cum = _sum(db, "trips", "approved_cum", pid, days[0], days[-1])
    bill_specs = [
        ("DEMO-BILL-1", days[0], days[4]),
        ("DEMO-BILL-2", days[5], days[9]),
    ]
    bills = []
    for bill_no, a, b in bill_specs:
        cum = round(_sum(db, "trips", "approved_cum", pid, a, b), 2)
        diesel = round(_sum(db, "diesel", "deduction_amount", pid, a, b), 2)
        totals = calc.bill_totals(cum, rate, p["gst_mode"] or "exclusive",
                                  (calc.num(p["gst_rate"], 18) or 0) / 100,
                                  (calc.num(p["tds_rate"], 2) or 0) / 100,
                                  diesel, 0)
        cur = db.execute(
            "INSERT INTO bills(project_id,bill_no,period_start,period_end,approved_cum,rate,gross,"
            "diesel_deduction,other_deduction,gst_mode,gst_rate,gst_amount,tds_rate,tds_amount,"
            "net_receivable,submitted_on,certified_on,expected_on,paid_amount,status,notes) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, bill_no, a, b, cum, rate, totals["gross"], diesel, 0,
             p["gst_mode"] or "exclusive", calc.num(p["gst_rate"], 18), totals["gst"],
             calc.num(p["tds_rate"], 2), totals["tds"], totals["net_receivable"], b,
             (date.fromisoformat(b) + timedelta(days=2)).isoformat(),
             (date.fromisoformat(b) + timedelta(days=12)).isoformat(),
             0, "submitted", notes))
        bills.append((cur.lastrowid, calc.num(totals["net_receivable"], 0) or 0))

    if bills:
        first_bill, first_net = bills[0]
        paid = round(max(0.0, first_net) * 0.5, 2)
        if paid > 0:
            db.execute(
                "INSERT INTO payments(project_id,bill_id,date,amount,mode,ref,notes) "
                "VALUES(?,?,?,?,?,?,?)",
                (pid, first_bill, days[-1], paid, "bank",
                 "DEMO-UTR-0001", notes))
        models.refresh_bill_payment(db, first_bill, pid)
    db.commit()
    database.audit(db, "demo_load", "database", None, pid, "DEMO data loaded")
    return {"vehicles": len(vids) + len(MACHINES), "trips": trip_count,
            "expenses": len(expenses), "bills": len(bills), "diesel": diesel_count,
            "cum": round(total_cum, 2), "skipped": False}


def clear(db, pid):
    removed = 0
    used_vehicle_ids = [r["id"] for r in db.execute(
        "SELECT id FROM vehicles WHERE project_id=? AND notes LIKE ?", (pid, f"%{TAG}%")).fetchall()]
    used_machine_ids = [r["id"] for r in db.execute(
        "SELECT id FROM machines WHERE project_id=? AND notes LIKE ?", (pid, f"%{TAG}%")).fetchall()]
    for table in ("payments", "bills", "trips", "diesel", "shifts", "measurements", "expenses"):
        cur = db.execute(f"DELETE FROM {table} WHERE project_id=? AND notes LIKE ?",
                         (pid, f"%{TAG}%"))
        removed += cur.rowcount
    for vid in used_vehicle_ids:
        cur = db.execute("DELETE FROM vehicles WHERE id=? AND project_id=?", (vid, pid))
        removed += cur.rowcount
    for mid in used_machine_ids:
        cur = db.execute("DELETE FROM machines WHERE id=? AND project_id=?", (mid, pid))
        removed += cur.rowcount
    db.commit()
    database.audit(db, "demo_clear", "database", None, pid, f"{removed} DEMO rows removed")
    return removed
