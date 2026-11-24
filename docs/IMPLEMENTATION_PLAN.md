# BB Academy EPMS: implementation plan

Companion to `CODEBASE_ANALYSIS.md`. Status markers: ✅ done and verified · 🔶 in progress · ⬜ not started.

## Roadmap

| Phase | Scope | Depends on | Status |
|---|---|---|---|
| 1 | Codebase analysis, this plan | — | ✅ |
| 2 | Settings, roles, permissions core, employee integration, install/sync | 1 | ✅ |
| 3 | Mistake categories, masters, employee mistakes, acknowledgement, disputes, auto-acknowledge, notifications | 2 | ✅ backend (UI in phase 10) |
| 4 | Ranking engine, monthly KPI, weekly Star Performer, period snapshots, winner history | 3 | ✅ backend (UI in phase 10) |
| 5 | Escalation thresholds and meetings | 3, 4 (period helpers) | ✅ backend (UI in phase 10) |
| 6 | Worklists: masters, generation, submission, verification, missed-task mistakes | 3 | ✅ backend (UI in phase 10) |
| 7 | Attendance mistakes from HRMS (rules, reconciliation) | 3 | ✅ backend (settings UI in desk) |
| 8 | GK examinations: questions, Excel import, papers, allocation, exam, results | 2 | ✅ backend (UI in phase 10) |
| 9 | Employee referrals | 2 | ✅ backend (UI in phase 10) |
| 10 | PWA: shell, employee and management dashboards, leaderboard, all module screens | 3–9 APIs | ✅ built; visual check on fixtures |
| 11 | Hardening: permission matrix, load test on generated data, deployment guide | all | ⬜ |

Every phase ends with: an app-only schema sync on the ERP site, the rolled-back integration checks,
ruff, and an update to the progress log at the end of this file.

## Business rules (decided or proposed)

Rules marked **confirm** are reasonable defaults that the client should approve. Every one is a setting.

### Mistakes and acknowledgement

* Default points come from the Mistake Master (default 1) and are copied onto the mistake when it is recorded. Later master changes never alter recorded mistakes.
* Only management may override points, and an override requires a reason. The original default is kept on the record.
* **Duplicate submissions:** the client sends a `request_id` (unique index), so a retried request returns the original record. In addition, the same recorder cannot record the same mistake against the same employee on the same date within 2 minutes.
* **Acknowledgement deadline (confirm):** the deadline is the first midnight (00:00, site timezone) after *recorded time + acknowledgement period*. The period defaults to 24 hours. For example, a mistake recorded Monday 15:00 has a deadline of Wednesday 00:00.
* The hourly job sets `Pending` mistakes past their deadline to `Auto-Acknowledged`. A mistake that is already disputed is never touched. Auto-acknowledgement is stored as a distinct status with its own timestamp, not as "Agreed".
* A dispute requires a reason and notifies the employee's management. Management resolves it as **Upheld** (points stand), **Points Reduced** (new points, reason required) or **Withdrawn** (no longer counts).
* Every change is tracked (`track_changes`), and state moves are only allowed along a defined transition graph.

### Which mistakes count toward rankings (confirm)

| Mistake state | Counts? |
|---|---|
| Pending acknowledgement, Agreed, Auto-Acknowledged | yes |
| Disputed, not yet resolved | yes by default (setting *Count disputed mistakes until resolved*), so disputing everything cannot be used to win |
| Resolved: Upheld / Points Reduced | yes, with the final points |
| Resolved: Withdrawn, or record Cancelled | never |

### Ranking (KPI monthly, Star Performer weekly)

* Order: lowest total points, then fewest mistakes, then the configured tie-break chain. The default chain ends in a **shared rank** (1, 1, 3 competition ranking). Every employee sharing rank 1 is a winner.
* **Zero-mistake ties (confirm):** many staff will finish a month on 0 points. The settings offer further tie-breakers (higher GK exam average in the period, more worklists submitted on time) once those modules exist. The client should pick the chain.
* Eligibility: the employee belongs to the company, joined on or before the period end, was not relieved before the period start, and is not in an excluded department. **Confirm** whether INTERNSHIP is excluded. An optional minimum number of days employed in the period guards against someone who joins on the 28th winning by default.
* Month = calendar month in the site timezone. Week = the configured start and end weekday, Monday–Saturday by default; Sunday falls outside every weekly window.
* Closed periods are **snapshotted** (Performance Ranking rows: every eligible employee's rank, points and mistakes). History, win counts and "previous ranks" come from snapshots, so changing settings never rewrites the past. The current period is always computed live.

### Escalation (confirm window)

* Thresholds are 3 (Manager), 5 (Senior Manager) and 10 (Managing Director), with the counting window set in settings: calendar month by default, matching KPI. Each level creates at most one meeting per employee per window (unique key `employee:level:window`). Reaching 10 directly creates all three levels.

### Worklists

* Daily entries are due at the configured daily time (default 23:59). Weekly entries are due on the configured weekday (default Saturday). Monthly entries are due on the configured day, clamped to the month's last day (default: last day).
* **Submitted on time = completed for missed-task purposes**, even if verification is still pending. A *Rejected / Rework Required* entry gets a rework deadline. Missing that deadline counts as missed.
* One missed-task mistake per employee/worklist/period (unique key), linked back to the entry, using the worklist's associated Mistake Master. No mistake is created before the deadline passes.
* Verifiers are any management role. Nobody may verify their own entry.

### Attendance

* Conditions (Absent, Late Arrival, Early Departure, Missing Attendance, Half Day) are rows in settings. Each row has enabled, grace minutes and a Mistake Master. **All are disabled by default**: the client turns on what matches their policy.
* Late and early are computed from Employee Checkin vs HRMS shift (see analysis §6), because Attendance flags are unused on this site.
* The generated mistake links to the source Attendance (or employee+date for missing attendance) with a unique key. A nightly reconciliation withdraws mistakes whose source no longer meets the condition (corrected or cancelled attendance) and records why.

## DocTypes

Module *Bb Performance Manager*. All `track_changes = 1` unless noted. Employees get **no desk
permissions** on transactional DocTypes: they work through the API, which applies record-level scope.

| DocType | Kind | Key fields / constraints |
|---|---|---|
| Performance Management Settings | Single | mistake, ack, KPI, week, escalation, worklist, attendance, exam settings; `enable_automation` master switch (off by default) |
| Performance Excluded Department | child (Table MultiSelect) | department |
| Attendance Mistake Rule | child of Settings | condition, enabled, grace_minutes, mistake |
| Mistake Category | master, named by `category_name` | description, enabled, default_points, applies_to_escalation |
| Mistake Master | master, named by `mistake_name` | category, description, default_points (1), is_active, is_auto_generated, source_type (Manual/Worklist/Attendance) |
| Employee Mistake | transaction, `MIS-.YY.-.#####` | employee (+name, image, department, designation fetched), category, mistake, points, default_points, points_overridden, override_reason, mistake_date, mistake_time, description, recorded_by, acknowledgement_status, acknowledgement_deadline, acknowledged_on, employee_comments, dispute_reason, disputed_on, resolution_status, resolved_by, resolved_on, resolution_remarks, record_status (Active/Cancelled), source_type, source_doctype, source_name, request_id (unique), auto_key (unique); indexes on (employee, mistake_date) |
| EPMS Notification | log | dedup_key (unique), recipient, event, reference |
| Performance Ranking | snapshot | period_type, period_start, period_end, employee, rank, points, mistakes, is_winner; unique (period_type, period_start, employee) |
| Employee Meeting | transaction | employee, escalation_level, window_start, mistake_count, total_points, responsible_role, responsible_user, required_by, status, meeting_date, remarks, employee_acknowledged, commitment, verified_by, verified_on; unique key |
| Worklist Category | master | |
| Worklist Master (+ Worklist Master Designation child) | master | frequency, dates, verification_required, mistake |
| Employee Worklist Entry | transaction | worklist, employee, period_start, due_on, status, remarks, attachment, submitted_on, verification fields; unique (worklist, employee, period_start) |
| GK Question Category, GK Question | masters | single-choice MCQ now; `question_type` keeps it extensible |
| GK Question Paper (+ GK Question Paper Item) | master | per-question marks and seconds |
| GK Test Allocation (+ GK Test Answer) | per employee | schedule window, duration, passing marks, randomise, status, started_on, submitted_on, score; answers hold the per-question server timestamps |
| Employee Referral | transaction | candidate fields, resume (private file), referred_by, status |

## API (whitelisted, `bb_performance_manager.api.*`)

`session.get_boot` · `mistakes.{options, record, list_mine, list_team, get, acknowledge, dispute, resolve, cancel, disputes}` ·
`ranking.{leaderboard, employee_history, winners}` · `meetings.{list, update, acknowledge, verify}` ·
`worklists.{mine, submit, verify_queue, verify}` · `exams.{my_tests, start, answer, submit, result, allocate, import_preview, import_commit, template}` ·
`referrals.{submit, mine, list, update_status}` · `dashboard.{employee, management}` · `notifications.{inbox, mark_read}`.
Every endpoint resolves the caller with `permissions.get_context()`, and never trusts an employee or user id from the client without a scope check.

## Frontend (Phase 10)

`/performance` PWA (service worker `/performance_sw.js`), same stack and build pipeline as bbhelp_desk.
Screens: Home (employee or management dashboard by role), Leaderboard (KPI), Star Performer,
My mistakes (acknowledge/dispute), Record mistake, Disputes, Meetings, Worklists (mine / verify),
Exams (list / take / result), Question bank and import, Referrals, Profile with win history.

### Visual direction

The academy is *Black Building*, and the leaderboard is the showpiece. The concept is architectural:

* **Podium as buildings.** The top three stand as three charcoal towers (2nd, 1st, 3rd). A tower's height comes from its rank, so a shared first place stands equally tall. On load the towers rise and the rank-1 windows light in brass. This is the single orchestrated motion moment; everything else stays still or responds to touch only. (An early idea, "each lit window is a clean day", was dropped: no API provides per-day data, so it would have been decoration posing as information.)
* **Palette:** concrete `#E9ECE8` (page), facade `#262A30` (towers, primary text), window brass `#C08A2E` (winners only), action blue `#1F5BD8` (shared with the sibling apps for buttons and links), penalty red `#B83A2E` (mistakes, disputes), clean green `#2E7A57` (zero-mistake states).
* **Type:** Archivo as a single variable family. The expanded width carries ranks and point totals as architectural lettering; the normal width carries body text and tables. Tabular figures throughout.
* **Ranking rule always visible:** a plain sentence under the podium ("Fewest penalty points wins. Ties go to fewer mistakes, then share the rank.").
* Mobile-first, with list-to-card tables, 44 px touch targets, `prefers-reduced-motion` honoured (towers appear without rising), visible focus rings.

## Testing strategy

* `tests/integration.py`: run with `bench --site <site> execute bb_performance_manager.tests.integration.run`. Everything happens in one transaction that is rolled back, and `frappe.db.commit` is patched to raise. Throwaway users and employees are created per role (`*@epms.test`).
* Pure logic (period boundaries, deadlines, ranking order, Excel validation) is in plain functions with unit checks that need no database writes.
* Every phase adds its checks to the brief's test list (§22); security checks call the API as each role.
* Frontend: vitest for formatting, timer and state logic; `vue-tsc` type checks; manual mobile pass.

## Progress log

_Updated at the end of every phase._

### 2026-11-14: Phases 1–3

**Phase 1.** `docs/CODEBASE_ANALYSIS.md` and this plan. Read-only queries against the ERP site.

**Phase 2: core.** Files:

* `constants.py`: reused helpdesk role names, statuses, acknowledgement transitions, default categories.
* `utils.py`: settings access, `employee_for_user`, user/employee lookups.
* `permissions.py`: `get_context`, manager scope (all employees, or the Reports To subtree when *Managers can act on every employee* is off), API guards, and the SQL/Python mirrors for Employee Mistake.
* `setup/install.py`: `sync()` (this app's schema only), role check, never-saved-only defaults, default categories, composite index.
* DocTypes: Performance Management Settings, Performance Excluded Department, EPMS Notification.
* `hooks.py`: install/migrate hooks, permission hooks, and one `*/15` cron entry (`services/automation.run`), which does nothing while *Enable scheduled automation* is off. It **is off on the live site**.

**Phase 3: mistakes (backend).** Files:

* DocTypes Mistake Category, Mistake Master and Employee Mistake (`track_changes`; unique `request_id` and `auto_key`; index on employee + date). The controller guards points, deadline and immutable fields.
* `services/mistakes.py`: record (request-id replay plus a duplicate window under a row lock), acknowledge, dispute, resolve (Upheld / Points Reduced / Withdrawn), cancel, automatic record/withdraw for later phases, and auto-acknowledge.
* `services/notify.py`: deduplicated Notification Log alerts.
* `services/automation.py`: the guarded scheduler runner.
* API: `api/mistakes.py` (options, record, get, mine, team, disputes, acknowledge, dispute, resolve, cancel), `api/session.py` (boot), `api/notifications.py`.

**Database changes (ERP site):** new tables for the six DocTypes above, the Settings defaults, six default
Mistake Categories (no Mistake Masters, which the client creates), and index `epms_employee_date`. No
existing table or record of another app was changed.

**Verified:** `bench --site bbacademy-erp.dreamtechsolution.com execute bb_performance_manager.tests.integration.run`
**13/13 passed** (rolled back; afterwards 0 test users, employees, mistakes or notifications remain). The checks cover install
defaults, deadline boundaries (day, month, year), default points and the master-change snapshot, point overrides,
request-id replay and the duplicate window, recording permissions (employee, user without employee, self, future date,
scoped manager), agree/dispute with notifications, the three resolutions with audit versions, desk bypass
prevention, cancellation, auto-acknowledgement (dispute untouched, idempotent, setting off), SQL/Python permission
agreement for four roles × both scope settings, and API views.

**Not yet live for users:** gunicorn runs with `--preload`, so the new API endpoints answer only after a
graceful reload (`sudo supervisorctl signal HUP dreamtech-bench-frappe-web`). There is no UI until phase 10,
but managers can already create Mistake Masters in desk (`/app/mistake-master`).

**Open questions for the client** (answered 2026-11-14: *use the defaults*):
1. Ranking ties at zero points. Which tie-breakers (fewer mistakes → GK average → worklists on time), or shared winners?
2. Do INTERNSHIP staff (14 of 40) compete in KPI and Star Performer?
3. Escalation window: mistakes per calendar month (default), per week, or all time?
4. Acknowledgement deadline: is "first midnight after recorded time + 24 h" the intended rule?
5. Do disputed-but-unresolved mistakes count in rankings (default yes)?

### 2026-11-14: Phase 4 (rankings)

**Files.**
* `services/periods.py`: pure month/week windows. Weeks run from the configured start day to the end day, and a gap day (Sunday by default) shows the week just ended.
* `services/ranking.py`: the single engine. Counted-mistake SQL (shared with escalation later), eligibility, the tie-breaker registry, competition ranking, live/provisional/final status, `finalize`, `finalize_due`, win counts, winner history and employee history.
* `api/ranking.py`: `leaderboard`, `winners`, `employee_history`, `years`.
* DocType **Performance Ranking** (one saved row per employee per closed period; unique `ranking_key`, index on period type + start).
* Settings: *Results become final after (days)* (3), *Employees see* (top three + own rank), and *Rankings start on* (set to the first sync date, 2026-11-14).
* Automation step "Finalize KPI and Star Performer results".

**Rules added in this phase.**
* A finished period stays **Provisional** for 3 days so open acknowledgements and disputes can settle. It is then saved and never changes, even if points, masters or settings change later.
* Periods ending before *Rankings start on* are never ranked. Without this, the first automation run would have crowned every zero-mistake employee as the winner of months when nothing was being recorded. Saved history always stays visible, even if that date is moved later.
* Tie-breakers for GK average and worklists on time register from their modules (phases 6 and 8). Until then they have no effect, and ties share the rank.
* The podium is the first three ranked rows. `winners_count` tells the UI how many share first place.

**Database changes:** table *Performance Ranking* (empty), index `epms_period`, the new Settings values. No rankings are saved until automation is switched on.

**Verified:** 18/18 integration checks passed (rolled back, no leftovers). The new checks cover:
* Period boundaries: leap February, Sunday gap, year-crossing week, custom and wrap-around weeks, days employed.
* Ranking order: lowest points wins, fewer mistakes breaks ties, shared rank without tie-breakers, zero-mistake staff included, cancelled, withdrawn and reduced mistakes, the disputed setting.
* Eligibility: joined late, left before, left during, excluded department, minimum days.
* Saving: provisional to final, save-once, history immutable after later changes, monthly and weekly kept apart, win counts and winner list, the start-date rule.
* API visibility per role, search, month navigation, feature switches.

The live engine ranked 40 employees in under 0.5 s (cold).

### 2026-11-14: Phase 5 (escalation meetings)

**Files.**
* DocType **Employee Meeting** (`MTG-.YY.-.#####`, `track_changes`, unique `escalation_key`). Desk is read-only; the controller refuses any change that does not come from the service.
* `constants.py` (`Meeting`, `MEETING_TRANSITIONS`).
* `services/escalation.py`: windows, counts, reconcile/sweep, reminders, update/acknowledge/verify.
* `api/meetings.py`: `team`, `mine`, `get`, `update`, `acknowledge`, `verify`.
* Permission hooks for Employee Meeting.
* The mistake service re-checks thresholds after record, cancel, resolve and automatic withdraw.
* Automation steps "Check meeting thresholds" and "Remind about meetings".

**Rules.**
* **What counts:** the same mistakes as the rankings, only in categories with *Counts toward meeting thresholds* on, per calendar month by default.
* **One meeting per level:** each employee gets at most one meeting per level per window (`employee:level:window start`). Reaching 10 at once creates all three levels.
* **Falling below a threshold:** if the count falls below a threshold before the meeting is held, the meeting becomes *Not Required* with the reason. If the count reaches it again, the same meeting reopens. Held meetings are never closed.
* **Who handles a meeting:** management at the meeting's level or above who may act on the employee, never on themselves. A Manager sees Senior and MD meetings of their team but cannot change them.
* **Recording a held meeting:** *Completed* needs the date it was held (not in the future) and remarks.
* **Employee acknowledgement:** the employee acknowledges with a commitment, which is required, after the meeting is held.
* **Verification:** done by someone other than the person who held the meeting. At MD level the MD may verify their own meeting, since nobody is above them. *Not Verified* sends the meeting back to *Follow-up Required*; re-holding it clears the old verdict. A *Verified* meeting is final.
* **Reminders:** from the due date, every *Remind the responsible person every (days)* (1). Overdue meetings are reminded, with at most one reminder per meeting per day; 0 switches reminders off.

**Database changes:** table *Employee Meeting* (empty). No other changes.

**Verified:** 21/21 integration checks passed (rolled back, no leftovers). The new checks cover:
* Thresholds: 2/3/5/10, recount idempotency, who is notified per level, a jump to all levels after lowering thresholds, backdated mistakes counted in the previous window, non-escalating categories ignored, close and reopen on count changes, the all-time window.
* Workflow: role/level authority, scheduling and completion rules, employee acknowledgement, verification by another person, the Not Verified loop, MD self-verification, desk edits blocked.
* Reminders and views: overdue reminders sent once per day, reminders off, list filters (overdue, responsible = me, level), detail with the underlying mistakes, employee isolation.

### 2026-11-14: Phase 6 (worklists)

**Files.**
* DocTypes **Worklist Category**, **Worklist Master** (+ child **Worklist Master Designation** — assigned to every Active employee holding a listed designation; desk form script defaults *Needs verification* from Settings and limits pickers) and **Employee Worklist Entry** (`WLE-.YY.-.######`, unique `entry_key`, `track_changes`; changes only via the service).
* `services/worklists.py`: periods/deadlines, generation, submit, private evidence, verify, missed/excused, reminders, the "More worklists on time" tie-breaker.
* `api/worklists.py`: `mine`, `get`, `submit`, `upload_evidence`, `verify_queue`, `verify`, `team`.
* Permission hooks for the entry, which also govern its private evidence files.
* Automation step "Worklists: generate, close missed, remind".
* Default mistake type **Missed worklist** (Worklist Mistakes, 1 point, Worklist source).

**Rules.**
* **Deadlines:** daily tasks are due at 23:59 and are not generated on the employee's holidays (their holiday list, else the company default). Weekly tasks are due on Saturday (the week ending that day). Monthly tasks are due on day 31, clamped to the month's end.
* **On time:** submitting before the deadline completes the task for missed-task purposes, even while verification is pending. Late submission is refused. Without verification a submission is *Completed* at once.
* **Verification:** any one manager, senior manager or MD who may act on the employee, never the employee themselves. *Rejected* and *Rework Required* send the task back with a deadline of today + *Days allowed to resubmit* (1) at the daily time.
* **Missed:** when the deadline passes without a valid submission, the entry becomes *Missed* with exactly one Worklist mistake (`worklist:<entry>`), dated on the due day and linked both ways. A daily task on a day of approved leave becomes *Excused*, with no mistake. With the setting off, or no usable mistake type (logged), the entry is *Missed* without a mistake.
* **Evidence:** JPG/PNG/WebP/PDF up to 5 MB, private, readable only by the employee and their management.
* **Reminders:** sent up to 2 hours before a deadline, once per deadline.
* **No back-fill:** entries are generated for the current day/week/month only, so switching automation on never creates a burst of old misses.

**Database changes:** tables for the four DocTypes (empty), indexes `epms_status_due` and `epms_employee_due`, and the *Missed worklist* mistake type.

**Verified:** 26/26 integration checks passed (rolled back; no rows or evidence files left behind). The new checks cover:
* Periods: week to Saturday, Sunday rollover, Feb 28/29 clamping, 30-day months, a configurable weekday.
* Generation: idempotent, one worklist to many employees and many worklists to one, inactive/future masters skipped, holidays skipped.
* Submit/verify: own-only, rework loop with notification, any one verifier, no self-verification.
* Evidence: required, type checks, wrong-entry attachment refused, file access for owner and management but not colleagues.
* Missed: mistake linked and keyed once, excused on leave, on-time-but-unverified never missed, missed resubmission, setting off.
* Views: queue excludes own work, reminders once, tie-breaker ordering.

### 2026-11-14: Phase 7 (attendance mistakes)

**Files.**
* Child DocType **Attendance Mistake Rule** (condition, enabled, use own grace, grace minutes, mistake type, applies from); Settings fields *Rules* and *Re-check the last (days)* (7). The Settings controller validates one rule per condition, Attendance mistake types only, and sets *Applies from* when a rule is switched on.
* `services/attendance.py`: rules, per-day evaluation, reconcile `run`.
* Default mistake types *Absent without leave*, *Late arrival*, *Early departure*, *Attendance not marked*, *Half day* (Attendance Mistakes, 1 point) and one **disabled** rule per condition.
* Automation step "Attendance mistakes: create and reconcile".

**Rules.**
* **Sources:** submitted HRMS Attendance (Absent, Half Day; no record = Missing) and Employee Checkin against the HRMS shift (assignment or default shift) for Late Arrival / Early Departure. The unused `late_entry` / `early_exit` flags are ignored.
* **Grace:** the Shift Type's grace (15 minutes on every shift here), or the rule's own minutes when *Use own grace* is on. HRMS's shift lookup omits grace, so it is read from Shift Type.
* **Days never judged:** a day before it ends, a day before the rule was switched on, holidays (holiday list), approved Leave Application days, On Leave / Work From Home. An employee with no shift, no IN or no final OUT is not judged for late/early.
* **Idempotency:** one mistake per employee/day/condition (`attendance:<employee>:<date>:<condition>`), linked to the Attendance (or the Employee for Missing).
* **Reconciliation:** each run re-evaluates the last 7 days. A corrected, cancelled or later-marked day withdraws the mistake with the reason. A cancelled-and-amended day still in breach re-links to the new record. Switching a rule off never withdraws what it recorded.
* **Known limit:** a mistake withdrawn by reconciliation is not re-created if the same breach later reappears for that day (its key is used); HR can record it manually.

**Database changes:** one child table, five Attendance mistake types, five disabled rules. **No attendance rule is active.** HR enables the ones matching policy in *Performance Management Settings → Attendance mistakes*.

**Found and fixed while testing:**
* HRMS `get_employee_shift` returns a shift without grace fields (grace read as 0).
* An empty Int field cannot mean "use the shift's grace" (it stores 0), so the explicit *Use own grace* switch replaced it.

### 2026-11-14: Phase 8 (GK examinations)

**Files.**
* DocTypes **GK Question Category**, **GK Question** (single choice; `question_type` keeps it extensible; duplicate key ignores case, spacing and trailing punctuation), **GK Question Paper** (+ **GK Question Paper Item**: per-question marks and seconds; totals computed), **GK Test Allocation** (per employee, `GKT-.YY.-.#####`, unique `allocation_key`) (+ **GK Test Answer**).
* `services/exams.py`: allocation, attempt, grading, results, scheduler, GK-average tie-breaker.
* `services/question_import.py`: template, validation, preview, all-or-nothing commit, error report.
* `api/exams.py`: `my_tests`, `start`, `state`, `open_question`, `answer`, `submit`, `result`, `papers`, `allocate`, `allocations`, `cancel`, `template`, `import_preview`, `import_commit`, `import_error_report`.
* Permission hooks: management reads allocations of employees it manages; employees have **no** desk access to attempts, only the API.
* Automation step "GK tests: auto-submit, missed, reminders".

**Integrity rules.**
* **Answers hidden:** correct answers and explanations are never returned before submission (checked by serialising every employee payload).
* **Frozen attempt:** starting an attempt copies question text, options, answer, marks and time limit into it.
* **Server timing:** the deadline is min(start + duration, window close). Each question's clock starts when first opened, and an answer after its limit is refused (3 s network grace).
* **Time-up:** any request after the deadline submits the attempt and returns `time_up` normally. An error would roll the grading back; found and fixed during the build. The scheduler also submits expired attempts and marks unstarted closed tests *Missed*.
* **Time per question:** the first non-zero of the allocation's value, the paper row, the question, and Settings (60 s).
* **Marks:** no negative marking. Pass = marks obtained ≥ passing marks.
* **Results:** visible per Settings (*Right after submitting* / *After the test window closes* / *Not shown*); management always sees them. The answer review shows when *Show correct answers* is on.
* **Allocation:** bulk to many employees in one batch. It skips (with reasons) oneself, out-of-scope, inactive, and employees with the same paper already open. It validates the window, duration ≤ window, and passing ≤ total, and notifies employees, with a reminder within 24 h of opening.
* **Excel import:** validation reports every problem with its Excel row and column (missing columns, required fields, type, category, difficulty, answer letter, duplicate options, marks, time, duplicates in the file and against the bank). It imports only when the file has **no** errors, in one transaction. Only the uploader can commit. The stored upload is deleted after import.

**Database changes:** tables for the six DocTypes (empty).

### 2026-11-14: Phase 9 (employee referrals)

**Why a separate DocType.** HRMS ships *Employee Referral* (submittable; statuses Pending / In Process / Accepted / Rejected; unused here: 0 records). Fitting the brief's statuses into it would mean changing HRMS's form behaviour, so EPMS has its own **Staff Referral** and leaves HRMS untouched.

**Files.**
* DocTypes **Staff Referral** (`REF-.YY.-.#####`, `track_changes`; changes only via the service) and **Performance Role** (child for role lists).
* Settings *Who reviews referrals* (seeded once with Helpdesk Senior Manager, Helpdesk MD, HR Manager and HR User; a one-time marker stops later migrations re-adding roles an admin removed) and *Referrals one employee may submit per day* (10).
* `services/referrals.py`, `api/referrals.py` (`submit`, `upload_resume`, `mine`, `get`, `review_list`, `update_status`).
* Permission hooks: reviewers see all; everyone else sees only what they referred (SQL and Python mirrors checked). The same rule governs the private resume file.

**Rules.**
* **Fields:** the brief's fields; mobile required (10–13 digits), email optional but validated, position required.
* **Statuses:** Submitted → Under Review / Contacted / Shortlisted / Rejected / Hired. *Hired* is final. A rejected candidate may be looked at again.
* **Duplicates:** the same mobile (last 10 digits) cannot be referred again while an earlier referral is open. The message does not reveal who referred them. After rejection the candidate can be referred again.
* **Visibility:** the referrer sees the status and the *note for the referrer*; *internal notes* stay with reviewers. Nobody reviews a candidate they referred.
* **Notifications:** reviewers on submission; the referrer on every status change.
* **Resume:** PDF/DOC/DOCX up to 5 MB, private, replaceable only while *Submitted*.
* **Unreadable uploads:** a damaged PDF/image (Frappe scans PDFs) now gets a plain message instead of a traceback, for both resumes and worklist evidence (found while testing).

**Database changes:** two tables (empty), index `epms_mobile_status`, the referral settings and reviewer roles.

### 2026-11-14: Phase 10 (PWA)

**Delivery.** `/performance`, built the same way as `/bbhelp`:
* `frontend/`: Vue 3.5, TS, Vite 6, Tailwind 3.4, Pinia, Vue Router, lucide; Archivo variable 5.2.8 with the width axis.
* `scripts/make-page.mjs` writes `www/performance.html` (CSRF token injected) and `www/performance_sw.js`.
* `www/performance.py` and `performance_sw.py`; `http.py` (`private, no-store` on the API and page); `website_route_rules` for deep links.
* Build output is git-ignored (as in bbhelp_desk) and produced by `bench build --app bb_performance_manager`.

**Backend additions.**
* `api/dashboard.py`: `employee`, `management`. The employee's monthly totals use the ranking engine's counting rule, so they always match the leaderboard.
* `referral_reviewer` in the boot data.
* Notification wording: midnight deadlines read "by the end of 15-11-2026", and points are pluralised correctly.

**Screens (25).**
* **Everyone:** sign-in, home (employee dashboard, management dashboard, or a Team/Me switch for people who are both), leaderboard (KPI / Star Performer, month and year pickers, previous/next, podium, rule, standings with search, department filter and paging, past winners), person history, notifications, more.
* **Employee:** my mistakes (agree / disagree), my worklists (to do / sent back / awaiting check / done / missed, with evidence upload), GK tests (open / upcoming / past, the timed test, result and review), my meetings (confirm with a commitment), referrals (form and status).
* **Management:** team mistakes (filters, record with request id and points override), disputes, meetings (filters, schedule / record / verify), verify worklists, GK allocation, question import (template, row-level problems, CSV of problems, import), referral review.

**Design system** (`tailwind.config.js`).
* **Colour:** concrete page, facade structure and text, brass for winners only, action blue for actions, penalty red / clean green / caution amber as status colours only. One data hue (`#2271A0`) for charts, validated with the dataviz palette checker (lightness band, chroma floor, contrast on the panel surface).
* **Type:** Archivo, with expanded width (`.figure`) for ranks and totals; type scale 12/13/15/17/21/28/36/60.
* **Charts:** stat tiles for headline counts; ranked horizontal bars (department, category); a single-series daily column chart with a hover/focus tooltip and a screen-reader table.
* **Accessibility:** visible focus rings, 44 px touch targets, reduced motion honoured (the towers simply appear), dialogs with Escape and focus return, live regions for toasts and the exam's "Saved".

**PWA.** Installable (manifest, icons drawn by `scripts/make_icons.py`). The service worker precaches hashed build assets only and never caches API, `/private` or `/files` responses. Offline it shows a notice, and nothing can be submitted. Updates wait for the user's tap.

**Verified.**
* Backend: 38/38 integration checks, including the new dashboard endpoints as staff, manager and a user without an employee record (rolled back).
* `vue-tsc` clean; `vitest` 8/8 (format and greeting helpers); production build 52 KB gzipped main bundle, with every screen lazy-loaded.
* Screenshots of the production build at 390 px and 1280 px with API calls answered by invented fixtures in the browser (no request reached the site): leaderboard, both dashboards, the exam, a mistake, sign-in.
* Problems found and fixed from the screenshots: tower windows overflowing short towers; midnight deadlines reading as the next day; "1 pts"; a missing space in bar details; overdue meetings shown as Pending; a staff-only footnote shown without its table; tile labels wrapping on phones.
* **Not yet verified end to end** with real sessions on the site; see the deployment steps.

**Note:** building wrote `www/performance.html`, so the live site already serves the sign-in page at `/performance` (Frappe finds www pages at request time). Every data call still requires a login and the role checks above.

## Deployment

On this bench (production), after pulling the app:

```bash
cd ~/dreamtech-bench
bench --site bbacademy-erp.dreamtechsolution.com execute bb_performance_manager.setup.install.sync   # this app's schema, defaults, jobs
bench build --app bb_performance_manager                                                             # npm ci + build -> public/performance, www/performance*
bench --site bbacademy-erp.dreamtechsolution.com clear-cache                                          # hooks: routes, permissions, scheduler
sudo supervisorctl signal HUP dreamtech-bench-web:dreamtech-bench-frappe-web                           # graceful web reload
sudo supervisorctl restart dreamtech-bench-workers:                                                   # scheduler + workers
```

Checks after deploying:
1. `bench --site bbacademy-erp.dreamtechsolution.com execute bb_performance_manager.tests.integration.run` passes (rolled back).
2. Open `https://bbacademy-erp.dreamtechsolution.com/performance` as a staff member and as a manager.

To go live operationally:
1. Create Mistake Masters (`/app/mistake-master`), worklists, questions and papers.
2. Choose the attendance rules.
3. Switch on **Enable scheduled automation**.
