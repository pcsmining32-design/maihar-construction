"""Flask application for the Earthwork Project Management System.

Local only: SQLite in ./data, exports in ./exports, backups in ./backups.
Multiple projects are supported; every table row is scoped by project_id and the sidebar
switches the active project.
"""
import io
import os
import shutil
import tempfile
from datetime import date, datetime, timedelta

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request,
                   send_file, send_from_directory, url_for)

import calculations as calc
import config
import database
import exports
import models

app = Flask(__name__)
app.config["SECRET_KEY"] = config.SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH
app.jinja_env.trim_blocks = True
app.jinja_env.lstrip_blocks = True

_database_ready = False


# ----------------------------------------------------------------------------- db plumbing

def get_db():
    if "db" not in g:
        g.db = database.connect()
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.before_request
def ensure_db():
    global _database_ready
    if not _database_ready:
        database.init_db()
        database.maybe_auto_backup()
        _database_ready = True


def project_id():
    return database.active_project_id(get_db())


# ----------------------------------------------------------------------------- template helpers

@app.template_filter("inr")
def f_inr(value, decimals=0):
    return exports.inr(value, decimals)


@app.template_filter("money")
def f_money(value, decimals=0):
    return exports.money(value, decimals)


@app.template_filter("num")
def f_num(value, decimals=2):
    return exports.num(value, decimals)


@app.template_filter("pct")
def f_pct(value, decimals=2):
    return exports.pct_text(value, decimals)


@app.template_filter("dmy")
def f_dmy(value):
    if not value:
        return exports.NOT_ENTERED
    s = str(value)[:10]
    try:
        return date.fromisoformat(s).strftime("%d-%m-%Y")
    except ValueError:
        return s


@app.template_filter("nice")
def f_nice(value):
    if value is None or value == "":
        return exports.NOT_ENTERED
    return value


EXTRA_LABELS = {
    "payable_cum": "Payable cum",
    "cycle_min": "Cycle (min)",
    "reg_no": "Vehicle",
    "gross": "Gross",
    "net_receivable": "Net receivable",
    "status": "Status",
    "outstanding": "Outstanding",
    "overdue": "Overdue",
    "entity_label": "Vehicle / machine",
    "paid_amount": "Paid",
}


def label_for(entity, key):
    for spec in models.ENTITIES.get(entity, {}).get("fields", []):
        if spec["key"] == key:
            return spec["label"]
    return EXTRA_LABELS.get(key, key.replace("_", " ").title())


@app.context_processor
def inject_globals():
    db = get_db()
    try:
        projects = models.all_projects(db)
        pid = project_id()
        current = models.get_project(db, pid)
    except Exception:  # empty database should still render an error page, not crash
        projects, pid, current = [], None, None
    return {
        "projects": projects,
        "current_project": current,
        "active_pid": pid,
        "entities": models.ENTITIES,
        "today": date.today().isoformat(),
        "money": exports.money,
        "inr": exports.inr,
        "not_entered": exports.NOT_ENTERED,
        "report_list": exports.REPORTS,
        "db_path": config.DB_PATH,
    }


# ----------------------------------------------------------------------------- dashboard

def _alerts(db, pid):
    """Document expiry alerts for vehicles; 30-day window."""
    alerts = []
    limit = (date.today() + timedelta(days=30)).isoformat()
    for v in db.execute("SELECT * FROM vehicles WHERE project_id=?", (pid,)).fetchall():
        for field, label in (("insurance_expiry", "Insurance"), ("fitness_expiry", "Fitness"),
                             ("permit_expiry", "Permit"), ("puc_expiry", "PUC")):
            value = v[field]
            if value and str(value)[:10] <= limit:
                alerts.append({"vehicle": v["reg_no"], "what": label,
                               "on": str(value)[:10],
                               "expired": str(value)[:10] < date.today().isoformat()})
    return sorted(alerts, key=lambda a: a["on"])[:12]


def _dashboard_context(db, pid):
    totals = models.project_totals(db, pid)
    trips = models.trip_view(db, pid, "", 12)
    bills = models.bills_view(db, pid, "", 6)
    diesel = models.diesel_totals(db, pid)
    # Payable cum per day uses the same rule as the trip register.
    view = models.trip_view(db, pid, "", 100000)
    daily = {}
    for t in view:
        daily[t["date"]] = daily.get(t["date"], 0.0) + (t["payable_cum"] or 0)
    days = sorted(daily)[-14:]
    chart = {"labels": [d[5:] for d in days], "values": [round(daily[d], 2) for d in days]}
    expense_chart = {
        "labels": [k.replace("_", " ").title() for k in totals["expense_by_category"]],
        "values": [round(v, 2) for v in totals["expense_by_category"].values()],
    }
    upcoming = [b for b in bills if b["outstanding"] and b["outstanding"] > 0.01]
    import demo
    return {
        "t": totals,
        "recent_trips": trips,
        "bills": bills,
        "diesel": diesel,
        "alerts": _alerts(db, pid),
        "chart": chart,
        "expense_chart": expense_chart,
        "upcoming": upcoming,
        "demo_on": demo.demo_active(db, pid),
    }


@app.route("/")
def dashboard():
    db = get_db()
    return render_template("dashboard.html", **_dashboard_context(db, project_id()))


@app.route("/api/dashboard")
def api_dashboard():
    db = get_db()
    totals = models.project_totals(db, project_id())
    totals.pop("project", None)
    totals.pop("expense_by_category", None)
    return jsonify(totals)


# ----------------------------------------------------------------------------- projects

@app.route("/projects")
def projects():
    db = get_db()
    rows = models.all_projects(db)
    counts = {}
    for r in rows:
        counts[r["id"]] = {
            "trips": db.execute("SELECT COUNT(*) c FROM trips WHERE project_id=?", (r["id"],)).fetchone()["c"],
            "bills": db.execute("SELECT COUNT(*) c FROM bills WHERE project_id=?", (r["id"],)).fetchone()["c"],
            "expenses": db.execute("SELECT COUNT(*) c FROM expenses WHERE project_id=?", (r["id"],)).fetchone()["c"],
        }
    return render_template("projects.html", rows=rows, counts=counts)


@app.route("/projects/new", methods=["GET", "POST"])
def project_new():
    db = get_db()
    if request.method == "POST":
        new_id, errors = models.save_project(db, request.form)
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("project_form.html", row=request.form, fields=models.PROJECT_FIELDS,
                                   mode="new")
        database.set_setting(db, "active_project_id", new_id)
        flash("Naya project ban gaya aur active ho gaya.", "ok")
        return redirect(url_for("dashboard"))
    return render_template("project_form.html", row=config.DEFAULT_PROJECT, fields=models.PROJECT_FIELDS,
                           mode="new")


@app.route("/projects/<int:pid>/edit", methods=["GET", "POST"])
def project_edit(pid):
    db = get_db()
    row = models.get_project(db, pid)
    if not row:
        abort(404)
    if request.method == "POST":
        _, errors = models.save_project(db, request.form, pid)
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("project_form.html", row=request.form, fields=models.PROJECT_FIELDS,
                                   mode="edit", pid=pid)
        flash("Project details update ho gayi.", "ok")
        return redirect(url_for("projects"))
    return render_template("project_form.html", row=row, fields=models.PROJECT_FIELDS,
                           mode="edit", pid=pid)


@app.route("/projects/<int:pid>/activate", methods=["POST"])
def project_activate(pid):
    db = get_db()
    if not models.get_project(db, pid):
        abort(404)
    database.set_setting(db, "active_project_id", pid)
    database.audit(db, "activate", "projects", pid, pid, "active project switched")
    flash("Active project badal gaya.", "ok")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/projects/<int:pid>/delete", methods=["POST"])
def project_delete(pid):
    db = get_db()
    row = models.get_project(db, pid)
    if not row:
        abort(404)
    used = db.execute(
        "SELECT (SELECT COUNT(*) FROM trips WHERE project_id=?) + "
        "(SELECT COUNT(*) FROM bills WHERE project_id=?) + "
        "(SELECT COUNT(*) FROM expenses WHERE project_id=?) + "
        "(SELECT COUNT(*) FROM diesel WHERE project_id=?) + "
        "(SELECT COUNT(*) FROM vehicles WHERE project_id=?) + "
        "(SELECT COUNT(*) FROM machines WHERE project_id=?) + "
        "(SELECT COUNT(*) FROM payments WHERE project_id=?) AS c",
        (pid, pid, pid, pid, pid, pid, pid)).fetchone()["c"]
    if used:
        flash("Is project me data hai (trips/bills/expenses/diesel). Delete block hai - "
              "records pehle export/backup karein.", "error")
        return redirect(url_for("projects"))
    if request.form.get("confirm_text", "").strip().upper() != "DELETE":
        flash("Delete ke liye DELETE type karna zaroori hai.", "error")
        return redirect(url_for("projects"))
    db.execute("DELETE FROM projects WHERE id=?", (pid,))
    db.commit()
    database.audit(db, "delete", "projects", pid, pid, str(row["name"]))
    if models.all_projects(db):
        database.set_setting(db, "active_project_id", models.all_projects(db)[0]["id"])
    flash("Project delete ho gaya.", "ok")
    return redirect(url_for("projects"))


# ----------------------------------------------------------------------------- generic entities

def _rows_for(db, entity, pid, search):
    if entity == "trips":
        return models.trip_view(db, pid, search)
    if entity == "bills":
        return models.bills_view(db, pid, search)
    out = [dict(r) for r in models.rows(db, entity, pid, search)]
    if entity == "payments":
        bills = {r["id"]: r["bill_no"] for r in db.execute(
            "SELECT id, bill_no FROM bills WHERE project_id=?", (pid,)).fetchall()}
        for r in out:
            r["bill_no"] = bills.get(r["bill_id"])
    return out


@app.route("/<entity>")
def entity_list(entity):
    if entity not in models.ENTITIES:
        abort(404)
    db = get_db()
    pid = project_id()
    search = request.args.get("q", "").strip()
    info = models.ENTITIES[entity]
    rows = _rows_for(db, entity, pid, search)
    columns = info["list"]
    return render_template("list.html", entity=entity, info=info, rows=rows, columns=columns,
                           search=search, label_for=lambda k: label_for(entity, k))


def _form_context(db, entity, pid, row, mode, row_id=None):
    info = models.ENTITIES[entity]
    options = {}
    for spec in info["fields"]:
        if spec["type"] == "fk":
            options[spec["key"]] = models.fk_options(db, spec["table"], pid, spec["label_field"])
    return {"entity": entity, "info": info, "fields": info["fields"], "row": row,
            "mode": mode, "row_id": row_id, "options": options,
            "back_url": url_for("entity_list", entity=entity)}


@app.route("/<entity>/new", methods=["GET", "POST"])
def entity_new(entity):
    if entity not in models.ENTITIES:
        abort(404)
    db = get_db()
    pid = project_id()
    if request.method == "POST":
        form = request.form.to_dict()
        if entity == "bills":
            new_id, errors = models.save_bill(db, pid, form)
        else:
            new_id, errors = models.insert(db, entity, pid, form)
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("form.html", **_form_context(db, entity, pid, form, "new"))
        if entity == "payments":
            models.attach_bill(db, pid, new_id)
        flash(f"{models.ENTITIES[entity]['title']} entry save ho gayi.", "ok")
        if entity == "bills":
            return redirect(url_for("bill_detail", bill_id=new_id))
        return redirect(url_for("entity_list", entity=entity))
    row = {spec["key"]: spec.get("default", "") for spec in models.ENTITIES[entity]["fields"]}
    if entity in ("trips", "diesel", "shifts", "measurements", "expenses"):
        row["date"] = today_value()
    if entity == "bills":
        p = models.get_project(db, pid)
        row["rate"] = p["rate_per_cum"]
        row["gst_mode"] = p["gst_mode"]
        row["gst_rate"] = p["gst_rate"]
        row["tds_rate"] = p["tds_rate"]
        last = db.execute("SELECT period_end FROM bills WHERE project_id=? ORDER BY period_end DESC LIMIT 1",
                          (pid,)).fetchone()
        try:
            start = (date.fromisoformat(str(last["period_end"])[:10]) + timedelta(days=1)
                     if last else date.today())
        except ValueError:
            start = date.today()
        row["period_start"] = start.isoformat()
        row["period_end"] = (start + timedelta(days=9)).isoformat()
    return render_template("form.html", **_form_context(db, entity, pid, row, "new"))


@app.route("/<entity>/<int:row_id>/edit", methods=["GET", "POST"])
def entity_edit(entity, row_id):
    if entity not in models.ENTITIES:
        abort(404)
    db = get_db()
    pid = project_id()
    existing = models.get_row(db, entity, row_id, pid)
    if not existing:
        abort(404)
    if request.method == "POST":
        form = request.form.to_dict()
        if entity == "bills":
            _, errors = models.save_bill(db, pid, form, row_id)
        else:
            _, errors = models.update(db, entity, row_id, pid, form)
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("form.html", **_form_context(db, entity, pid, form, "edit", row_id))
        if entity == "payments":
            models.attach_bill(db, pid, row_id)
        flash("Entry update ho gayi.", "ok")
        if entity == "bills":
            return redirect(url_for("bill_detail", bill_id=row_id))
        return redirect(url_for("entity_list", entity=entity))
    return render_template("form.html", **_form_context(db, entity, pid, dict(existing), "edit", row_id))


@app.route("/<entity>/<int:row_id>/delete", methods=["POST"])
def entity_delete(entity, row_id):
    if entity not in models.ENTITIES:
        abort(404)
    db = get_db()
    pid = project_id()
    row = models.get_row(db, entity, row_id, pid)
    if not row:
        abort(404)
    need_typed = entity in ("bills", "payments", "diesel")
    if need_typed and request.form.get("confirm_text", "").strip().upper() != "DELETE":
        flash("Historical record delete karne ke liye DELETE type karein.", "error")
        return redirect(url_for("entity_list", entity=entity))
    if entity == "bills":
        paid = db.execute("SELECT COUNT(*) c FROM payments WHERE bill_id=? AND project_id=?",
                          (row_id, pid)).fetchone()["c"]
        if paid:
            flash("Is bill ke payments jud gaye hain. Pehle payments delete karein, "
                  "phir bill.", "error")
            return redirect(url_for("bill_detail", bill_id=row_id))
    models.delete(db, entity, row_id, pid)
    if entity == "payments" and row["bill_id"]:
        models.refresh_bill_payment(db, row["bill_id"], pid)
    flash("Record delete ho gaya (audit log me entry hai).", "ok")
    return redirect(url_for("entity_list", entity=entity))


def today_value():
    return date.today().isoformat()


# ----------------------------------------------------------------------------- trips computed

@app.route("/api/trip-preview")
def api_trip_preview():
    """Live helper the form calls: shows payable cum and cycle time before saving."""
    db = get_db()
    pid = project_id()
    density = models._density(db, pid)
    payload = None
    vid = calc.num(request.args.get("vehicle_id"))
    if vid:
        v = db.execute("SELECT legal_payload_t FROM vehicles WHERE id=? AND project_id=?",
                       (vid, pid)).fetchone()
        payload = v["legal_payload_t"] if v else None
    payable = calc.trip_payable_cum(
        measured=request.args.get("measured_cum"), estimated=request.args.get("estimated_cum"),
        approved=request.args.get("approved_cum"), rejected=request.args.get("rejected_cum"),
        legal_payload_t=payload, density=density)
    times = calc.trip_times(request.args.get("load_time"), request.args.get("depart_time"),
                            request.args.get("arrive_time"), request.args.get("unload_time"),
                            request.args.get("one_way_km"))
    return jsonify({"payable_cum": calc.r2(payable), "times": times,
                    "density": density, "legal_payload_t": payload})


# ----------------------------------------------------------------------------- planner

PLANNER_DEFAULTS = {
    "tippers": 10, "excavators": 2, "lead_km": 7.5, "speed_kmph": 30,
    "load_min": 12, "unload_min": 6, "wait_min": 10, "productive_hours": 10,
    "cum_per_trip": 16, "efficiency": 0.8, "excavator_hourly_cum": 90,
}


def _planner_inputs(db, pid):
    p = models.get_project(db, pid)
    d = dict(PLANNER_DEFAULTS)
    d["lead_km"] = calc.num(p["lead_km"], d["lead_km"])
    d["productive_hours"] = 10
    tippers = db.execute("SELECT COUNT(*) c FROM vehicles WHERE project_id=? AND kind='tipper'",
                         (pid,)).fetchone()["c"]
    if tippers:
        d["tippers"] = tippers
    exc = db.execute("SELECT * FROM machines WHERE project_id=? AND kind='excavator'", (pid,)).fetchall()
    if exc:
        d["excavators"] = len(exc)
        hourly = []
        for m in exc:
            h = calc.excavator_hourly(m["bucket_cum"], m["cycle_sec"])
            if h:
                hourly.append(h)
        if hourly:
            d["excavator_hourly_cum"] = round(sum(hourly), 2)
    return d


@app.route("/planner", methods=["GET", "POST"])
def planner():
    db = get_db()
    pid = project_id()
    inputs = _planner_inputs(db, pid)
    if request.method == "POST":
        for key in list(inputs):
            if key in request.form:
                inputs[key] = request.form.get(key)
    args = {k: calc.num(v) for k, v in inputs.items()}
    result = calc.planner(
        args["tippers"], args["excavators"], args["lead_km"], args["speed_kmph"],
        args["load_min"], args["unload_min"], args["wait_min"], args["productive_hours"],
        args["cum_per_trip"], args["efficiency"], args["excavator_hourly_cum"],
        models._density(db, pid))
    fleet = calc.fleet_comparison(
        [6, 8, 10, 12, 14, 16, 18, 20, 25],
        excavators=args["excavators"], lead_km=args["lead_km"], speed_kmph=args["speed_kmph"],
        load_min=args["load_min"], unload_min=args["unload_min"], wait_min=args["wait_min"],
        productive_hours=args["productive_hours"], cum_per_trip=args["cum_per_trip"],
        efficiency=args["efficiency"], excavator_hourly_cum=args["excavator_hourly_cum"],
        density=models._density(db, pid))
    p = models.get_project(db, pid)
    rate = calc.num(p["rate_per_cum"], 0) or 0
    for row in fleet:
        row["ten_day_value"] = calc.r2((row.get("ten_day_cum") or 0) * rate) if row.get("daily_cum") is not None else None
        row["value_per_tipper"] = calc.r2(calc.div(row["ten_day_value"], row["tippers"])) if row.get("ten_day_value") else None
        row["per_tipper_cum"] = calc.r2(calc.div(row.get("daily_cum"), row["tippers"])) if row.get("daily_cum") is not None else None
    best = None
    if fleet:
        valid = [f for f in fleet if f.get("daily_cum") is not None]
        if valid:
            # Smallest fleet that already reaches the maximum achievable output. Adding
            # tippers beyond the bottleneck only raises cost, not production.
            top = max(f["daily_cum"] for f in valid)
            reach = [f for f in valid if f["daily_cum"] >= top * 0.999]
            best = min(reach, key=lambda f: f["tippers"])
    return render_template("planner.html", inputs=inputs, result=result, fleet=fleet,
                           best=best, rate=rate)


# ----------------------------------------------------------------------------- working capital

@app.route("/working-capital", methods=["GET", "POST"])
def working_capital():
    db = get_db()
    pid = project_id()
    p = models.get_project(db, pid)
    totals = models.project_totals(db, pid)
    form = {
        "mobilisation": totals["mobilisation"] or 0,
        "monthly_opex": totals["monthly_opex"] or 0,
        "billing_cycle_days": calc.num(p["payment_cycle_days"], 10),
        "payment_delay_days": calc.num(p["payment_delay_days"], 30),
        "certification_delay_days": 0,
        "safety_reserve_pct": 10,
    }
    if request.method == "POST":
        for k in form:
            if k in request.form:
                form[k] = request.form.get(k)
    args = {k: calc.num(v, 0) for k, v in form.items()}
    wc = calc.working_capital(args["mobilisation"], args["monthly_opex"], args["payment_delay_days"],
                              args["billing_cycle_days"], args["certification_delay_days"],
                              args["safety_reserve_pct"])
    scenarios = calc.wc_scenarios(args["mobilisation"], args["monthly_opex"],
                                  args["billing_cycle_days"], args["safety_reserve_pct"],
                                  args["certification_delay_days"])
    monthly_expense = db.execute(
        "SELECT category, SUM(amount) s FROM expenses WHERE project_id=? GROUP BY category",
        (pid,)).fetchall()
    return render_template("working_capital.html", form=form, wc=wc, scenarios=scenarios,
                           totals=totals, project=p,
                           expense_by_category=[(r["category"], r["s"]) for r in monthly_expense])


# ----------------------------------------------------------------------------- bills

@app.route("/bills/<int:bill_id>")
def bill_detail(bill_id):
    db = get_db()
    pid = project_id()
    bill = models.get_row(db, "bills", bill_id, pid)
    if not bill:
        abort(404)
    view = models.bill_view(db, pid, bill)
    payments = db.execute("SELECT * FROM payments WHERE project_id=? AND bill_id=? ORDER BY date",
                          (pid, bill_id)).fetchall()
    return render_template("bill_detail.html", bill=view, payments=payments)


@app.route("/bills/<int:bill_id>/payments/new", methods=["POST"])
def bill_payment_new(bill_id):
    db = get_db()
    pid = project_id()
    bill = models.get_row(db, "bills", bill_id, pid)
    if not bill:
        abort(404)
    form = request.form.to_dict()
    form["bill_id"] = bill_id
    if not form.get("date"):
        form["date"] = today_value()
    new_id, errors = models.insert(db, "payments", pid, form)
    if errors:
        for e in errors:
            flash(e, "error")
    else:
        models.attach_bill(db, pid, new_id)
        flash("Payment entry ho gayi.", "ok")
    return redirect(url_for("bill_detail", bill_id=bill_id))


# ----------------------------------------------------------------------------- reports / exports

@app.route("/reports")
def reports():
    db = get_db()
    pid = project_id()
    meta = []
    for r in exports.REPORTS:
        meta.append({"key": r["key"], "title": r["title"], "desc": r["desc"]})
    return render_template("reports.html", reports=meta,
                           totals=models.project_totals(db, pid))


@app.route("/reports/<key>.<ext>")
def report_download(key, ext):
    if key not in exports.REPORT_KEYS or ext not in ("xlsx", "pdf"):
        abort(404)
    db = get_db()
    pid = project_id()
    rep = exports.build(db, pid, key)
    if ext == "xlsx":
        buf = exports.to_xlsx(rep)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        buf = exports.to_pdf(rep)
        mime = "application/pdf"
    # Keep a copy in ./exports so the user has a history without clicking twice.
    try:
        full = os.path.join(config.EXPORT_DIR, exports.filename(rep, ext))
        with open(full, "wb") as fh:
            fh.write(buf.getvalue())
    except OSError as exc:
        database.log_error(f"export copy failed: {exc}")
    buf.seek(0)
    return send_file(buf, mimetype=mime, as_attachment=True,
                     download_name=exports.filename(rep, ext))


@app.route("/exports/<path:name>")
def export_file(name):
    safe = os.path.basename(name)
    full = os.path.join(config.EXPORT_DIR, safe)
    if not os.path.exists(full):
        abort(404)
    return send_from_directory(config.EXPORT_DIR, safe, as_attachment=True)


# ----------------------------------------------------------------------------- backup / restore

@app.route("/backup")
def backup():
    return render_template("backup.html", backups=database.list_backups(),
                           exports_dir=config.EXPORT_DIR,
                           export_files=sorted(os.listdir(config.EXPORT_DIR), reverse=True)[:20]
                           if os.path.isdir(config.EXPORT_DIR) else [])


@app.route("/backup/create", methods=["POST"])
def backup_create():
    try:
        path = database.backup_db("manual")
        database.audit(get_db(), "backup", "database", None, None, os.path.basename(path))
        flash(f"Backup ban gaya: {os.path.basename(path)}", "ok")
    except Exception as exc:
        flash(f"Backup fail: {exc}", "error")
        database.log_error(f"backup failed: {exc}")
    return redirect(url_for("backup"))


@app.route("/backup/download/<name>")
def backup_download(name):
    safe = os.path.basename(name)
    full = os.path.join(config.BACKUP_DIR, safe)
    if not os.path.exists(full):
        abort(404)
    return send_from_directory(config.BACKUP_DIR, safe, as_attachment=True)


@app.route("/backup/restore/<name>", methods=["POST"])
def backup_restore(name):
    safe = os.path.basename(name)
    source = os.path.join(config.BACKUP_DIR, safe)
    if not os.path.exists(source):
        abort(404)
    if request.form.get("confirm_text", "").strip().upper() != "RESTORE":
        flash("Restore ke liye RESTORE type karein.", "error")
        return redirect(url_for("backup"))
    try:
        safety = database.restore_db(source)
        database.audit(get_db(), "restore", "database", None, None,
                       f"restored {safe}; safety={os.path.basename(safety) if safety else '-'}")
        flash(f"Restore ho gaya. Purani DB ka safety backup: "
              f"{os.path.basename(safety) if safety else 'nahi'}", "ok")
    except Exception as exc:
        flash(f"Restore fail: {exc}", "error")
        database.log_error(f"restore failed: {exc}")
    return redirect(url_for("backup"))


@app.route("/backup/upload", methods=["POST"])
def backup_upload():
    file = request.files.get("file")
    if not file or not file.filename:
        flash("Koi file select nahi hui.", "error")
        return redirect(url_for("backup"))
    if request.form.get("confirm_text", "").strip().upper() != "RESTORE":
        flash("Upload restore ke liye RESTORE type karein.", "error")
        return redirect(url_for("backup"))
    tmp = os.path.join(tempfile.gettempdir(), "ewms_restore_upload.db")
    file.save(tmp)
    try:
        safety = database.restore_db(tmp)
        database.audit(get_db(), "restore", "database", None, None,
                       f"uploaded file; safety={os.path.basename(safety) if safety else '-'}")
        flash("Uploaded backup restore ho gaya.", "ok")
    except Exception as exc:
        flash(f"Restore fail: {exc}", "error")
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return redirect(url_for("backup"))


# ----------------------------------------------------------------------------- audit

@app.route("/audit")
def audit_log():
    db = get_db()
    pid = request.args.get("project", "").strip()
    sql = "SELECT * FROM audit"
    params = []
    if pid == "active":
        sql += " WHERE project_id=?"
        params.append(project_id())
    elif pid.isdigit():
        sql += " WHERE project_id=?"
        params.append(int(pid))
    sql += " ORDER BY id DESC LIMIT 500"
    return render_template("audit.html", rows=db.execute(sql, params).fetchall(),
                           filter_project=pid)


# ----------------------------------------------------------------------------- demo data

@app.route("/demo/load", methods=["POST"])
def demo_load():
    db = get_db()
    pid = project_id()
    if request.form.get("confirm_text", "").strip().upper() != "DEMO":
        flash("Demo data ke liye DEMO type karein.", "error")
        return redirect(url_for("dashboard"))
    import demo
    counts = demo.load(db, pid)
    flash("DEMO data load ho gaya (har row ke notes me [DEMO] likha hai). "
          f"{counts['vehicles']} vehicles, {counts['trips']} trip lines, "
          f"{counts['expenses']} expenses, {counts['bills']} bills, {counts['diesel']} diesel rows.",
          "ok")
    return redirect(url_for("dashboard"))


@app.route("/demo/clear", methods=["POST"])
def demo_clear():
    db = get_db()
    pid = project_id()
    if request.form.get("confirm_text", "").strip().upper() != "DEMO":
        flash("Demo data hatane ke liye DEMO type karein.", "error")
        return redirect(url_for("dashboard"))
    import demo
    removed = demo.clear(db, pid)
    flash(f"DEMO rows hata diye ({removed} rows).", "ok")
    return redirect(url_for("dashboard"))


# ----------------------------------------------------------------------------- errors

@app.errorhandler(404)
def not_found(exc):
    return render_template("error.html", code=404,
                           message="Yeh page ya record nahi mila."), 404


@app.errorhandler(500)
def server_error(exc):
    database.log_error(f"500: {exc}")
    return render_template("error.html", code=500,
                           message="Server error. logs/errors.log check karein."), 500


@app.errorhandler(413)
def too_large(exc):
    return render_template("error.html", code=413,
                           message="File bahut badi hai (max 128 MB)."), 413


if __name__ == "__main__":
    database.init_db()
    print("=" * 66)
    print(" Earthwork Project Management System")
    print(" Open: http://127.0.0.1:5000")
    print(" Database:", config.DB_PATH)
    print("=" * 66)
    app.run(host="127.0.0.1", port=5000, debug=False)
