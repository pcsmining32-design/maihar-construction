"""Report builders and Excel / PDF writers for the 10 management reports.

Every report is built from stored data only. If an input is missing the report shows
"NOT ENTERED" instead of a guessed number.
"""
import io
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import calculations as calc
import models

NOT_ENTERED = "NOT ENTERED"


# ----------------------------------------------------------------------------- formatting

def _indian_group(digits):
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def inr(value, decimals=0, dash=NOT_ENTERED):
    """Indian currency grouping: 12,34,567.00"""
    v = calc.num(value)
    if v is None:
        return dash
    neg = v < 0
    q = f"{abs(v):.{decimals}f}"
    whole, _, frac = q.partition(".")
    out = _indian_group(whole)
    if frac:
        out += "." + frac
    return ("-" if neg else "") + out


def money(value, decimals=0, dash=NOT_ENTERED):
    v = calc.num(value)
    return dash if v is None else "Rs. " + inr(v, decimals, dash)


def num(value, decimals=2, dash=NOT_ENTERED):
    v = calc.num(value)
    return dash if v is None else f"{v:,.{decimals}f}"


def pct_text(value, decimals=2, dash=NOT_ENTERED):
    v = calc.num(value)
    return dash if v is None else f"{v:.{decimals}f}%"


def _safe(text):
    """PDF base-14 fonts are ASCII only; keep the file readable instead of crashing."""
    return str(text).replace("\u20b9", "Rs. ").encode("ascii", "replace").decode("ascii")


# ----------------------------------------------------------------------------- report registry

REPORTS = [
    {"key": "daily_production", "title": "Daily Production Report",
     "desc": "Date-wise trips, payable cum and tonnage from the trip register."},
    {"key": "vehicle_trips", "title": "Vehicle-wise Trip Report",
     "desc": "Per-vehicle trips, payable cum, average cycle time and utilisation."},
    {"key": "machine_utilisation", "title": "Machinery Utilisation Report",
     "desc": "Machine hours from the diesel register against available shift hours."},
    {"key": "diesel_daily", "title": "Daily Diesel Report",
     "desc": "Diesel issued, consumed and deducted, day by day and machine by machine."},
    {"key": "running_bill", "title": "10-Day Running Bill",
     "desc": "Every running bill with GST, TDS, diesel deduction and net receivable."},
    {"key": "payment_outstanding", "title": "Payment Outstanding Report",
     "desc": "Certified bills, amounts received and overdue days."},
    {"key": "working_capital", "title": "Working Capital Report",
     "desc": "Mobilisation, monthly operating cost and best / normal / worst cash need."},
    {"key": "monthly_pl", "title": "Monthly Profit & Loss",
     "desc": "Month-wise work value, operating expenses, diesel and profit."},
    {"key": "project_progress", "title": "Project Progress Report",
     "desc": "Contract quantity, completed quantity, completion percent and forecast date."},
    {"key": "financial_summary", "title": "Complete Project Financial Report",
     "desc": "Full P&L, break-even and quantity sensitivity (2, 3, 4 lakh cum)."},
]

REPORT_KEYS = [r["key"] for r in REPORTS]


def report_meta(key):
    for r in REPORTS:
        if r["key"] == key:
            return r
    return None


# ----------------------------------------------------------------------------- builders

def _table(title, columns, rows, note=""):
    return {"title": title, "columns": columns, "rows": rows, "note": note}


def _report(db, project_id, key):
    meta = report_meta(key)
    totals = models.project_totals(db, project_id)
    p = totals["project"]
    return {
        "key": key,
        "title": meta["title"],
        "desc": meta["desc"],
        "project": dict(p),
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "summary": [],
        "tables": [],
    }


def _header_base(rep, totals):
    p = rep["project"]
    rep["summary"] = [
        ("Project", p["name"]),
        ("Client", p["client"] or NOT_ENTERED),
        ("Site", p["site"] or NOT_ENTERED),
        ("Rate per cum", money(totals["rate"])),
        ("Contract quantity (cum)", num(totals["contract_qty"], 2)),
    ]
    return rep


def _daily_production(db, project_id):
    rep = _report(db, project_id, "daily_production")
    totals = models.project_totals(db, project_id)
    _header_base(rep, totals)
    density = totals["density"]
    trips = models.trip_view(db, project_id, "", 1000000)
    by_day = {}
    for t in trips:
        key = t["date"]
        d = by_day.setdefault(key, {"lines": 0, "trips": 0.0, "cum": 0.0,
                                    "rejected": 0.0, "vehicles": set()})
        d["lines"] += 1
        d["trips"] += calc.num(t["trips"], 0) or 0
        d["cum"] += calc.num(t["payable_cum"], 0) or 0
        d["rejected"] += calc.num(t["rejected_cum"], 0) or 0
        d["vehicles"].add(t.get("reg_no") or "-")
    rows = []
    for day in sorted(by_day, reverse=True):
        d = by_day[day]
        rows.append([day, int(d["trips"]), len(d["vehicles"]), num(d["cum"], 2),
                     num(d["cum"] * density, 2), num(d["rejected"], 2),
                     money(d["cum"] * totals["rate"])])
    rep["summary"] += [
        ("Completed payable cum", num(totals["done_cum"], 2)),
        ("Working days in register", totals["trip_days"]),
        ("Average production per working day (cum)", num(totals["daily_production"], 2)),
    ]
    rep["tables"].append(_table(
        "Day-wise production",
        ["Date", "Trips", "Vehicles", "Payable cum", "Tonnes (at density)",
         "Rejected cum", "Work value"],
        rows,
        note=f"Density used: {density} t/cum. Payable cum is the lowest of measured, "
             "estimated and client-approved, capped by legal payload."))
    return rep


def _vehicle_trips(db, project_id):
    rep = _report(db, project_id, "vehicle_trips")
    totals = models.project_totals(db, project_id)
    _header_base(rep, totals)
    trips = models.trip_view(db, project_id, "", 1000000)
    agg = {}
    for t in trips:
        key = t.get("reg_no") or "-"
        a = agg.setdefault(key, {"trips": 0.0, "cum": 0.0, "cycles": [], "dates": set(),
                                 "km": []})
        a["trips"] += calc.num(t["trips"], 0) or 0
        a["cum"] += calc.num(t["payable_cum"], 0) or 0
        if t.get("cycle_min") is not None:
            a["cycles"].append(calc.num(t["cycle_min"]))
        a["dates"].add(t["date"])
        if t.get("one_way_km") is not None:
            a["km"].append(calc.num(t["one_way_km"]))
    vehicles = db.execute("SELECT * FROM vehicles WHERE project_id=? ORDER BY reg_no",
                          (project_id,)).fetchall()
    rows = []
    for v in vehicles:
        a = agg.get(v["reg_no"], {})
        cycles = a.get("cycles") or []
        avg_cycle = sum(cycles) / len(cycles) if cycles else None
        days = len(a.get("dates") or [])
        trips_total = a.get("trips", 0) or 0
        rows.append([
            v["reg_no"], v["kind"], v["driver_name"] or NOT_ENTERED,
            num(v["legal_payload_t"], 2), num(v["body_cum"], 2),
            int(trips_total), num(a.get("cum"), 2),
            num(avg_cycle, 1), trips_total / days if days else NOT_ENTERED,
            money(v["monthly_rent"]),
        ])
    # Vehicles that appear in the register but not in the master.
    for key, a in agg.items():
        if key == "-" or any(r[0] == key for r in rows):
            continue
        cycles = a.get("cycles") or []
        rows.append([key, "not in master", NOT_ENTERED, NOT_ENTERED, NOT_ENTERED,
                     int(a["trips"]), num(a["cum"], 2),
                     num(sum(cycles) / len(cycles) if cycles else None, 1),
                     a["trips"] / len(a["dates"]) if a["dates"] else NOT_ENTERED,
                     NOT_ENTERED])
    rep["summary"] += [
        ("Registered tippers", totals["tippers"]),
        ("Trip lines in register", totals["trip_lines"]),
        ("Total payable cum", num(totals["done_cum"], 2)),
    ]
    rep["tables"].append(_table(
        "Vehicle performance",
        ["Vehicle", "Type", "Driver", "Legal payload (t)", "Body (cum)", "Trips",
         "Payable cum", "Avg cycle (min)", "Trips per working day", "Monthly rent"],
        rows,
        note="Legal payload is the RC GVW limit, never assumed equal across vehicles."))
    return rep


def _machine_utilisation(db, project_id):
    rep = _report(db, project_id, "machine_utilisation")
    totals = models.project_totals(db, project_id)
    _header_base(rep, totals)
    machines = db.execute("SELECT * FROM machines WHERE project_id=? ORDER BY kind, name",
                          (project_id,)).fetchall()
    diesel = db.execute("SELECT entity_label, SUM(hours) h, SUM(consumed_l) l "
                        "FROM diesel WHERE project_id=? AND entity_type='machine' "
                        "GROUP BY entity_label", (project_id,)).fetchall()
    hours_by = {r["entity_label"]: (calc.num(r["h"], 0) or 0) for r in diesel}
    litres_by = {r["entity_label"]: (calc.num(r["l"], 0) or 0) for r in diesel}
    shifts = db.execute("SELECT SUM(COALESCE(scheduled_h,12)) s, COUNT(*) c FROM shifts "
                        "WHERE project_id=?", (project_id,)).fetchone()
    available = calc.num(shifts["s"], 0) or 0
    rows = []
    for m in machines:
        label = m["name"]
        hours = hours_by.get(label)
        rows.append([
            label, m["kind"], m["model"] or NOT_ENTERED,
            num(m["bucket_cum"], 2), num(m["cycle_sec"], 1),
            num(hours, 1), pct_text(calc.utilisation(hours, available) if hours is not None else None),
            num(litres_by.get(label), 1),
            num(calc.litres_per_hour(litres_by.get(label), hours) if hours else None, 2),
            money(m["monthly_rent"] or m["hourly_rate"]),
        ])
    rep["summary"] += [
        ("Machines in master", len(machines)),
        ("Excavators", totals["excavators"]),
        ("Dozers", totals["dozers"]),
        ("Shift hours logged", num(available, 1)),
        ("Average effective shift hours", num(totals["avg_effective_hours"], 2)),
    ]
    rep["tables"].append(_table(
        "Machine utilisation",
        ["Machine", "Type", "Model", "Bucket (cum)", "Cycle (sec)", "Logged hours",
         "Utilisation vs shifts", "Diesel (L)", "L per hour", "Rate / rent"],
        rows,
        note="Hours come from the diesel register for the machine label. Utilisation is "
             "logged hours divided by scheduled shift hours, not manufacturer output."))
    return rep


def _diesel_daily(db, project_id):
    rep = _report(db, project_id, "diesel_daily")
    totals = models.project_totals(db, project_id)
    _header_base(rep, totals)
    p = totals["project"]
    default_rate = calc.num(p["diesel_rate"], 0) or 0
    rows_raw = db.execute("SELECT * FROM diesel WHERE project_id=? ORDER BY date, id",
                          (project_id,)).fetchall()
    by_day = {}
    detail = []
    for r in rows_raw:
        consumed = calc.num(r["consumed_l"])
        if consumed is None:
            consumed = calc.num(r["issued_l"], 0) or 0
        rate = calc.num(r["rate"], default_rate) or 0
        amount = calc.num(r["deduction_amount"])
        if amount is None:
            amount = consumed * rate
        d = by_day.setdefault(r["date"], {"issued": 0.0, "consumed": 0.0, "amount": 0.0})
        d["issued"] += calc.num(r["issued_l"], 0) or 0
        d["consumed"] += consumed
        d["amount"] += amount
        detail.append([
            r["date"], r["entity_label"] or NOT_ENTERED, num(r["opening_l"], 1),
            num(r["issued_l"], 1), num(consumed, 1), num(r["closing_l"], 1),
            num(r["hours"], 1), num(r["km"], 1), r["slip_no"] or NOT_ENTERED,
            money(amount), "Yes" if r["reconciled"] else "No",
        ])
    day_rows = [[d, num(v["issued"], 1), num(v["consumed"], 1), money(v["amount"])]
                for d, v in sorted(by_day.items(), reverse=True)]
    rep["summary"] += [
        ("Diesel consumed (L)", num(totals["diesel_l"], 1)),
        ("Diesel deduction (Rs)", money(totals["diesel_rs"])),
        ("Diesel cost per cum", money(totals["diesel_cost_per_cum"], 2)),
    ]
    rep["tables"].append(_table("Day-wise diesel",
                                ["Date", "Issued (L)", "Consumed (L)", "Deduction"],
                                day_rows))
    rep["tables"].append(_table("Issue-slip detail",
                                ["Date", "Vehicle / machine", "Opening (L)", "Issued (L)",
                                 "Consumed (L)", "Closing (L)", "Hours", "Km",
                                 "Slip no.", "Deduction", "Reconciled"],
                                detail,
                                note="Diesel is supplied by Tata Steel and recovered from "
                                     "the bill. It is shown as an economic cost and a bill "
                                     "deduction, never as contractor cash expense."))
    return rep


def _running_bill(db, project_id):
    rep = _report(db, project_id, "running_bill")
    totals = models.project_totals(db, project_id)
    _header_base(rep, totals)
    bills = models.bills_view(db, project_id, "", 10000)
    rows = []
    for b in bills:
        rows.append([
            b["bill_no"] or f"Bill #{b['id']}", b["period_start"], b["period_end"],
            num(b["approved_cum"], 2), money(b["rate"]), money(b["gross"]),
            (b["gst_mode"] or "none"), num(b["gst_rate"], 2),
            money(b["gst_amount"]), money(b["tds_amount"]),
            money(b["diesel_deduction"]), money(b["other_deduction"]),
            money(b["net_receivable"]), money(b["paid_amount"]),
            money(b["outstanding"]), b["status"],
        ])
    rep["summary"] += [
        ("Bills created", totals["bills"]),
        ("Total billed (net receivable)", money(totals["billed"])),
        ("Received", money(totals["received"])),
        ("Outstanding", money(totals["outstanding"])),
    ]
    rep["tables"].append(_table(
        "Running bills",
        ["Bill", "From", "To", "Approved cum", "Rate", "Gross", "GST mode", "GST %",
         "GST amount", "TDS", "Diesel deduction", "Other deduction", "Net receivable",
         "Paid", "Outstanding", "Status"],
        rows,
        note="GST follows each bill's own treatment. TDS is charged on the taxable value "
             "excluding GST and is never charged on the diesel deduction."))
    return rep


def _payment_outstanding(db, project_id):
    rep = _report(db, project_id, "payment_outstanding")
    totals = models.project_totals(db, project_id)
    _header_base(rep, totals)
    bills = models.bills_view(db, project_id, "", 10000)
    today = date.today()
    rows = []
    for b in bills:
        overdue_days = None
        if b["expected_on"] and b["status"] != "paid":
            try:
                overdue_days = max(0, (today - date.fromisoformat(str(b["expected_on"])[:10])).days)
            except ValueError:
                overdue_days = None
        rows.append([
            b["bill_no"] or f"Bill #{b['id']}", b["period_end"], b["certified_on"] or NOT_ENTERED,
            b["expected_on"] or NOT_ENTERED, money(b["net_receivable"]),
            money(b["paid_amount"]), money(b["outstanding"]), b["status"],
            overdue_days if overdue_days is not None else NOT_ENTERED,
            "Yes" if b["overdue"] else "No",
        ])
    pay_rows = [[r["date"], (r["bill_id"] or NOT_ENTERED), money(r["amount"]),
                 r["mode"] or NOT_ENTERED, r["ref"] or NOT_ENTERED]
                for r in db.execute("SELECT * FROM payments WHERE project_id=? ORDER BY date DESC",
                                    (project_id,)).fetchall()]
    rep["summary"] += [
        ("Outstanding", money(totals["outstanding"])),
        ("Bills overdue", sum(1 for b in bills if b["overdue"])),
    ]
    rep["tables"].append(_table(
        "Bill-wise outstanding",
        ["Bill", "Period end", "Certified on", "Expected on", "Net receivable", "Paid",
         "Outstanding", "Status", "Days overdue", "Overdue?"],
        rows))
    rep["tables"].append(_table("Payments received",
                                ["Date", "Bill id", "Amount", "Mode", "Reference"], pay_rows))
    return rep


def _working_capital(db, project_id):
    rep = _report(db, project_id, "working_capital")
    totals = models.project_totals(db, project_id)
    _header_base(rep, totals)
    p = totals["project"]
    by_cat = totals["expense_by_category"]
    cat_rows = [[k.replace("_", " ").title(), money(v)] for k, v in sorted(by_cat.items())]
    wc = totals["working_capital"]
    scenarios = calc.wc_scenarios(totals["mobilisation"], totals["monthly_opex"] or 0,
                                  calc.num(p["payment_cycle_days"], 10) or 10, 10)
    scen_rows = [[k.title(), v["total_gap_days"], money(v["daily_opex"]),
                  money(v["operating_cash_need"]), money(v["reserve"]),
                  money(v["required_working_capital"])]
                 for k, v in scenarios.items()]
    rep["summary"] += [
        ("Mobilisation (one time)", money(totals["mobilisation"])),
        ("Operating expenses booked", money(totals["opex_total"])),
        ("Average monthly operating cost", money(totals["monthly_opex"])),
        ("Required working capital (normal)",
         money(wc["required_working_capital"]) if wc else NOT_ENTERED),
        ("Cash gap days", wc["cash_gap_days"] if wc else NOT_ENTERED),
    ]
    rep["tables"].append(_table("Expenses by category", ["Category", "Amount"], cat_rows))
    rep["tables"].append(_table(
        "Best / normal / worst cash requirement",
        ["Scenario", "Total cash gap (days)", "Daily opex", "Operating cash need",
         "Safety reserve", "Required working capital"],
        scen_rows,
        note="Tata Steel diesel is excluded from contractor cash expenditure because it is "
             "deducted from the bill, not paid by the contractor."))
    return rep


def _monthly_pl(db, project_id):
    rep = _report(db, project_id, "monthly_pl")
    totals = models.project_totals(db, project_id)
    _header_base(rep, totals)
    rate = totals["rate"] or 0
    months = {}

    def slot(key):
        return months.setdefault(key, {"cum": 0.0, "revenue": 0.0, "expense": 0.0,
                                       "diesel": 0.0, "mob": 0.0})

    for t in models.trip_view(db, project_id, "", 1000000):
        m = str(t["date"])[:7]
        s = slot(m)
        cum = calc.num(t["payable_cum"], 0) or 0
        s["cum"] += cum
        s["revenue"] += cum * rate
    for e in db.execute("SELECT date, category, amount FROM expenses WHERE project_id=?",
                        (project_id,)).fetchall():
        s = slot(str(e["date"])[:7])
        amt = calc.num(e["amount"], 0) or 0
        if e["category"] == "mobilisation":
            s["mob"] += amt
        else:
            s["expense"] += amt
    for d in db.execute("SELECT date, SUM(COALESCE(deduction_amount,0)) a FROM diesel "
                        "WHERE project_id=? GROUP BY date", (project_id,)).fetchall():
        s = slot(str(d["date"])[:7])
        s["diesel"] += calc.num(d["a"], 0) or 0
    rows = []
    totals_row = {"cum": 0.0, "revenue": 0.0, "expense": 0.0, "diesel": 0.0, "mob": 0.0}
    for m in sorted(months):
        s = months[m]
        profit = s["revenue"] - s["diesel"] - s["expense"] - s["mob"]
        rows.append([m, num(s["cum"], 2), money(s["revenue"]), money(s["diesel"]),
                     money(s["expense"]), money(s["mob"]), money(profit)])
        for k in totals_row:
            totals_row[k] += s[k]
    total_profit = totals_row["revenue"] - totals_row["diesel"] - totals_row["expense"] - totals_row["mob"]
    rows.append(["TOTAL", num(totals_row["cum"], 2), money(totals_row["revenue"]),
                 money(totals_row["diesel"]), money(totals_row["expense"]),
                 money(totals_row["mob"]), money(total_profit)])
    rep["summary"] += [
        ("Work value to date", money(totals_row["revenue"])),
        ("Operating expenses", money(totals_row["expense"])),
        ("Mobilisation", money(totals_row["mob"])),
        ("Diesel deduction", money(totals_row["diesel"])),
        ("Profit to date", money(total_profit)),
    ]
    rep["tables"].append(_table(
        "Month-wise P&L",
        ["Month", "Payable cum", "Work value", "Diesel deduction", "Operating expense",
         "Mobilisation", "Profit"],
        rows,
        note="Work value uses the contract rate on payable cum from the trip register. "
             "Bills can be raised separately on a 10-day cycle."))
    return rep


def _project_progress(db, project_id):
    rep = _report(db, project_id, "project_progress")
    totals = models.project_totals(db, project_id)
    _header_base(rep, totals)
    f = totals["completion"]
    rep["summary"] += [
        ("Completed quantity (cum)", num(totals["done_cum"], 2)),
        ("Remaining quantity (cum)", num(totals["remaining_cum"], 2)),
        ("Completion", pct_text(f["percent"])),
        ("Daily rate (cum/day)", num(f["daily_rate"], 2)),
        ("Forecast completion date", f["eta_date"] or NOT_ENTERED),
        ("Contract value", money(totals["project_value"])),
    ]
    cat_rows = [[k.replace("_", " ").title(), money(v)]
                for k, v in sorted(totals["expense_by_category"].items())]
    rep["tables"].append(_table(
        "Quantity position",
        ["Item", "Value"],
        [["Contract quantity (cum)", num(totals["contract_qty"], 2)],
         ["Surveyed / measured cum", num(totals["survey_cum"], 2)],
         ["Trip-register payable cum", num(totals["done_cum"], 2)],
         ["Remaining cum", num(totals["remaining_cum"], 2)],
         ["Trip lines", totals["trip_lines"]],
         ["Working days", totals["trip_days"]],
         ["Average production per working day (cum)", num(totals["daily_production"], 2)]]))
    rep["tables"].append(_table("Expenses by category", ["Category", "Amount"], cat_rows))
    return rep


def _financial_summary(db, project_id):
    rep = _report(db, project_id, "financial_summary")
    totals = models.project_totals(db, project_id)
    _header_base(rep, totals)
    f = totals["finance"] or {}
    rate = totals["rate"] or 0
    variable = (calc.div(totals["opex_total"], totals["done_cum"]) or 0) if totals["done_cum"] else 0
    fixed = totals["mobilisation"] or 0
    diesel_per_cum = totals["diesel_cost_per_cum"] or 0
    rep["summary"] += [
        ("Revenue to date", money(f.get("revenue"))),
        ("Total cost to date", money(f.get("total_cost"))),
        ("Profit to date", money(f.get("profit"))),
        ("Cost per cum", money(f.get("cost_per_cum"), 2)),
        ("Contribution per cum", money(f.get("contribution_per_cum"), 2)),
        ("Break-even quantity (cum)", num(f.get("breakeven_cum"), 2)),
        ("Projected revenue at contract quantity", money(f.get("projected_revenue"))),
        ("Projected profit at contract quantity", money(f.get("projected_profit"))),
        ("ROI on investment", pct_text(f.get("roi_percent"))),
        ("Required working capital",
         money(totals["working_capital"]["required_working_capital"])
         if totals["working_capital"] else NOT_ENTERED),
    ]
    sens = calc.sensitivity([200000, 300000, 400000], rate, fixed, variable, diesel_per_cum)
    rows = []
    for s in sens:
        rows.append([num(s["qty"], 0), money(s["revenue"]), money(s["total_cost"]),
                     money(s["profit"]), money(s["contribution_per_cum"], 2),
                     num(s["breakeven_cum"], 0), pct_text(s["margin_percent"])])
    rep["tables"].append(_table(
        "Quantity sensitivity (full contract executed)",
        ["Contract cum", "Revenue", "Total cost", "Profit", "Contribution per cum",
         "Break-even cum", "Margin"],
        rows,
        note=f"Fixed cost taken as mobilisation ({money(fixed)}); variable cost per cum "
             f"{money(variable, 2)} from booked operating expenses; diesel "
             f"{money(diesel_per_cum, 2)} per cum. Change the inputs and re-run for your own "
             "case."))
    rep["tables"].append(_table(
        "Cost structure",
        ["Item", "Amount"],
        [["Contract rate per cum", money(rate)],
         ["Variable operating cost per cum", money(variable, 2)],
         ["Diesel deduction per cum", money(diesel_per_cum, 2)],
         ["Mobilisation (fixed)", money(fixed)],
         ["Operating expenses booked", money(totals["opex_total"])],
         ["Diesel deduction booked", money(totals["diesel_rs"])]]))
    return rep


BUILDERS = {
    "daily_production": _daily_production,
    "vehicle_trips": _vehicle_trips,
    "machine_utilisation": _machine_utilisation,
    "diesel_daily": _diesel_daily,
    "running_bill": _running_bill,
    "payment_outstanding": _payment_outstanding,
    "working_capital": _working_capital,
    "monthly_pl": _monthly_pl,
    "project_progress": _project_progress,
    "financial_summary": _financial_summary,
}


def build(db, project_id, key):
    if key not in BUILDERS:
        raise KeyError(key)
    return BUILDERS[key](db, project_id)


# ----------------------------------------------------------------------------- Excel

HEAD_FILL = PatternFill("solid", fgColor="123B4F")
TITLE_FONT = Font(bold=True, size=14, color="123B4F")
SUB_FONT = Font(bold=True, size=11, color="0F5C4A")
THIN = Side(style="thin", color="B9C6CE")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def to_xlsx(rep):
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws["A1"] = rep["title"]
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"{rep['project']['name']}  |  generated {rep['generated']}"
    ws["A2"].font = Font(italic=True, size=9, color="555555")

    row = 4
    ws.cell(row=row, column=1, value="Summary").font = SUB_FONT
    row += 1
    for label, value in rep["summary"]:
        ws.cell(row=row, column=1, value=str(label)).font = Font(bold=True, size=10)
        ws.cell(row=row, column=2, value=str(value))
        row += 1

    max_widths = {}
    for table in rep["tables"]:
        row += 1
        ws.cell(row=row, column=1, value=table["title"]).font = SUB_FONT
        row += 1
        for idx, col in enumerate(table["columns"], start=1):
            cell = ws.cell(row=row, column=idx, value=str(col))
            cell.fill = HEAD_FILL
            cell.font = Font(bold=True, color="FFFFFF", size=10)
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            cell.border = BORDER
            max_widths[idx] = max(max_widths.get(idx, 10), min(38, len(str(col)) + 4))
        row += 1
        for data_row in table["rows"]:
            for idx, value in enumerate(data_row, start=1):
                cell = ws.cell(row=row, column=idx, value=value if value is not None else NOT_ENTERED)
                cell.border = BORDER
                cell.alignment = Alignment(vertical="top", wrap_text=idx in (1, 2))
                max_widths[idx] = max(max_widths.get(idx, 10),
                                      min(38, len(str(value)) + 3))
            row += 1
        if table.get("note"):
            cell = ws.cell(row=row, column=1, value=table["note"])
            cell.font = Font(italic=True, size=9, color="666666")
            cell.alignment = Alignment(wrap_text=True)
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max(2, len(table["columns"])))
            ws.row_dimensions[row].height = 42
            row += 1

    for idx, width in max_widths.items():
        ws.column_dimensions[get_column_letter(idx)].width = max(12, width)
    ws.freeze_panes = "A4"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


# ----------------------------------------------------------------------------- PDF

def to_pdf(rep):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                    Table, TableStyle)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm,
                            rightMargin=12 * mm, topMargin=10 * mm, bottomMargin=10 * mm,
                            title=_safe(rep["title"]), author="Earthwork PM")
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1x", parent=styles["Title"], fontSize=15, textColor=colors.HexColor("#123B4F"),
                        spaceAfter=2)
    sub = ParagraphStyle("subx", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#555555"),
                         spaceAfter=6)
    h2 = ParagraphStyle("h2x", parent=styles["Heading2"], fontSize=10, textColor=colors.HexColor("#0F5C4A"),
                        spaceBefore=6, spaceAfter=3)
    note = ParagraphStyle("notex", parent=styles["Normal"], fontSize=7.5,
                          textColor=colors.HexColor("#666666"), leading=9)
    cell = ParagraphStyle("cellx", parent=styles["Normal"], fontSize=6.6, leading=7.8)
    head = ParagraphStyle("headx", parent=styles["Normal"], fontSize=6.6, leading=7.8,
                          textColor=colors.white, fontName="Helvetica-Bold")

    flow = [Paragraph(_safe(rep["title"]), h1),
            Paragraph(_safe(f"{rep['project']['name']} &nbsp;|&nbsp; {rep['desc']} "
                            f"&nbsp;|&nbsp; generated {rep['generated']}"), sub)]
    sum_rows = [[Paragraph(_safe(k), head), Paragraph(_safe(v), cell)] for k, v in rep["summary"]]
    if sum_rows:
        t = Table(sum_rows, colWidths=[70 * mm, 70 * mm])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#123B4F")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B9C6CE")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#F2F6F8")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ]))
        flow.append(t)

    page_width = landscape(A4)[0] - 24 * mm
    for table in rep["tables"]:
        flow.append(Paragraph(_safe(table["title"]), h2))
        cols = len(table["columns"])
        width = page_width / cols
        data = [[Paragraph(_safe(c), head) for c in table["columns"]]]
        for r in table["rows"]:
            data.append([Paragraph(_safe(v), cell) for v in r])
        t = Table(data, colWidths=[width] * cols, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123B4F")),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B9C6CE")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6F8")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        flow.append(t)
        if table.get("note"):
            flow.append(Spacer(1, 2))
            flow.append(Paragraph(_safe(table["note"]), note))
        flow.append(Spacer(1, 4))

    doc.build(flow)
    buf.seek(0)
    return buf


def filename(rep, ext):
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    return f"{rep['key']}_{stamp}.{ext}"
