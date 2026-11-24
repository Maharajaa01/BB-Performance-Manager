# BB Academy EPMS: codebase analysis

Phase 1 output. Written 2026-11-14 from the repository and from read-only queries against the live
site `bbacademy-erp.dreamtechsolution.com`. Nothing was written to any database during this analysis.

## 1. Current architecture

### The bench

| Item | Finding |
|---|---|
| Bench | `~/dreamtech-bench`, **this is the production server** (supervisor, nginx/SSL, live gunicorn + workers + scheduler) |
| Sites | `bbacademy-erp.dreamtechsolution.com` (ERP: ERPNext + HRMS + the BB apps), `bbacademy.dreamtechsolution.com` (tuition app only, no HRMS), `admin.dreamtechsolution.com` |
| Site timezone | `Asia/Kolkata`; date format `dd-mm-yyyy`; country India; one company, *Black Building Academy* |
| Mode | `developer_mode: 1`, `server_script_enabled: 1`, 9 gunicorn workers (`--preload`, so code changes need a reload), 1 background worker |
| Tests | the ERP site has no `allow_tests`, so `bench run-tests` cannot run there. bb_academy_hrms instead runs integration checks with `bench execute …tests.integration.run` inside one transaction that is rolled back (with `frappe.db.commit` patched to raise). EPMS uses the same pattern. |
| Toolchain | Node 20.20, npm 10.8, Python env in `~/dreamtech-bench/env` |

### Apps installed on the ERP site

`frappe 15.113.4`, `erpnext 15.115.0`, `hrms 15.63.3`, `bb_academy_hrms`, `bbhelp_desk`,
`bbacademy_inventory`, `frappe_whatsapp 1.0.12`, `bb_performance_manager 0.0.1`.

### bb_performance_manager today

A freshly generated app (one commit, "feat: Initialize App"). It is **already installed** on the ERP site,
and its module def *Bb Performance Manager* exists. It contains no DocTypes, API, frontend, fixtures or
scheduled jobs, and `hooks.py` holds only app metadata. Remote: `github.com/Maharajaa01/BB-Performance-Manager`.

## 2. Existing backend structure (sibling apps)

All three BB apps share one shape. **bbhelp_desk** is the newest and most complete, so EPMS follows it:

| Concern | bbhelp_desk convention |
|---|---|
| Layout | `api/` (thin whitelisted endpoints) → `services/` (business logic) → DocType controllers (invariants only) |
| Constants | `constants.py`: role names, status classes, allowed transitions |
| Permissions | `permissions.py`: `get_context(user)` memoised on `frappe.local`; every rule exists as SQL (`permission_query_conditions`) **and** Python (`has_permission`), and tests check that the two agree. Child tables register their own query conditions. |
| Setup | `setup/install.py`: `after_install` + `after_migrate` create roles and fill **unset** settings only, so admin changes survive migrations |
| Notifications | `services/notify.py`: Frappe `Notification Log` (`type="Alert"`, no email; the site has no mail server) plus a dedup DocType keyed by `dedup_key`; the actor is never notified of their own action. Push goes through OneSignal when configured. |
| HTTP | `http.py` `after_request`: `Cache-Control: private, no-store` on the app's API and pages |
| Scheduler | `scheduler_events` in hooks (`daily`, `cron */5`) |
| Patches | `patches/v0_1/*` for data moves |
| Tests | `FrappeTestCase` with throwaway users (`*@bbhd.test`), `as_user()` helper, permission matrix tests |

**bb_academy_hrms** adds: attendance from GPS/face check-ins (`api/attendance.py`), manager scope from the
Employee `reports_to` tree (`utils/permissions.py`), desk workspaces and number cards, and rolled-back integration tests.
**bbacademy_inventory** hooks `doc_events` on ERPNext Stock documents and runs hourly/daily jobs.

## 3. Existing frontend structure

Each app ships its own Vue 3 PWA, built into the app's `public/` folder and served by a Frappe `www` page:

| App | Route | Service worker | Stack |
|---|---|---|---|
| bb_academy_hrms | `/bbhr` | `/bbhr_sw.js` | Vue 3, TS, Vite, Tailwind, Pinia, Vue Router, lucide, @vueuse/motion |
| bbhelp_desk | `/bbhelp` | `/bbhelp_sw.js` | Vue 3.5, TS 5.7, Vite 6, Tailwind 3.4, Pinia 2.3, Vue Router 4.5, lucide-vue-next, Inter |
| bbacademy_inventory | `/inventory` | — | Vue 3, Vite (JS) |

The build pipeline (bbhelp_desk):

1. `frontend/` holds the Vite project; `vite.config.ts` sets `base: /assets/<app>/<route>/` and `outDir: ../<app>/public/<route>`.
2. `scripts/make-page.mjs` runs after `vite build`. It writes `www/<route>.html` (the built index with
   `window.csrf_token = "{{ csrf_token }}"` injected as Jinja), stamps `www/<route>_sw.js` from
   `sw-template.js` with a cache version and the precache list, and cache-busts the manifest and icons.
3. `www/<route>.py` sets `no_cache`, issues the CSRF token and tells the app whether the visitor is a guest.
4. `hooks.website_route_rules` maps `/<route>/<path:app_path>` to the page so client-side routes deep-link.
5. Built assets are committed to git (production does not need Node to deploy).

Frontend patterns worth reusing: `api/client.ts` (typed `call()` wrapper, Frappe `_server_messages`
parsing, session-expiry redirect, CSRF, XHR upload with progress), a `stores/session.ts` boot store,
`lib/pwa.ts` (update waits for the user, install prompt), a service worker that **never caches API or
file responses**, `ToastHost`, `ConfirmHost`, `SkeletonBlock`, `EmptyState`, `BottomSheet`,
`SegmentedControl` and an `AppShell` with a desktop sidebar plus a mobile tab bar.

## 4. Authentication mechanism

All apps use **standard Frappe session login** (`/api/method/login`) on the same site. Users, passwords
and cookies are therefore shared: one sign-in works in `/app`, `/bbhr`, `/bbhelp` and `/inventory`.
Each PWA shows its own login screen but posts to the same endpoint, and two-factor users are told to use the
ERP login page. EPMS will do the same and add **no** new authentication.

## 5. Employee data structure (live site, verified)

| Field | Use in EPMS |
|---|---|
| `Employee.name` (`HR-EMP-#####`) | primary key, shown as Employee ID |
| `employee_name`, `image` | name and profile photo (26 of 40 active staff have a photo, so a fallback avatar is required) |
| `user_id` | Employee → User mapping; all 40 active employees have one |
| `status` (`Active`/`Left`/…), `date_of_joining`, `relieving_date` | ranking eligibility per period |
| `department`, `designation`, `company` | filters and grouping |
| `reports_to`, `lft`, `rgt` | hierarchy (nested set); 39 of 40 active employees have a manager |
| `default_shift`, `holiday_list` | attendance rules |

Org shape (40 active): Managing Director → Senior Manager, Manager → incharges, TL and teachers.
Departments: PERMANENT STAFF (13), **INTERNSHIP (14)**, HIGHER POSTING STAFF (4), POSTING STAFF (4),
IT Team, Operations, MORNING STAFF (1 each), 2 without a department. 63 employee records exist in all.

### Roles in use

| Role | Holders | Source |
|---|---|---|
| Employee | 40 | HRMS |
| Helpdesk Staff / Senior Manager / MD | 38 / 2 / 1 | bbhelp_desk |
| HR Manager, HR User, System Manager | 2 each | Frappe/HRMS |

**Decision (client, 2026-11-14):** EPMS reuses the helpdesk management roles (*Helpdesk Manager*,
*Helpdesk Senior Manager*, *Helpdesk MD*). An employee is anyone whose user is linked to an Active
Employee. Role names live in one constants module, so switching to dedicated roles later is a one-line change.

## 6. Attendance implementation (live site, verified)

| Item | Finding |
|---|---|
| DocType | HRMS **Attendance** (submittable). Status options: Present, Absent, On Leave, Half Day, Work From Home. Fields: `employee`, `attendance_date`, `status`, `shift`, `in_time`, `out_time`, `working_hours`, `late_entry`, `early_exit`, `leave_type`, `half_day_status`, `docstatus` |
| Who creates it | **bb_academy_hrms**: the employee's first GPS/face check-in (`Employee Checkin`, `bbhr_*` fields) creates and submits a *Present* Attendance, and each OUT updates `in_time`/`out_time`/`working_hours` via `db.set_value` (no `on_update`). HR can also mark attendance in desk. |
| Late/early flags | `late_entry` and `early_exit` are **never set** (0 across all records). All 22 Shift Types have `enable_auto_attendance = 0` and 15-minute grace periods; most are split shifts (e.g. 05:45–09:00 and 16:30–21:45) |
| Late calculation today | `bb_academy_hrms.api.attendance.shift_info()` and `late_minutes()` compare the first IN with the HRMS shift start (`get_employee_shift`) minus grace |
| Volume | 48 attendance records (2026-08-01 to 2026-11-06), 93 check-ins, 33 shift assignments, 4 holiday lists |

Consequences for EPMS: late arrival and early departure must be derived from **Employee Checkin + shift**
(reusing HRMS `get_employee_shift`), not from the Attendance flags. "Missing attendance" means a working
day (not a holiday on the employee's holiday list, no leave) with no submitted Attendance. Because BB HR
edits Attendance with `db.set_value` (no document events), EPMS must **reconcile on a schedule**, not
rely on `doc_events`. Cancelled Attendance (`docstatus = 2`) must withdraw the mistakes generated from it.

## 7. Integration possibilities

* **Employee photos and hierarchy**: read directly from `Employee`.
* **Notifications**: Frappe `Notification Log` shows in the desk bell and can feed an in-app inbox, as bbhelp_desk does. OneSignal push is configured for bbhelp_desk, and EPMS can reuse the same OneSignal app later.
* **Shift and holiday logic**: HRMS `get_employee_shift` and `frappe.utils` holiday helpers.
* **WhatsApp** (`frappe_whatsapp`): possible later channel for acknowledgement reminders; out of scope for now.
* **Desk**: managers already have desk access (helpdesk roles have `desk_access = 1`), so masters (categories, questions, worklists, settings) can be managed in `/app` from day one while the PWA covers daily use.

## 8. Conflicts and limitations

1. **No test site.** Production is the only site with HRMS. **Decision (client):** this app's schema is
   synced to production phase by phase, and behaviour is verified with rolled-back integration checks.
   The sync runs only this app's schema (not a full `bench migrate`, which would re-run every app's hooks).
2. **Code reload.** gunicorn runs with `--preload`, so the new API is live only after a graceful reload.
   `bench execute` runs fresh code, so tests do not need a reload.
3. **Scheduler safety.** Once hooks are cached, the live scheduler would start running new jobs. All EPMS
   automation therefore sits behind *Performance Management Settings → Enable automation*, which is **off**
   by default until each job is verified.
4. **Role coupling.** Reusing helpdesk roles means helpdesk role changes also change EPMS access.
5. **Late/early flags are unused** (see §6).
6. **Zero-mistake ties.** With "fewest points wins", many staff will tie at 0 every month. The tie-break chain must be configurable, and the client must choose it.
7. **Interns** are 35% of active staff. Whether they compete in KPI or Star Performer is a policy question, so eligibility supports excluding departments.
8. **No outgoing mail server**: notifications are in-app (and push), not email.

## 9. Recommended architecture

```
bb_performance_manager/
  constants.py            role names (reused helpdesk roles), statuses, transitions
  utils.py                settings access, employee_for_user, period/date helpers (site timezone)
  permissions.py          get_context(); SQL + Python mirrors per DocType; employee scope
  http.py                 no-store headers for /performance and the API
  setup/install.py        sync() (this app's schema only), roles check, default masters and settings
  services/
    notify.py             deduplicated in-app notifications (+ push later)
    mistakes.py           record, acknowledge, dispute, resolve, auto-acknowledge
    periods.py            month/week boundaries from settings
    ranking.py            the single performance calculation engine (SQL aggregation, no N+1)
    escalation.py         threshold checks, meeting generation (idempotent keys)
    worklists.py          period generation, submission, verification, missed detection
    attendance.py         rule evaluation and reconciliation against HRMS
    exams.py              allocation, attempt lifecycle, server-side timers, grading
    question_import.py    Excel template, validation, preview, all-or-nothing import
    referrals.py
    automation.py         one scheduler entry point, each step isolated and logged
  api/                    thin whitelisted endpoints; every call checks scope server-side
  bb_performance_manager/doctype/…
  www/performance.html|py, performance_sw.js|py
  public/performance/     built PWA
  tests/integration.py    rolled-back checks on the real site
frontend/                 Vue 3 + TS + Vite + Tailwind + Pinia (same stack as bbhelp_desk)
```

Principles:

* **One engine.** Every total, rank and winner comes from `services/ranking.py`; the PWA only displays them.
* **Idempotency by unique keys.** Every generated record (auto mistake, meeting, worklist entry, ranking snapshot) carries a deterministic key with a unique index, so re-running a job can never duplicate.
* **Configuration, not code.** Thresholds, deadlines, week days, points, ranking statuses and tie-breakers come from Settings or masters.
* **History is immutable.** Closed periods are snapshotted; changing points or settings later does not rewrite past winners.
* **Server-side authority.** The client never computes scores, timers or authorisation.

## 10. Proposed development phases

See `docs/IMPLEMENTATION_PLAN.md`. In summary: (1) analysis; (2) settings, roles, permissions, employee
integration; (3) mistakes, acknowledgement, disputes, auto-acknowledge; (4) ranking engine, KPI,
Star Performer, history; (5) escalation meetings; (6) worklists; (7) attendance mistakes; (8) GK
examinations; (9) referrals; (10) PWA and dashboards; (11) hardening and deployment.
