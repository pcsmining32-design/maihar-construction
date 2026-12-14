"""Field definitions + generic CRUD + dashboard aggregation.

One place defines every form, so the HTML stays small and consistent. All rows are scoped
to a project_id, which is what makes multiple projects (Meramandali, Joda, ...) safe.
"""
from datetime import date, datetime, timedelta

import calculations as calc
from database import audit

# ----------------------------------------------------------------------------- field specs

def f(key, label, kind="text", **kw):
    return {"key": key, "label": label, "type": kind, **kw}


VEHICLE_KINDS = [("tipper", "12-tyre tipper"), ("camper", "Bolero camper / support"),
                 ("other", "Other")]
MACHINE_KINDS = [("excavator", "Excavator"), ("dozer", "Dozer"), ("loader", "Loader"),
                 ("other", "Other")]
EXPENSE_CATEGORIES = [
    ("mobilisation", "Mobilisation (one time)"),
    ("operating", "Operating expense"),
    ("staff", "Staff salary"),
    ("vehicle", "Vehicle rental / EMI"),
    ("rent", "Rent / land / office"),
    ("maintenance", "Maintenance / tyre"),
    ("statutory", "Permit / insurance / statutory"),
    ("other", "Other"),
]

ENTITIES = {
    "vehicles": {
        "title": "Vehicles",
        "title_hi": "वाहन",
        "fields": [
            f("reg_no", "Registration number", required=True),
            f("kind", "Type", "select", options=VEHICLE_KINDS, default="tipper"),
            f("owner", "Owner name"),
            f("make_model", "Make / model"),
            f("year", "Year", "number", step="1"),
            f("empty_weight_t", "Empty weight (t)", "number", step="0.01"),
            f("gvw_t", "RC gross vehicle weight (t)", "number", step="0.01",
              help="GVW and axle load limits are legal limits; payload is GVW minus empty weight."),
            f("legal_payload_t", "Legal payload (t)", "number", step="0.01"),
            f("body_cft", "Body volume (cubic feet)", "number", step="0.1"),
            f("body_cum", "Body volume (cum)", "number", step="0.01",
              help="Khali chhodo to cubic feet se khud calculate ho jayega."),
            f("insurance_expiry", "Insurance expiry", "date"),
            f("fitness_expiry", "Fitness expiry", "date"),
            f("permit_expiry", "Permit expiry", "date"),
            f("puc_expiry", "PUC expiry", "date"),
            f("driver_name", "Driver name"),
            f("driver_phone", "Driver phone"),
            f("monthly_rent", "Monthly rent (Rs)", "number", step="1"),
            f("emi", "Monthly EMI (Rs)", "number", step="1"),
            f("notes", "Notes", "textarea"),
        ],
        "list": ["reg_no", "kind", "owner", "legal_payload_t", "body_cum", "driver_name",
                 "monthly_rent", "insurance_expiry"],
        "search": ["reg_no", "owner", "driver_name", "make_model"],
    },
    "machines": {
        "title": "Excavator / Dozer",
        "title_hi": "मशीन",
        "fields": [
            f("name", "Machine name / number", required=True),
            f("kind", "Type", "select", options=MACHINE_KINDS, default="excavator"),
            f("model", "Make / model"),
            f("bucket_cum", "Bucket capacity (cum)", "number", step="0.01"),
            f("cycle_sec", "Cycle time (seconds)", "number", step="1"),
            f("blade_cum", "Blade capacity (cum, dozer)", "number", step="0.01"),
            f("hp", "Engine HP", "number", step="1"),
            f("hourly_rate", "Hourly rate (Rs)", "number", step="1"),
            f("monthly_rent", "Monthly rent (Rs)", "number", step="1"),
            f("emi", "Monthly EMI (Rs)", "number", step="1"),
            f("notes", "Notes", "textarea"),
        ],
        "list": ["name", "kind", "model", "bucket_cum", "cycle_sec", "hourly_rate", "monthly_rent"],
        "search": ["name", "model", "kind"],
    },
    "trips": {
        "title": "Trips",
        "title_hi": "ट्रिप",
        "fields": [
            f("date", "Date", "date", required=True),
            f("vehicle_id", "Vehicle", "fk", table="vehicles", label_field="reg_no"),
            f("driver", "Driver"),
            f("load_time", "Loading start", "time"),
            f("depart_time", "Loaded departure", "time"),
            f("arrive_time", "Arrival at dump", "time"),
            f("unload_time", "Unloading end", "time"),
            f("load_point", "Loading point"),
            f("dump_point", "Dumping point"),
            f("one_way_km", "One-way distance (km)", "number", step="0.1"),
            f("trips", "Number of trips", "number", step="1", default="1"),
            f("measured_cum", "Measured cum", "number", step="0.01"),
            f("estimated_cum", "Estimated cum", "number", step="0.01"),
            f("approved_cum", "Client approved cum", "number", step="0.01"),
            f("rejected_cum", "Rejected cum", "number", step="0.01"),
            f("delay_reason", "Delay reason"),
            f("notes", "Notes", "textarea"),
        ],
        "list": ["date", "vehicle_id", "driver", "one_way_km", "trips", "measured_cum",
                 "approved_cum", "rejected_cum"],
        "search": ["driver", "load_point", "dump_point", "delay_reason"],
        "computed": ["payable_cum", "cycle_min"],
    },
    "diesel": {
        "title": "Diesel",
        "title_hi": "डीजल",
        "fields": [
            f("date", "Date", "date", required=True),
            f("entity_type", "Issued to", "select",
              options=[("vehicle", "Vehicle"), ("machine", "Machine")], default="vehicle"),
            f("entity_label", "Vehicle / machine no."),
            f("opening_l", "Opening balance (L)", "number", step="0.1"),
            f("issued_l", "Diesel issued (L)", "number", step="0.1"),
            f("consumed_l", "Diesel consumed (L)", "number", step="0.1"),
            f("closing_l", "Closing balance (L)", "number", step="0.1"),
            f("hours", "Running hours", "number", step="0.1"),
            f("km", "Kilometres", "number", step="0.1"),
            f("slip_no", "Tata Steel issue slip no."),
            f("rate", "Rate (Rs/L)", "number", step="0.01",
              help="Khali chhodo to project ka diesel rate use hoga."),
            f("deduction_amount", "Deduction amount (Rs)", "number", step="0.01"),
            f("reconciled", "Reconciled with slip", "bool"),
            f("notes", "Notes", "textarea"),
        ],
        "list": ["date", "entity_type", "entity_label", "issued_l", "consumed_l", "hours",
                 "km", "slip_no", "deduction_amount", "reconciled"],
        "search": ["entity_label", "slip_no", "notes"],
    },
    "shifts": {
        "title": "12-hour shift",
        "title_hi": "शिफ्ट",
        "fields": [
            f("date", "Date", "date", required=True),
            f("scheduled_h", "Scheduled hours", "number", step="0.1", default="12"),
            f("productive_h", "Actual productive hours", "number", step="0.1"),
            f("break_h", "Break (h)", "number", step="0.1"),
            f("maintenance_h", "Maintenance (h)", "number", step="0.1"),
            f("breakdown_h", "Breakdown (h)", "number", step="0.1"),
            f("weather_h", "Weather delay (h)", "number", step="0.1"),
            f("other_h", "Other stoppage (h)", "number", step="0.1"),
            f("notes", "Notes", "textarea"),
        ],
        "list": ["date", "scheduled_h", "productive_h", "breakdown_h", "weather_h"],
        "search": ["notes"],
    },
    "measurements": {
        "title": "Measurements",
        "title_hi": "माप",
        "fields": [
            f("date", "Date", "date", required=True),
            f("method", "Method", "select", options=[
                ("survey", "Survey"), ("weighbridge", "Weighbridge"),
                ("body", "Truck body measurement"), ("cross_section", "Cross-section"),
                ("levels", "Pre/post levels")], default="survey"),
            f("location", "Location / chainage"),
            f("loose_cum", "Loose cum", "number", step="0.01"),
            f("bank_cum", "Bank cum", "number", step="0.01"),
            f("compacted_cum", "Compacted cum", "number", step="0.01"),
            f("tonnes", "Weight (tonnes)", "number", step="0.01"),
            f("approved_cum", "Client approved cum", "number", step="0.01"),
            f("notes", "Notes", "textarea"),
        ],
        "list": ["date", "method", "location", "bank_cum", "tonnes", "approved_cum"],
        "search": ["location", "method", "notes"],
    },
    "expenses": {
        "title": "Expenses",
        "title_hi": "खर्च",
        "fields": [
            f("date", "Date", "date", required=True),
            f("category", "Category", "select", options=EXPENSE_CATEGORIES, default="operating"),
            f("head", "Head (what was paid for)", required=True),
            f("amount", "Amount (Rs)", "number", step="0.01", required=True),
            f("paid_to", "Paid to"),
            f("mode", "Mode", "select", options=[("cash", "Cash"), ("bank", "Bank"),
                                                  ("upi", "UPI"), ("cheque", "Cheque")],
              default="bank"),
            f("notes", "Notes", "textarea"),
        ],
        "list": ["date", "category", "head", "amount", "paid_to", "mode"],
        "search": ["head", "paid_to", "notes"],
    },
    "bills": {
        "title": "Running bills",
        "title_hi": "बिल",
        "fields": [
            f("bill_no", "Bill number"),
            f("period_start", "Period start", "date", required=True),
            f("period_end", "Period end", "date", required=True),
            f("approved_cum", "Approved cum this bill", "number", step="0.01", required=True),
            f("rate", "Rate per cum (Rs)", "number", step="0.01",
              help="Khali = project rate."),
            f("diesel_deduction", "Diesel deduction (Rs)", "number", step="0.01"),
            f("other_deduction", "Other deduction (Rs)", "number", step="0.01"),
            f("gst_mode", "GST treatment", "select", options=[
                ("none", "Without GST"), ("inclusive", "GST included in rate"),
                ("exclusive", "GST extra")], default="exclusive"),
            f("gst_rate", "GST %", "number", step="0.01", help="18 ka matlab 18%."),
            f("tds_rate", "TDS % (1 or 2)", "number", step="0.01"),
            f("submitted_on", "Submitted on", "date"),
            f("certified_on", "Certified on", "date"),
            f("expected_on", "Expected payment date", "date"),
            f("paid_on", "Actual payment date", "date"),
            f("notes", "Notes", "textarea"),
        ],
        "list": ["bill_no", "period_start", "period_end", "approved_cum", "gross",
                 "diesel_deduction", "net_receivable", "status"],
        "search": ["bill_no", "notes"],
    },
    "payments": {
        "title": "Payments received",
        "title_hi": "भुगतान",
        "fields": [
            f("bill_id", "Against bill", "fk", table="bills", label_field="bill_no"),
            f("date", "Date", "date", required=True),
            f("amount", "Amount received (Rs)", "number", step="0.01", required=True),
            f("mode", "Mode", "select", options=[("bank", "Bank"), ("cheque", "Cheque"),
                                                  ("upi", "UPI"), ("cash", "Cash")],
              default="bank"),
            f("ref", "UTR / reference"),
            f("notes", "Notes", "textarea"),
        ],
        "list": ["date", "bill_id", "amount", "mode", "ref"],
        "search": ["ref", "notes"],
    },
}

# ----------------------------------------------------------------------------- helpers

def columns(db, table):
    return [r["name"] for r in db.execute(f"PRAGMA table_info({table})").fetchall()]


def entity_fields(entity):
    return ENTITIES[entity]["fields"]


PROJECT_FIELDS = [
    f("name", "Project name", required=True),
    f("client", "Client"),
    f("site", "Site / location"),
    f("work_type", "Work type"),
    f("rate_per_cum", "Contract rate (Rs per cum)", "number", step="0.01", required=True),
    f("contract_qty", "Contract quantity (cum)", "number", step="0.01", required=True),
    f("qty_low", "Quantity low estimate (cum)", "number", step="0.01"),
    f("qty_high", "Quantity high estimate (cum)", "number", step="0.01"),
    f("start_date", "Start date", "date"),
    f("end_date", "End date", "date"),
    f("lead_km", "Average lead (km, one way)", "number", step="0.1"),
    f("lead_km_min", "Lead minimum (km)", "number", step="0.1"),
    f("lead_km_max", "Lead maximum (km)", "number", step="0.1"),
    f("shift_hours", "Shift hours per day", "number", step="0.5", default="12"),
    f("soil_density", "Soil density (t per cum, bank)", "number", step="0.01", default="1.8"),
    f("swell_factor", "Swell / bulking factor (0.25 = 25%)", "number", step="0.01", default="0.25"),
    f("compaction_factor", "Compaction factor (0.90)", "number", step="0.01", default="0.90"),
    f("gst_mode", "Default GST treatment", "select", options=[
        ("none", "Without GST"), ("inclusive", "GST included in rate"),
        ("exclusive", "GST extra")], default="exclusive"),
    f("gst_rate", "GST %", "number", step="0.01", default="18"),
    f("tds_rate", "TDS % (1 or 2)", "number", step="0.01", default="2"),
    f("diesel_rate", "Diesel rate (Rs per litre)", "number", step="0.01", default="90"),
    f("payment_cycle_days", "Billing cycle (days)", "number", step="1", default="10"),
    f("payment_delay_days", "Payment delay after certification (days)", "number", step="1", default="30"),
    f("is_active", "Project is active", "bool", default="1"),
]


def _clean(entity, form):
    """Keep only known columns, cast numbers/dates, drop empty values for optional fields."""
    spec = {x["key"]: x for x in entity_fields(entity)}
    out = {}
    for key, meta in spec.items():
        if key not in form:
            continue
        raw = form.get(key)
        if meta["type"] == "bool":
            out[key] = 1 if str(raw).lower() in ("1", "on", "true", "yes") else 0
            continue
        if isinstance(raw, str):
            raw = raw.strip()
        if raw in ("", None):
            if meta.get("required"):
                out[key] = ""
            else:
                out[key] = None
            continue
        if meta["type"] in ("number", "fk"):
            out[key] = calc.num(raw)
        else:
            out[key] = raw
    return out


def validate(entity, data):
    errors = []
    for meta in entity_fields(entity):
        key = meta["key"]
        value = data.get(key)
        if meta.get("required") and value in (None, ""):
            errors.append(f"{meta['label']} zaroori hai")
        if meta["type"] == "number" and value is not None:
            if value < 0:
                errors.append(f"{meta['label']} negative nahi ho sakta")
            elif key.endswith("_pct") or key in ("gst_rate", "tds_rate"):
                if value > 100:
                    errors.append(f"{meta['label']} 100 se zyada nahi ho sakta")
    if entity == "bills":
        ps, pe = data.get("period_start"), data.get("period_end")
        if ps and pe and str(ps) > str(pe):
            errors.append("Period end, period start se pehle nahi ho sakta")
    return errors


def rows(db, entity, project_id, search="", limit=500):
    info = ENTITIES[entity]
    sql = f"SELECT * FROM {entity} WHERE project_id=?"
    params = [project_id]
    if search:
        like = " OR ".join(f"COALESCE({c},'') LIKE ?" for c in info.get("search", []))
        if like:
            sql += f" AND ({like})"
            params += [f"%{search}%"] * len(info.get("search", []))
    order = "date DESC, id DESC" if any(x["key"] == "date" for x in info["fields"]) else "id DESC"
    sql += f" ORDER BY {order} LIMIT ?"
    params.append(limit)
    return db.execute(sql, params).fetchall()


def get_row(db, entity, row_id, project_id):
    return db.execute(f"SELECT * FROM {entity} WHERE id=? AND project_id=?",
                      (row_id, project_id)).fetchone()


def insert(db, entity, project_id, form):
    data = _clean(entity, form)
    errors = validate(entity, data)
    if errors:
        return None, errors
    data["project_id"] = project_id
    cols = ", ".join(data)
    marks = ", ".join("?" for _ in data)
    cur = db.execute(f"INSERT INTO {entity} ({cols}) VALUES ({marks})", tuple(data.values()))
    db.commit()
    audit(db, "create", entity, cur.lastrowid, project_id, str({k: v for k, v in data.items() if k != 'project_id'}))
    return cur.lastrowid, []


def update(db, entity, row_id, project_id, form):
    data = _clean(entity, form)
    errors = validate(entity, data)
    if errors:
        return None, errors
    sets = ", ".join(f"{k}=?" for k in data)
    db.execute(f"UPDATE {entity} SET {sets} WHERE id=? AND project_id=?",
               (*data.values(), row_id, project_id))
    db.commit()
    audit(db, "update", entity, row_id, project_id, str({k: v for k, v in data.items() if k != 'project_id'}))
    return row_id, []


def delete(db, entity, row_id, project_id):
    db.execute(f"DELETE FROM {entity} WHERE id=? AND project_id=?", (row_id, project_id))
    db.commit()
    audit(db, "delete", entity, row_id, project_id, "deleted after confirmation")


def fk_options(db, table, project_id, label_field):
    if table == "bills":
        rows_ = db.execute("SELECT id, COALESCE(bill_no, 'Bill #' || id) label, period_start || ' to ' || period_end info FROM bills WHERE project_id=? ORDER BY id DESC", (project_id,)).fetchall()
    else:
        rows_ = db.execute(f"SELECT id, {label_field} label FROM {table} WHERE project_id=? AND COALESCE(is_active,1)=1 ORDER BY {label_field}", (project_id,)).fetchall()
    return [(r["id"], r["label"]) for r in rows_]


# ----------------------------------------------------------------------------- computed views

def trip_view(db, project_id, search="", limit=500):
    rows_ = rows(db, "trips", project_id, search, limit)
    vehicles = {v["id"]: v for v in db.execute(
        "SELECT id, reg_no, legal_payload_t FROM vehicles WHERE project_id=?", (project_id,)).fetchall()}
    out = []
    for r in rows_:
        v = vehicles.get(r["vehicle_id"])
        payload = v["legal_payload_t"] if v else None
        reg_no = v["reg_no"] if v else "-"
        payable = calc.trip_payable_cum(
            measured=r["measured_cum"], estimated=r["estimated_cum"], approved=r["approved_cum"],
            rejected=r["rejected_cum"], legal_payload_t=payload,
            density=_density(db, project_id))
        t = calc.trip_times(r["load_time"], r["depart_time"], r["arrive_time"], r["unload_time"],
                            r["one_way_km"])
        d = dict(r)
        d["reg_no"] = reg_no or "-"
        d["payable_cum"] = calc.r2(payable)
        d["cycle_min"] = t["cycle_min"]
        out.append(d)
    return out


def _project(db, project_id):
    return db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()


def _density(db, project_id):
    p = _project(db, project_id)
    return calc.num(p["soil_density"], 1.8) if p else 1.8


def project_totals(db, project_id):
    """Everything the dashboard and finance module need, computed from stored data only."""
    p = _project(db, project_id)
    if not p:
        raise RuntimeError("Project not found")
    density = calc.num(p["soil_density"], 1.8)
    contract = calc.num(p["contract_qty"])
    rate = calc.num(p["rate_per_cum"])

    trips = trip_view(db, project_id, "", 100000)
    done_cum = sum((t["payable_cum"] or 0) for t in trips)
    trip_entries = sum((calc.num(t["trips"], 0) or 0) for t in trips)
    trip_days = len({t["date"] for t in trips})
    daily_cum = calc.div(done_cum, trip_days)

    meas = db.execute("SELECT * FROM measurements WHERE project_id=?", (project_id,)).fetchall()
    survey_cum = sum((calc.num(m["approved_cum"]) or calc.num(m["bank_cum"]) or 0) for m in meas)

    diesel_rows = db.execute("SELECT * FROM diesel WHERE project_id=?", (project_id,)).fetchall()
    diesel_l = sum((calc.num(d["consumed_l"]) or calc.num(d["issued_l"]) or 0) for d in diesel_rows)
    diesel_rs = sum((calc.num(d["deduction_amount"]) or
                     (calc.num(d["consumed_l"], 0) or 0) * calc.num(d["rate"], 0) or 0)
                    for d in diesel_rows)

    exp = db.execute("SELECT category, SUM(amount) s, COUNT(*) c FROM expenses WHERE project_id=? GROUP BY category",
                     (project_id,)).fetchall()
    by_cat = {r["category"]: calc.num(r["s"], 0) or 0 for r in exp}
    mobilisation = sum(v for k, v in by_cat.items() if k == "mobilisation")
    operating_total = sum(v for k, v in by_cat.items() if k != "mobilisation")
    # Average the booked operating cost over the period that actually has expense data.
    # Using the project start date would spread ten days of bills over eight months and
    # understate the monthly run-rate the contractor really has to fund.
    first_expense = db.execute("SELECT MIN(date) d FROM expenses WHERE project_id=?",
                               (project_id,)).fetchone()["d"]
    anchor = first_expense or p["start_date"]
    months = 1
    if anchor:
        try:
            start = date.fromisoformat(str(anchor)[:10])
            months = max(1, ceil_month((date.today() - start).days / 30.44))
        except ValueError:
            months = 1
    monthly_opex = calc.div(operating_total, months) if operating_total else None
    cash_opex = sum(v for k, v in by_cat.items() if k not in ("mobilisation",))
    diesel_cost_per_cum = calc.div(diesel_rs, done_cum) if done_cum else None

    bills = db.execute("SELECT * FROM bills WHERE project_id=?", (project_id,)).fetchall()
    billed = sum((calc.num(b["net_receivable"]) or 0) for b in bills)
    paid = sum((calc.num(b["paid_amount"]) or 0) for b in bills)
    payments = db.execute("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE project_id=?",
                          (project_id,)).fetchone()["s"]
    received = max(paid, calc.num(payments, 0) or 0)
    outstanding = billed - received

    shifts = db.execute("SELECT * FROM shifts WHERE project_id=?", (project_id,)).fetchall()
    eff_hours = [calc.shift_effective_hours(s["scheduled_h"], s["break_h"], s["maintenance_h"],
                                            s["breakdown_h"], s["weather_h"], s["other_h"])
                 for s in shifts]
    eff_hours = [h for h in eff_hours if h is not None]
    avg_eff_hours = calc.div(sum(eff_hours), len(eff_hours)) if eff_hours else None

    machines = db.execute("SELECT kind, COUNT(*) c FROM machines WHERE project_id=? GROUP BY kind",
                          (project_id,)).fetchall()
    machine_count = {r["kind"]: r["c"] for r in machines}
    tipper_count = db.execute(
        "SELECT COUNT(*) c FROM vehicles WHERE project_id=? AND kind='tipper'", (project_id,)).fetchone()["c"]
    camper_count = db.execute(
        "SELECT COUNT(*) c FROM vehicles WHERE project_id=? AND kind='camper'", (project_id,)).fetchone()["c"]

    forecast = calc.completion_forecast(
        contract, done_cum, p["start_date"],
        active_since=db.execute("SELECT MIN(date) d FROM trips WHERE project_id=?",
                                (project_id,)).fetchone()["d"])
    wc = calc.working_capital(mobilisation, monthly_opex or 0,
                              p["payment_delay_days"] or 0, p["payment_cycle_days"] or 0, 0, 10) if monthly_opex else None
    variable_cost = calc.div(operating_total, done_cum) or 0
    finance = calc.finance_summary(
        contract, done_cum, rate, mobilisation, variable_cost,
        diesel_cost_per_cum or 0, mobilisation or None)

    return {
        "project": p,
        "contract_qty": contract,
        "done_cum": calc.r2(done_cum),
        "survey_cum": calc.r2(survey_cum) if meas else None,
        "remaining_cum": calc.r2(max(0.0, contract - done_cum)) if contract else None,
        "project_value": calc.r2(contract * rate) if contract and rate else None,
        "billed": calc.r2(billed),
        "received": calc.r2(received),
        "outstanding": calc.r2(outstanding),
        "diesel_l": calc.r2(diesel_l),
        "diesel_rs": calc.r2(diesel_rs),
        "diesel_cost_per_cum": calc.r2(diesel_cost_per_cum),
        "opex_total": calc.r2(operating_total),
        "mobilisation": calc.r2(mobilisation),
        "monthly_opex": calc.r2(monthly_opex),
        "cash_opex": calc.r2(cash_opex),
        "trips": trip_entries,
        "trip_lines": len(trips),
        "trip_days": trip_days,
        "daily_production": calc.r2(daily_cum),
        "avg_effective_hours": calc.r2(avg_eff_hours),
        "completion": forecast,
        "working_capital": wc,
        "finance": finance,
        "tippers": tipper_count,
        "campers": camper_count,
        "excavators": machine_count.get("excavator", 0),
        "dozers": machine_count.get("dozer", 0),
        "bills": len(bills),
        "expense_by_category": by_cat,
        "rate": rate,
        "density": density,
    }


def ceil_month(x):
    n = int(x)
    return n + (1 if x > n else 0)


# ----------------------------------------------------------------------------- projects

def all_projects(db, include_inactive=True):
    sql = "SELECT * FROM projects"
    if not include_inactive:
        sql += " WHERE COALESCE(is_active,1)=1"
    sql += " ORDER BY COALESCE(is_active,1) DESC, id"
    return db.execute(sql).fetchall()


def get_project(db, project_id):
    return db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()


def save_project(db, form, project_id=None):
    fields = {x["key"]: x for x in PROJECT_FIELDS}
    data = {}
    for key, meta in fields.items():
        raw = form.get(key)
        if meta["type"] == "bool":
            data[key] = 1 if str(raw).lower() in ("1", "on", "true", "yes") else 0
            continue
        if isinstance(raw, str):
            raw = raw.strip()
        if raw in ("", None):
            data[key] = None
            continue
        data[key] = calc.num(raw) if meta["type"] == "number" else raw
    errors = []
    for key, meta in fields.items():
        if meta.get("required") and data.get(key) in (None, ""):
            errors.append(f"{meta['label']} zaroori hai")
    if errors:
        return None, errors
    if data.get("name") and data.get("contract_qty") in (None, 0):
        errors.append("Contract quantity 0 nahi ho sakti")
        return None, errors
    if project_id is None:
        data.setdefault("is_active", 1)
        cols = ", ".join(data)
        marks = ", ".join("?" for _ in data)
        cur = db.execute(f"INSERT INTO projects ({cols}) VALUES ({marks})", tuple(data.values()))
        db.commit()
        audit(db, "create", "projects", cur.lastrowid, cur.lastrowid, data.get("name", ""))
        return cur.lastrowid, []
    sets = ", ".join(f"{k}=?" for k in data)
    db.execute(f"UPDATE projects SET {sets} WHERE id=?", (*data.values(), project_id))
    db.commit()
    audit(db, "update", "projects", project_id, project_id, data.get("name", ""))
    return project_id, []


# ----------------------------------------------------------------------------- bills

def _project_row(db, project_id):
    row = get_project(db, project_id)
    if not row:
        raise RuntimeError("Project not found")
    return row


def prepare_bill(db, project_id, form, existing=None):
    """Fill defaults from the project and compute every stored money field.

    Returns (data, errors). `data` is ready for INSERT/UPDATE; no number is invented:
    a missing rate falls back to the project rate, a missing GST/TDS rate falls back to
    the project default, and an unreadable quantity is a validation error.
    """
    p = _project_row(db, project_id)
    def pick(key, default=None):
        raw = form.get(key)
        if raw is None and existing is not None:
            raw = existing[key]
        if isinstance(raw, str):
            raw = raw.strip()
        if raw in ("", None):
            return default
        return raw

    period_start = pick("period_start")
    period_end = pick("period_end")
    cum = calc.num(pick("approved_cum"))
    rate = calc.num(pick("rate"), calc.num(p["rate_per_cum"]))
    gst_mode = pick("gst_mode", p["gst_mode"] or "none")
    gst_pct = calc.num(pick("gst_rate"), calc.num(p["gst_rate"], 0))
    tds_pct = calc.num(pick("tds_rate"), calc.num(p["tds_rate"], 0))
    diesel = calc.num(pick("diesel_deduction"), 0) or 0
    other = calc.num(pick("other_deduction"), 0) or 0

    errors = []
    if not period_start:
        errors.append("Period start zaroori hai")
    if not period_end:
        errors.append("Period end zaroori hai")
    if period_start and period_end and str(period_start) > str(period_end):
        errors.append("Period end, period start se pehle nahi ho sakta")
    if cum is None:
        errors.append("Approved cum zaroori hai")
    elif cum < 0:
        errors.append("Approved cum negative nahi ho sakti")
    if rate is None:
        errors.append("Rate nahi mila - project me rate daalein")
    if errors:
        return None, errors

    totals = calc.bill_totals(cum, rate, gst_mode, (gst_pct or 0) / 100.0,
                              (tds_pct or 0) / 100.0, diesel, other)
    data = {
        "bill_no": (pick("bill_no") or None),
        "period_start": str(period_start),
        "period_end": str(period_end),
        "approved_cum": cum,
        "rate": rate,
        "gross": totals["gross"],
        "diesel_deduction": diesel,
        "other_deduction": other,
        "gst_mode": gst_mode,
        "gst_rate": gst_pct,
        "gst_amount": totals["gst"],
        "tds_rate": tds_pct,
        "tds_amount": totals["tds"],
        "net_receivable": totals["net_receivable"],
        "submitted_on": pick("submitted_on"),
        "certified_on": pick("certified_on"),
        "expected_on": pick("expected_on"),
        "paid_on": pick("paid_on"),
        "notes": pick("notes"),
    }
    if existing is not None:
        data["paid_amount"] = existing["paid_amount"]
    else:
        data["paid_amount"] = 0
    return data, []


def save_bill(db, project_id, form, bill_id=None):
    existing = get_row(db, "bills", bill_id, project_id) if bill_id else None
    data, errors = prepare_bill(db, project_id, form, existing)
    if errors:
        return None, errors
    if bill_id is None:
        data["project_id"] = project_id
        cols = ", ".join(data)
        marks = ", ".join("?" for _ in data)
        cur = db.execute(f"INSERT INTO bills ({cols}) VALUES ({marks})", tuple(data.values()))
        db.commit()
        refresh_bill_payment(db, cur.lastrowid, project_id)
        audit(db, "create", "bills", cur.lastrowid, project_id, f"bill {data.get('bill_no') or ''}")
        return cur.lastrowid, []
    sets = ", ".join(f"{k}=?" for k in data)
    db.execute(f"UPDATE bills SET {sets} WHERE id=? AND project_id=?",
               (*data.values(), bill_id, project_id))
    db.commit()
    refresh_bill_payment(db, bill_id, project_id)
    audit(db, "update", "bills", bill_id, project_id, f"bill {data.get('bill_no') or ''}")
    return bill_id, []


def refresh_bill_payment(db, bill_id, project_id):
    """Recompute paid_amount / status from the payments register (single source of truth)."""
    row = db.execute("SELECT COALESCE(SUM(amount),0) s, MAX(date) d FROM payments WHERE bill_id=? AND project_id=?",
                     (bill_id, project_id)).fetchone()
    paid = calc.num(row["s"], 0) or 0
    bill = get_row(db, "bills", bill_id, project_id)
    if not bill:
        return
    net = calc.num(bill["net_receivable"], 0) or 0
    if paid <= 0.01:
        status = "certified" if bill["certified_on"] else ("submitted" if bill["submitted_on"] else "draft")
        paid_on = bill["paid_on"] if bill["paid_on"] else None
    elif net - paid > 0.01:
        status, paid_on = "part-paid", (bill["paid_on"] or row["d"])
    else:
        status, paid_on = "paid", (bill["paid_on"] or row["d"])
    db.execute("UPDATE bills SET paid_amount=?, status=?, paid_on=? WHERE id=? AND project_id=?",
               (calc.r2(paid), status, paid_on, bill_id, project_id))
    db.commit()


def bill_view(db, project_id, bill):
    """Bill row plus live outstanding/overdue numbers."""
    paid = calc.num(bill["paid_amount"], 0) or 0
    st = calc.bill_status(bill["net_receivable"], paid, bill["certified_on"], bill["expected_on"])
    d = dict(bill)
    d["outstanding"] = st["outstanding"]
    d["status"] = st["status"]
    d["overdue"] = st["overdue"]
    return d


def bills_view(db, project_id, search="", limit=500):
    return [bill_view(db, project_id, b) for b in rows(db, "bills", project_id, search, limit)]


def attach_bill(db, project_id, payment_id):
    """After a payment is saved, refresh the bill it belongs to."""
    row = get_row(db, "payments", payment_id, project_id)
    if row and row["bill_id"]:
        refresh_bill_payment(db, row["bill_id"], project_id)


def diesel_totals(db, project_id):
    rows_ = db.execute("SELECT * FROM diesel WHERE project_id=?", (project_id,)).fetchall()
    p = _project_row(db, project_id)
    default_rate = calc.num(p["diesel_rate"], 0) or 0
    litres = 0.0
    amount = 0.0
    for r in rows_:
        l = calc.num(r["consumed_l"])
        if l is None:
            l = calc.num(r["issued_l"], 0) or 0
        litres += l
        amt = calc.num(r["deduction_amount"])
        if amt is None:
            amt = l * (calc.num(r["rate"], default_rate) or 0)
        amount += amt
    return {"litres": calc.r2(litres), "amount": calc.r2(amount),
            "lines": len(rows_), "rate": default_rate}

