"""Pure calculation engine for earthwork contracting.

No Flask, no database, no network -> every formula here is unit-tested.
Rules followed everywhere:
  * a missing input returns None (shown as NOT ENTERED), never a made-up number;
  * division by zero returns None instead of crashing;
  * "payable CUM" is never assumed to equal one truck trip.
"""
from datetime import date, datetime, timedelta
from math import ceil, floor

# ----------------------------------------------------------------------------- helpers

def num(value, default=None):
    """Parse numbers the way people type them in India: '1,20,000', '₹270', ' 12.5 '."""
    if value is None:
        return default
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("INR", "")
    if s in ("", "-", "--", "NA", "N/A", "NOT ENTERED"):
        return default
    try:
        return float(s)
    except ValueError:
        return default


def div(a, b, default=None):
    a, b = num(a), num(b)
    if a is None or b is None or b == 0:
        return default
    return a / b


def r2(x):
    return None if x is None else round(float(x), 2)


def r3(x):
    return None if x is None else round(float(x), 3)


def pct(part, whole):
    v = div(part, whole)
    return None if v is None else round(v * 100, 2)


def clamp(x, low=0.0, high=None):
    if x is None:
        return None
    x = max(low, x)
    if high is not None:
        x = min(high, x)
    return x


# ----------------------------------------------------------------------------- volume / weight

def loose_volume(bank_cum, swell_factor=0.25):
    """In-situ (bank) volume -> loose volume after digging. 0.25 swell = 25% bulking."""
    b, s = num(bank_cum), num(swell_factor)
    if b is None or s is None:
        return None
    return b * (1 + s)


def bank_volume(loose_cum, swell_factor=0.25):
    l, s = num(loose_cum), num(swell_factor)
    if l is None or s is None or (1 + s) == 0:
        return None
    return l / (1 + s)


def compacted_volume(bank_cum, compaction_factor=0.90):
    b, c = num(bank_cum), num(compaction_factor)
    if b is None or c is None:
        return None
    return b * c


def tonnes_from_cum(cum, density=1.8):
    c, d = num(cum), num(density)
    if c is None or d is None:
        return None
    return c * d


def cum_from_tonnes(tonnes, density=1.8):
    t, d = num(tonnes), num(density)
    if t is None or d in (None, 0):
        return None
    return t / d


def body_volume_cum(body_cft):
    """A tipper body is quoted in cubic feet in India. 1 m3 = 35.3147 cft."""
    v = num(body_cft)
    return None if v is None else v / 35.3147


def payload_volume_cum(legal_payload_t, density=1.8):
    """Legal payload is a weight limit; at a given soil density it caps the volume."""
    return cum_from_tonnes(legal_payload_t, density)


def trip_payable_cum(measured=None, estimated=None, approved=None, rejected=0,
                     legal_payload_t=None, density=1.8):
    """Approved payable volume for one trip line.

    The client pays the lowest of what was measured, estimated and approved, capped by the
    vehicle's legal payload at the site density, minus rejections. One trip is never assumed
    to be a fixed number of cubic metres.
    """
    candidates = [num(x) for x in (approved, measured, estimated) if num(x) is not None]
    if not candidates:
        return None
    payable = min(candidates)
    cap = payload_volume_cum(legal_payload_t, density)
    if cap is not None:
        payable = min(payable, cap)
    payable -= (num(rejected) or 0)
    return max(0.0, payable)


# ----------------------------------------------------------------------------- time / trips

def parse_hhmm(value):
    """'07:30' or '7.30' -> minutes since midnight. None if unreadable."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        # Excel-style fraction of a day, or plain hour
        v = float(value)
        if 0 <= v < 1:
            return int(round(v * 1440))
        return None
    s = str(value).strip().replace(".", ":")
    parts = s.split(":")
    try:
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
    except (ValueError, IndexError):
        return None
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return h * 60 + m


def minutes_between(start, end):
    """Minutes from start to end, handling midnight rollover of the return leg."""
    a, b = parse_hhmm(start), parse_hhmm(end)
    if a is None or b is None:
        return None
    d = b - a
    if d < 0:
        d += 24 * 60
    return d


def cycle_minutes(load_time, depart_time, arrive_time, unload_time, waiting_min=0):
    """Full round trip: loading + loaded travel + unloading/waiting + empty return.

    The four timestamps describe one complete cycle:
      load_time   -> start of loading
      depart_time -> loaded departure
      arrive_time -> arrival at dump point
      unload_time -> end of unloading / start of return
    Empty return time is supplied separately (or derived from the distance), because the
    register only has the four main stamps.
    """
    loading = minutes_between(load_time, depart_time)
    loaded = minutes_between(depart_time, arrive_time)
    unloading = minutes_between(arrive_time, unload_time)
    if None in (loading, loaded, unloading):
        return None
    return loading + loaded + unloading + (num(waiting_min) or 0)


def trip_times(load_time, depart_time, arrive_time, unload_time, one_way_km, speed_kmph=25):
    """Break a trip into legs and estimate the empty return from distance and speed."""
    loading = minutes_between(load_time, depart_time)
    loaded = minutes_between(depart_time, arrive_time)
    unloading = minutes_between(arrive_time, unload_time)
    km, speed = num(one_way_km), num(speed_kmph)
    empty = None
    if km is not None and speed not in (None, 0):
        empty = km / speed * 60
    total = None
    if loading is not None and loaded is not None and unloading is not None:
        total = loading + loaded + unloading + (empty or 0)
    return {
        "loading_min": loading, "loaded_travel_min": loaded,
        "unloading_min": unloading, "empty_return_min": r2(empty),
        "cycle_min": r2(total),
    }


def trips_per_shift(cycle_min, productive_hours=12, efficiency=1.0):
    """How many complete cycles fit in the productive window (rounded down)."""
    c, h, e = num(cycle_min), num(productive_hours), num(efficiency, 1.0)
    if c is None or h is None or c <= 0 or e is None:
        return None
    return floor(h * 60 * e / c)


def trips_per_day(trips, vehicles):
    t, v = num(trips), num(vehicles)
    if t is None or v is None:
        return None
    return t * v


def effective_hours(productive_hours, efficiency=1.0):
    h, e = num(productive_hours), num(efficiency, 1.0)
    if h is None or e is None:
        return None
    return h * e


def cost_per_trip(vehicle_day_cost, fuel_cost, maintenance, driver_cost, trips):
    total = sum(x for x in (num(vehicle_day_cost, 0), num(fuel_cost, 0),
                            num(maintenance, 0), num(driver_cost, 0)) if x is not None)
    t = num(trips)
    if t in (None, 0):
        return None
    return total / t


# ----------------------------------------------------------------------------- machines

def excavator_hourly(bucket_cum, cycle_sec, fill_factor=0.85, efficiency=0.75):
    """Realistic hourly output, not the manufacturer's best-case figure."""
    bucket, cycle = num(bucket_cum), num(cycle_sec)
    fill, eff = num(fill_factor, 0.85), num(efficiency, 0.75)
    if bucket is None or cycle in (None, 0) or fill is None or eff is None:
        return None
    return 3600 / cycle * bucket * fill * eff


def dozer_hourly(blade_cum, cycle_sec, soil_factor=0.8, grade_factor=0.9,
                 distance_factor=0.9, efficiency=0.75):
    b, c = num(blade_cum), num(cycle_sec)
    sf, gf, df, eff = num(soil_factor, 0.8), num(grade_factor, 0.9), num(distance_factor, 0.9), num(efficiency, 0.75)
    if b is None or c in (None, 0) or None in (sf, gf, df, eff):
        return None
    return 3600 / c * b * sf * gf * df * eff


def fleet_hourly_tonnes(hourly_cum, density=1.8):
    h, d = num(hourly_cum), num(density)
    if h is None or d is None:
        return None
    return h * d


# ----------------------------------------------------------------------------- diesel

def fuel_efficiency(km, litres):
    """km per litre for vehicles."""
    return div(km, litres)


def litres_per_hour(litres, hours):
    """Hourly consumption for machines."""
    return div(litres, hours)


def standard_fuel(rate, hours_or_km):
    """Standard consumption = rate (L/h or km/L) x usage. km/L divides instead."""
    r, u = num(rate), num(hours_or_km)
    if r is None or u is None or r <= 0:
        return None
    return r * u


def diesel_deduction(litres, rate_per_litre):
    l, r = num(litres), num(rate_per_litre)
    if l is None or r is None:
        return None
    return l * r


def diesel_variance(actual, standard):
    a, s = num(actual), num(standard)
    if a is None or s is None:
        return {"litres": None, "percent": None}
    return {"litres": r2(a - s), "percent": pct(a - s, s)}


# ----------------------------------------------------------------------------- shift / utilisation

def shift_effective_hours(scheduled_h=12, break_h=0, maintenance_h=0,
                          breakdown_h=0, weather_h=0, other_h=0):
    s = num(scheduled_h)
    if s is None:
        return None
    lost = sum(num(x, 0) or 0 for x in (break_h, maintenance_h, breakdown_h, weather_h, other_h))
    return max(0.0, s - lost)


def utilisation(actual_h, scheduled_h):
    return pct(actual_h, scheduled_h)


# ----------------------------------------------------------------------------- billing

def bill_totals(approved_cum, rate, gst_mode="exclusive", gst_rate=0.18,
                tds_rate=0.02, diesel_deduction=0, other_deduction=0):
    """Running-bill maths, including GST and TDS.

    gst_mode:
      none      -> no GST on the bill
      exclusive -> GST added on top of the gross work value
      inclusive -> gross already contains GST (back-calculated)
    TDS is charged on the taxable value excluding GST (standard practice), never on the
    diesel deduction.
    """
    qty, rt = num(approved_cum), num(rate)
    if qty is None or rt is None:
        return None
    gross = qty * rt
    g_mode = (gst_mode or "none").lower()
    g_rate = num(gst_rate, 0) or 0
    if g_mode == "exclusive":
        taxable = gross
        gst = gross * g_rate
        invoice_total = gross + gst
    elif g_mode == "inclusive":
        taxable = gross / (1 + g_rate) if g_rate else gross
        gst = gross - taxable
        invoice_total = gross
    else:
        taxable, gst, invoice_total = gross, 0.0, gross
    tds = taxable * (num(tds_rate, 0) or 0)
    diesel = num(diesel_deduction, 0) or 0
    other = num(other_deduction, 0) or 0
    net = invoice_total - diesel - tds - other
    return {
        "gross": r2(gross),
        "taxable": r2(taxable),
        "gst": r2(gst),
        "invoice_total": r2(invoice_total),
        "tds": r2(tds),
        "diesel_deduction": r2(diesel),
        "other_deduction": r2(other),
        "net_receivable": r2(net),
        "effective_rate_per_cum": r2(div(net, qty)),
    }


def bill_status(net_receivable, paid_amount, certified_on=None, expected_on=None, today=None):
    net, paid = num(net_receivable) or 0, num(paid_amount) or 0
    outstanding = net - paid
    if paid <= 0:
        status = "certified" if certified_on else "submitted"
    elif outstanding > 0.01:
        status = "part-paid"
    else:
        status = "paid"
    overdue = False
    today = today or date.today()
    if expected_on and status != "paid":
        try:
            overdue = date.fromisoformat(str(expected_on)[:10]) < today
        except ValueError:
            overdue = False
    return {"outstanding": r2(outstanding), "status": status, "overdue": overdue}


# ----------------------------------------------------------------------------- working capital

def working_capital(mobilisation, monthly_opex, payment_delay_days=30,
                    billing_cycle_days=10, certification_delay_days=0,
                    safety_reserve_pct=10):
    """Cash the contractor must arrange before the first payment lands.

    Work done today is paid after (billing cycle + certification + actual payment delay),
    so the contractor funds that whole window out of his own pocket.
    """
    mob, monthly = num(mobilisation, 0) or 0, num(monthly_opex)
    if monthly is None:
        return None
    daily = monthly / 30
    gap_days = (num(payment_delay_days, 0) or 0) + (num(billing_cycle_days, 0) or 0) + (num(certification_delay_days, 0) or 0)
    operating_need = daily * gap_days
    reserve = (mob + operating_need) * (num(safety_reserve_pct, 0) or 0) / 100
    total = mob + operating_need + reserve
    return {
        "daily_opex": r2(daily),
        "cash_gap_days": gap_days,
        "operating_cash_need": r2(operating_need),
        "reserve": r2(reserve),
        "required_working_capital": r2(total),
    }


def wc_scenarios(mobilisation, monthly_opex, billing_cycle_days=10, safety_reserve_pct=10,
                 certification_delay_days=0):
    """Best / normal / worst total cash-gap cases (days from work to money in bank).

    The gap already includes the billing cycle and certification delay, so the payment delay
    passed to working_capital() is reduced by them to avoid counting them twice.
    """
    cases = {"best": 15, "normal": 40, "worst": 75}
    out = {}
    for name, gap in cases.items():
        cycle = num(billing_cycle_days, 10) or 0
        cert = num(certification_delay_days, 0) or 0
        pay_delay = max(0.0, gap - cycle - cert)
        result = working_capital(mobilisation, monthly_opex, pay_delay, cycle, cert,
                                 safety_reserve_pct)
        out[name] = {"payment_delay_days": pay_delay, "total_gap_days": gap, **(result or {})}
    return out


# ----------------------------------------------------------------------------- finance

def finance_summary(contract_cum, done_cum, rate, fixed_cost, variable_cost_per_cum,
                    diesel_cost_per_cum=0, investment=None):
    """Project P&L. Diesel is a real economic cost (it reduces the bill) but not a cash
    outflow to the contractor, so callers pass it separately from cash planning."""
    contract, done, rt = num(contract_cum), num(done_cum), num(rate)
    fixed, var, diesel = num(fixed_cost), num(variable_cost_per_cum), num(diesel_cost_per_cum, 0)
    if rt is None or fixed is None or var is None or diesel is None:
        return None
    done = done or 0
    revenue = done * rt
    cost_cum = var + diesel
    total_cost = fixed + done * cost_cum
    profit = revenue - total_cost
    contribution = rt - cost_cum
    breakeven_cum = div(fixed, contribution) if contribution is not None and contribution > 0 else None
    remaining = None if contract is None else max(0.0, contract - done)
    return {
        "revenue": r2(revenue),
        "total_cost": r2(total_cost),
        "profit": r2(profit),
        "cost_per_cum": r2(div(total_cost, done)),
        "const_per_cum": r2(div(total_cost, done)),
        "contribution_per_cum": r2(contribution),
        "breakeven_cum": r2(breakeven_cum),
        "revenue_per_cum": r2(rt),
        "remaining_cum": r2(remaining),
        "projected_revenue": r2(contract * rt) if contract is not None else None,
        "projected_profit": r2(contract * (contribution) - fixed) if contract is not None else None,
        "roi_percent": pct(profit, investment) if investment else None,
        "margin_percent": pct(profit, revenue),
    }


def sensitivity(contract_qtys, rate, fixed_cost, variable_cost_per_cum,
                diesel_cost_per_cum=0):
    rows = []
    for q in contract_qtys or []:
        qn = num(q)
        if qn is None:
            continue
        f = finance_summary(qn, qn, rate, fixed_cost, variable_cost_per_cum, diesel_cost_per_cum)
        rows.append({"qty": qn, **(f or {})})
    return rows


# ----------------------------------------------------------------------------- planner

def planner(tippers, excavators, lead_km, speed_kmph, load_min, unload_min,
            wait_min, productive_hours, cum_per_trip, efficiency=0.8,
            excavator_hourly_cum=None, density=1.8):
    """Daily production from fleet + cycle time, with the excavator as a second bottleneck.

    Returns both the transport capacity and the digging capacity; actual production is the
    lower of the two. This is why adding tippers alone stops helping after a point.
    """
    t, e = num(tippers), num(excavators)
    lead, speed = num(lead_km), num(speed_kmph)
    load, unload, wait = num(load_min), num(unload_min), num(wait_min, 0)
    ph, cum_trip, eff = num(productive_hours), num(cum_per_trip), num(efficiency, 0.8)
    if None in (t, lead, speed, load, unload, ph, cum_trip) or speed in (None, 0):
        return None
    travel = lead / speed * 60
    cycle = load + unload + wait + 2 * travel
    per_tipper = floor(ph * 60 * eff / cycle) if cycle > 0 else None
    trips_total = (per_tipper or 0) * t
    transport_cum = trips_total * cum_trip
    dig_cum = None
    eh = num(excavator_hourly_cum)
    if eh is not None and e is not None:
        dig_cum = eh * ph * eff * e
    daily = min(transport_cum, dig_cum) if dig_cum is not None else transport_cum
    bottleneck = "transport"
    if dig_cum is not None and dig_cum < transport_cum:
        bottleneck = "excavator"
    return {
        "cycle_min": r2(cycle),
        "travel_min": r2(2 * travel),
        "trips_per_tipper": per_tipper,
        "trips_total": r2(trips_total),
        "transport_cum": r2(transport_cum),
        "excavator_cum": r2(dig_cum),
        "daily_cum": r2(daily),
        "daily_tonnes": r2(tonnes_from_cum(daily, density)),
        "ten_day_cum": r2(daily * 10),
        "bottleneck": bottleneck,
    }


def fleet_comparison(fleet_sizes, **kwargs):
    rows = []
    for n in fleet_sizes or []:
        r = planner(n, **kwargs)
        rows.append({"tippers": n, **(r or {})})
    return rows


# ----------------------------------------------------------------------------- progress

def completion_forecast(contract_cum, done_cum, start_date, as_of=None, active_since=None):
    contract, done = num(contract_cum), num(done_cum)
    if contract in (None, 0) or done is None:
        return {"percent": None, "remaining_cum": None, "eta_date": None, "daily_rate": None}
    as_of = as_of or date.today()
    try:
        start = date.fromisoformat(str(start_date)[:10])
    except (ValueError, TypeError):
        start = None
    # The production rate should be measured from the first day work actually happened,
    # not from a mobilisation date that can be months earlier.
    if active_since:
        try:
            first = date.fromisoformat(str(active_since)[:10])
            if start is None or first > start:
                start = first
        except (ValueError, TypeError):
            pass
    # Count the first working day as day 1: ten days of trips that include today are ten
    # production days, not nine. This keeps the forecast rate equal to the dashboard's
    # "average production per working day" when work happens every day.
    elapsed = max(1, (as_of - start).days + 1) if start else None
    daily = done / elapsed if elapsed else None
    remaining = max(0.0, contract - done)
    eta = None
    if daily and daily > 0:
        days_needed = remaining / daily
        # With very little data the extrapolation can point centuries ahead; such a date
        # is not a real forecast, so it is reported as not available instead of overflowing.
        if days_needed <= 365 * 50:
            eta = (as_of + timedelta(days=ceil(days_needed))).isoformat()
    return {
        "percent": pct(done, contract),
        "remaining_cum": r2(remaining),
        "daily_rate": r2(daily),
        "eta_date": eta,
    }


def reconcile(named_quantities):
    """Compare trip register / weighbridge / survey / client-approved quantities."""
    items = [(k, num(v)) for k, v in (named_quantities or {}).items()]
    items = [(k, v) for k, v in items if v is not None]
    if not items:
        return {"rows": [], "max_variance_percent": None, "reference": None}
    ref_name = "client" if any(k == "client" for k, _ in items) else items[0][0]
    ref = dict(items)[ref_name]
    rows = []
    for k, v in items:
        rows.append({
            "name": k,
            "qty": r2(v),
            "difference": r2(v - ref) if ref is not None else None,
            "variance_percent": pct(v - ref, ref) if ref else None,
        })
    worst = max((abs(r["variance_percent"]) for r in rows if r["variance_percent"] is not None), default=None)
    return {"rows": rows, "reference": ref_name, "max_variance_percent": worst}
