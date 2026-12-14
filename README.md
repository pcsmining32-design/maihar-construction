# Earthwork Project Management System

TATA Steel Meramandali (earth cutting / excavation) ke liye offline project management,
fleet planning, 10-day billing, diesel reconciliation aur working-capital software.
Ek hi database me **multiple projects** rakh sakte hain — Meramandali abhi, Joda baad me.

- Python 3 + Flask + SQLite + HTML/CSS/vanilla JS
- Excel export: OpenPyXL · PDF export: ReportLab
- Koi cloud nahi, koi paid API nahi, setup ke baad internet ki zaroorat nahi
- Data sirf aapke PC par: `data/earthwork.db`

> Yeh software calculation aur record-keeping ka tool hai. Client ki approved measurement,
> legal GVW/axle load, GST/TDS ki final position aur contract terms hi authoritative hain.
> Kisi bhi number ko client document se cross-check karein.

---

## 1. Install (ek baar)

Windows 10/11 par PowerShell kholen, is folder me aayein aur chalayein:

```powershell
cd "C:\Users\Admin\Documents\Default Project\TATA_MERAMANDALI_PROJECT"
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Script yeh karta hai:

1. Python check (3.10+ chahiye)
2. `.venv` virtual environment banata hai
3. `requirements.txt` se Flask, openpyxl, reportlab install karta hai
4. `data/`, `exports/`, `backups/`, `logs/` folders aur SQLite database banata hai
5. `tests/` ki poori suite chalata hai

Agar PowerShell script block ho to pehle:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## 2. Roz chalana

```powershell
cd "C:\Users\Admin\Documents\Default Project\TATA_MERAMANDALI_PROJECT"
.\run.ps1
```

Browser khulega: <http://127.0.0.1:5000> — band karne ke liye `Ctrl+C`.

Manual tareeqa:

```powershell
.\.venv\Scripts\python.exe app.py
```

## 3. Pehla din — entry order

1. **Projects** → apna project edit karein (rate, quantity, lead, density, GST/TDS defaults).
2. **Vehicles** → har 12-tyre tipper alag row. GVW, empty weight, legal payload, body cft.
   Payload kabhi copy-paste se assume nahi karna — RC se dekhein.
3. **Excavator / dozer** → bucket, cycle seconds, monthly rent.
4. **Expenses** → mobilisation (one-time) aur monthly operating kharch.
5. **Trips** → roz ki trip entry. Save se pehle live preview payable cum aur cycle time dikhata hai.
6. **Diesel** → Tata Steel issue slip ke hisaab se.
7. **12-hour shift** → productive hours aur stoppages.
8. **Bills** → 10 din ka running bill; GST/TDS/diesel deduction ke saath.
9. **Payments** → bill ke andar se payment entry; outstanding khud update hota hai.
10. **Reports** → Excel/PDF download.

UI turant dekhna ho to dashboard par **Load DEMO data** dabayein. Har demo row ke notes me
`[DEMO]` hota hai; kaam shuru karne se pehle **DEMO data hatao** dabayein.

## 4. Multi-project (Meramandali + Joda)

- Har table me `project_id` hai; har query usi project tak limited hai.
- Naya project banate hi woh active ho jata hai; sidebar ke dropdown se switch karein.
- Joda ka data Meramandali ke dashboard/reports me kabhi mix nahi hoga.
- Project delete tabhi hota hai jab usme koi record na ho — data wale project ko pehle
  export/backup karein. Delete ke liye `DELETE` type karna padta hai.

## 5. Calculation rules (jo code me bhi test hue hain)

### Payable cubic metre
```
payable = min(measured, estimated, client-approved)
          capped at  legal_payload / soil_density
          minus rejected
          (kabhi negative nahi)
```
Ek trip ka fixed cum **assume nahi** kiya jata. Legal payload weight limit hai, volume nahi.

### Volume / weight
```
loose      = bank × (1 + swell)          swell 0.25 = 25% bulking
compacted  = bank × compaction_factor   (default 0.90)
tonnes     = cum × density              (default 1.8 t/cum bank)
body_cum   = body_cft / 35.3147
```

### Cycle time
```
loading   = depart - load
loaded    = arrive - depart
unloading = unload - arrive
empty     = one_way_km / speed × 60
cycle     = loading + loaded + unloading + empty (+ waiting)
trips     = floor(productive_hours × 60 × efficiency / cycle)
```
Midnight rollover handle hota hai (23:30 → 00:30 = 60 min).

### Machine productivity (manufacturer max nahi)
```
excavator cum/h = 3600 / cycle_sec × bucket × fill × efficiency
dozer cum/h     = 3600 / cycle_sec × blade × soil × grade × distance × efficiency
```

### Daily planner
```
transport_cum  = trips_per_tipper × tippers × cum_per_trip
excavator_cum  = hourly_output × productive_h × efficiency × excavators
daily_cum      = min(transport_cum, excavator_cum)
```
Jo bottleneck hai wahi din ka production hai.

### Running bill
```
gross = approved_cum × rate
GST extra (exclusive) : taxable = gross,        GST = gross × rate
GST included          : taxable = gross/(1+r),  GST = gross - taxable
Without GST           : taxable = gross,        GST = 0
TDS = taxable × tds_rate            (diesel deduction par TDS nahi)
net = invoice_total − diesel_deduction − TDS − other deductions
```

### Diesel
Tata Steel diesel deta hai aur bill se deduct karta hai:
- **economic cost** ke roop me P&L me aata hai,
- **bill deduction** ke roop me receivable kam karta hai,
- contractor ke **cash working capital** me nahi jodha jata (double counting nahi).

### Working capital
```
monthly_opex = booked operating expenses ÷ months that have expense data
daily_opex = monthly_opex / 30
gap_days   = billing cycle + certification delay + payment delay
operating  = daily_opex × gap_days
reserve    = (mobilisation + operating) × reserve%
required   = mobilisation + operating + reserve
```
Best / normal / worst: 15 / 40 / 75 din **total cash gap** (work → money in bank).
Normal scenario (40 din) dashboard ke direct calculation se exactly match karta hai.

### Missing data
Koi input na ho to result `None` hai aur screen/report par **NOT ENTERED** dikhta hai.
Zero assume nahi kiya jata. Division by zero bhi `None` deta hai, crash nahi.

## 6. Reports (Excel + PDF)

1. Daily Production Report
2. Vehicle-wise Trip Report
3. Machinery Utilisation Report
4. Daily Diesel Report
5. 10-Day Running Bill
6. Payment Outstanding Report
7. Working Capital Report
8. Monthly Profit & Loss
9. Project Progress Report
10. Complete Project Financial Report (break-even + 2/3/4 lakh cum sensitivity)

Har download ki copy `exports/` me bhi rehti hai. PDF me base-14 font use hota hai,
isliye PDF text English/ASCII me hai (₹ → `Rs.`), taaki kisi PC par font missing na ho.

## 7. Data safety

- SQLite WAL mode, foreign keys ON.
- Har create/update/delete ka **audit log** (System → Audit log).
- App start hone par din me ek baar **automatic backup**; manual backup bhi.
- Restore se pehle current DB ka safety backup banta hai.
- Historical **bills / payments / diesel** delete karne ke liye `DELETE` type karna padta hai.
- Bill ke payments judne ke baad bill delete nahi hota.
- Backup `backups/` me; pen drive/Drive par bhi rakhein.

## 8. Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

88+ tests: volumes, payload cap, cycle time, machines, diesel, GST (teen modes),
TDS base, payments, working capital, finance, planner bottleneck, completion,
multi-project isolation, audit, backup/restore, har route, 10 reports ka Excel/PDF.

## 9. Folder structure

```
TATA_MERAMANDALI_PROJECT/
    app.py            Flask routes, validation, dashboard
    database.py       SQLite connect/init/backup/restore/audit
    schema.sql        tables + indexes
    models.py         field specs, CRUD, dashboard aggregation, bills
    calculations.py   pure formulas (no Flask, no DB)
    exports.py        10 reports -> Excel / PDF
    demo.py           clearly-marked [DEMO] data
    config.py         paths + default project settings
    requirements.txt
    setup.ps1
    run.ps1
    README.md
    templates/        base, dashboard, list, form, planner, WC, bills, reports...
    static/           app.css, app.js, charts.js
    tests/            5 test modules
    data/             earthwork.db (git me nahi)
    exports/          generated files (git me nahi)
    backups/          .db backups (git me nahi)
    logs/             errors.log (git me nahi)
```

## 10. Assumptions (jo aapke contract se match karne chahiye)

- Rate **₹270/cum**, quantity **2–4 lakh cum**, duration **3 years** — project settings me badal sakte hain.
- Lead **6–9 km** one-way, daily **12-hour single shift**.
- Payment **10 din** ke billing cycle par; delay 30 din (configurable).
- Diesel Tata Steel supply + bill deduction, rate ₹90/L (configurable).
- Default soil density 1.8 t/cum, swell 0.25, compaction 0.90 — actual soil test se badlein.
- GST 18% aur TDS 2% default; 1% TDS bhi bill me daal sakte hain.
- Vehicle rent/EMI expense register me manually daalna hoga.

## 11. GitHub par daalna (optional)

```powershell
cd "C:\Users\Admin\Documents\Default Project\TATA_MERAMANDALI_PROJECT"
git init
git add .
git commit -m "Earthwork project management system"
# GitHub par naya EMPTY repo banayein (README/gitignore ke bina), phir:
git remote add origin https://github.com/<your-username>/<repo-name>.git
git branch -M main
git push -u origin main
```

`.gitignore` already `data/`, `backups/`, `exports/`, `logs/`, `.venv/` ko rokta hai — real
project data kabhi repo me na jaye.

## 12. Troubleshooting

| Problem | Fix |
|---|---|
| `python` not recognized | Python install karein, "Add to PATH" tick karein, PowerShell restart |
| `No module named flask` | `.\setup.ps1` dobara chalayein |
| Port 5000 busy | `app.py` ke end me port badlein, ya purana python band karein |
| Excel/PDF nahi khul raha | Report dobara download karein; `exports/` folder check karein |
| Galat number dikh raha | Project settings (density, rate) aur entry units check karein; audit log dekhein |
| Data galti se bigad gaya | Backup & restore → recent backup → `RESTORE` type karke restore |

---

**Important:** Yeh software aapke enter kiye data par kaam karta hai. Client-approved quantity,
measurement method, GST/TDS treatment aur legal payload ki final zimmedari contract aur
competent professional (CA/QS) ki hai. Software koi guarantee ya legal advice nahi deta.
