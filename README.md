# Maihar Construction — Operations Platform

One professional workspace for five projects, one email login, and a
separate Google Sheet behind every data project.

| Project | Site | Material | Type |
| --- | --- | --- | --- |
| **FLYASH** | Odisha | Flyash | Sheet + bridge |
| **MIRA MUNDLY** | Mira Mundly | Coal / transport | Sheet + bridge |
| **HOPPER 63 ANGUL** | Angul | Iron ore | Sheet + bridge |
| **KOIRA** | Koira | Iron ore | Sheet + bridge |
| **MERAMANDALI (TATA STEEL)** | Meramandali | OB / ore handling | Hybrid: browser-only pre-work estimator + live Sheet operations |

The application is **not connected to virall.in** or any other project. Business
data never leaves the project's own Google Sheet; Firebase only stores who may
use the app and how each project must calculate.

---

## What it does

- **One login, five projects.** The same UI opens every project. The four data
  projects read and write their own Sheet. MERAMANDALI is hybrid: its pre-work
  mining estimator (fleet, diesel, rent, scope, cash flow) stays browser-only,
  while live operations use the project Sheet.
- **Loading token → unloading verification.** At Meramandali the trip writer
  books a truck at the loading point and gets a queue token. The trip is counted
  only when the unloading point submits a vehicle photo and GPS location, so the
  trip counter cannot run ahead of reality.
- **Survey-based final P&L.** The TATA Steel surveyor's final CUM is entered once
  the report is approved. Only then does the app calculate revenue, costs and
  vehicle-wise / vendor-wise P&L, with Excel and Print/Save-PDF exports.
- **Admin and operator roles.** Operators capture daily entries; admins also
  edit the Truck master, resolve issues, see the audit log and project setup.
- **Configurable money rules.** Every project can put GST/TDS on the basic
  amount or after diesel/urea/other deductions, set its own hold percentage and
  hold days, and enable a per-trip driver incentive (TP).
- **No silent edits.** Deletes are soft deletes with a mandatory reason. Every
  write is idempotent by record id, and deletions are logged in the Sheet.
- **Working statements.** Vendor statements, truck/date/vendor reports, fuel
  reports and a management P&L all use the same calculation engine.
- **Free stack.** Firebase Authentication + Firestore (Spark plan) and
  Cloudflare static hosting. No paid service is required.
- **Offline demo.** `?demo=1` runs deterministic sample data in memory, with no
  Firebase login and no Sheet writes.

---

## Try it locally

Node 18 or newer, no dependencies:

```bash
npm start
```

Then open:

- Demo workspace — <http://127.0.0.1:8080/app/?demo=1>
- Real sign-in — <http://127.0.0.1:8080/shell/>

Run the test suite:

```bash
npm test
```

---

## How it is put together

```
shell/          login, access rules, project selector, Admin Console
app/            the unified workspace (all 12 screens)
shared/         calculation engine, Sheet mapping, bridge client, demo data
bridge/         PlatformBridge.gs — one Apps Script per project Sheet
docs/           setup, architecture, calculation spec, user guide
tests/          Node test suite (no external services)
projects/       legacy per-project pages (kept for reference, not the main UI)
```

Data flow:

```
browser (app/)
   │  Firebase ID token
   ├──────────────► Firestore        userRoles, accessRequests, projectSettings
   │
   └── HTTPS ────► Apps Script bridge ────► that project's Google Sheet
                       (PlatformBridge.gs)
```

The bridge verifies the Firebase token with the Web API key, checks the email
against `ALLOWED_EMAILS`, and uses the header row of each tab. Columns can be
reordered or extended without breaking the app.

---

## Roles at a glance

| Action | Operator | Admin | Superadmin |
| --- | --- | --- | --- |
| Sign in and open assigned projects | yes | yes | yes |
| Add trips, diesel, urea, payments, expenses, issues | yes | yes | yes |
| Loading token entry and unloading verification | yes | yes | yes |
| Enter the final survey CUM and open the final P&L | no | yes | yes |
| Export CSV / Excel / print statements and reports | yes | yes | yes |
| Edit Truck master | no | yes | yes |
| Resolve issues | no | yes | yes |
| Delete an entry (with reason) | no | yes | yes |
| Audit log | no | yes | yes |
| Project setup / bridge URL | no | no | yes |
| Users, access requests, all projects | no | no | yes |

Roles are stored per project in `userRoles/{email}`. Bootstrap superadmins:

- `saditya841@gmail.com`
- `pcsmining32@gmail.com`

---

## First-time setup

1. **Firebase** — Email/Password sign-in, Firestore, publish `firestore.rules`,
   add the hosting domain. See [docs/firebase-setup.md](docs/firebase-setup.md).
2. **Bridge** — one Apps Script per project Sheet. Paste
   `bridge/PlatformBridge.gs`, set the Script Properties, deploy as a Web App.
   See [docs/bridge-setup.md](docs/bridge-setup.md).
3. **Project settings** — open the workspace as a superadmin, go to
   **Admin Console → Project setup**, paste each `/exec` URL, confirm the tab
   names, and run **Initialise Sheet** once per project.
4. **Access** — approve staff requests in Admin Console → Access requests, then
   set project roles in Team & roles.
5. **Hosting** — deploy the repository to Cloudflare Pages or Workers static
   assets. `wrangler.jsonc` and `.assetsignore` are ready; tests, docs, the
   bridge source and tooling are excluded from the public bundle.

---

## Calculation rules

The unified app uses `shared/settlement.js`. Defaults per project:

| Project | GST base | TDS base | Hold | TP |
| --- | --- | --- | --- | --- |
| FLYASH | basic | basic | 30% / 15 days | off |
| MIRA MUNDLY | after deductions | basic | 30% / 15 days | off |
| HOPPER 63 ANGUL | basic | after deductions | 30% / 15 days | ₹200 / trip |
| KOIRA | basic | basic | 30% / 15 days | off |
| MERAMANDALI | survey-based final P&L | — | — | — |

All of these are defaults. A superadmin can change them in Firestore
(`projectSettings/{projectId}`) through the Admin Console, and a truck can
override GST/TDS/TP in the Master. GST can be applied on the basic amount, after
deductions, or after deductions and TDS (`after_tds`, for MIRA's original note);
TDS can be applied on the basic amount or after deductions.

MERAMANDALI does not use the tonnage settlement above. Its final P&L uses the
approved survey CUM × the contract rate (default ₹270/CUM). Verified trips
allocate that CUM and revenue by trip share; diesel, urea, vehicle rent, driver
TP, truck expenses and allocated company expenses are deducted per vehicle and
per vendor. Loaded tokens that have not been unloaded are excluded until the
unloading point verifies them.

Formulas and worked examples: [docs/calc-engine-spec.md](docs/calc-engine-spec.md).

---

## Documentation

- [Architecture and data model](docs/architecture.md)
- [Firebase setup](docs/firebase-setup.md)
- [Apps Script bridge setup](docs/bridge-setup.md)
- [Calculation specification](docs/calc-engine-spec.md)
- [User guide](docs/user-guide.md)
- [Deficiency log and remaining owner actions](docs/gap-analysis.md)

---

## Status and limits

- The complete source, security rules, bridge, tests and demo ship from this
  repository. `npm test` covers the calculation engine, Sheet mapping, bridge
  (executed in a VM with fake Google services), access rules, CSV and demo data.
- Each project's **live bridge URL still has to be deployed and pasted** by the
  Sheet owner. Until then that project opens the setup screen and writes nothing.
- The bridge has been tested against simulated Sheets. Test on a **copy** of
  each real Sheet before setting `WRITES_ENABLED=true` on the live one.
- Meramandali photo uploads need the bridge's Drive scope. The first upload
  creates a `MaiharVehiclePhotos` folder in the deploying account's Drive unless
  `PHOTO_FOLDER_ID` is set. The final P&L stays locked until a measurement row
  with `status=final` exists.
- The P&L is a management view, not a statutory statement. Statements are not
  GST tax invoices.
