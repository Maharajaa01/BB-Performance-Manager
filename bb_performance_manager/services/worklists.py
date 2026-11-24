"""Worklists: generation, submission, verification, missed-task mistakes and reminders.

Periods and deadlines (site time)
---------------------------------
* Daily: one entry per working day, due at Settings > "Daily worklists due at" (23:59). No entry
  is generated on a holiday in the employee's holiday list (or the company default list).
* Weekly: the week ending on Settings > "Weekly worklists due on" (Saturday), due that day at
  the daily deadline time.
* Monthly: the calendar month, due on Settings > "Monthly worklists due on day" (31), clamped
  to the month's last day, at the daily deadline time.
Entries are generated for the current day/week/month by the scheduler. Days on which automation
was off are not back-filled, so switching automation on never produces a burst of old misses.

Completion
----------
* Submitting before the deadline completes the task for missed-task purposes, even while it
  waits for verification. Late submission is refused: the task is missed.
* Without "Needs verification", a submission is Completed at once.
* Verification (any one authorised verifier, never the employee) is Verified, Rejected or Rework
  Required. Rejected and Rework Required both send the task back with a resubmission deadline
  of Settings > "Days allowed to resubmit rejected work" at the daily deadline time; missing
  it counts as missed.

Missed tasks
------------
When a deadline passes without a valid submission the entry becomes Missed and, when Settings >
"Record a mistake for missed worklists" is on, exactly one Worklist mistake is recorded per entry
(``auto_key = worklist:<entry>``), linked both ways. A daily task whose day was approved leave
(submitted Attendance "On Leave") becomes Excused instead, with no mistake.
"""

import calendar
import datetime
import os

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, get_time, getdate, now_datetime, today

from bb_performance_manager import permissions
from bb_performance_manager.constants import (
	DEFAULT_WORKLIST_MISTAKE,
	MISTAKE_MASTER,
	WEEKDAYS,
	WORKLIST_ENTRY,
	WORKLIST_MASTER,
	Source,
	Worklist,
)
from bb_performance_manager.services import notify
from bb_performance_manager.utils import get_settings, users_for_employees

EVIDENCE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "pdf"}
EVIDENCE_MAX_BYTES = 5 * 1024 * 1024
TEXT_MAX = 1000
REMIND_BEFORE_HOURS = 2


# ---------------------------------------------------------------------------- pure rules
def period_for(frequency: str, d, weekly_day: str = "Saturday", monthly_day: int = 31):
	"""(period_start, period_end, due_date) for the period containing ``d``."""
	d = getdate(d)
	if frequency == Worklist.DAILY:
		return d, d, d
	if frequency == Worklist.WEEKLY:
		end = d + datetime.timedelta(days=(WEEKDAYS.index(weekly_day) - d.weekday()) % 7)
		return end - datetime.timedelta(days=6), end, end
	if frequency == Worklist.MONTHLY:
		last = calendar.monthrange(d.year, d.month)[1]
		due = d.replace(day=min(max(cint(monthly_day), 1), last))
		return d.replace(day=1), d.replace(day=last), due
	raise ValueError(f"Unknown frequency {frequency!r}")


def due_datetime(due_date, deadline_time) -> datetime.datetime:
	return datetime.datetime.combine(getdate(due_date), get_time(deadline_time or "23:59:00"))


def entry_key(worklist: str, employee: str, period_start) -> str:
	return f"{worklist}:{employee}:{getdate(period_start).isoformat()}"


# ---------------------------------------------------------------------------- settings
def _rules():
	s = get_settings()
	weekly = s.weekly_deadline_day if s.weekly_deadline_day in WEEKDAYS else "Saturday"
	return frappe._dict(
		weekly_day=weekly,
		monthly_day=cint(s.monthly_deadline_day) or 31,
		deadline_time=s.daily_deadline_time or "23:59:00",
		rework_days=max(cint(s.rework_days), 0),
		auto_mistake=bool(cint(s.auto_missed_worklist_mistake)),
	)


def _holidays_on(d, employees) -> set[str]:
	"""Employees for whom ``d`` is a holiday (their own holiday list, else the company default)."""
	if not employees:
		return set()
	rows = frappe.get_all(
		"Employee",
		filters={"name": ["in", list(employees)]},
		fields=["name", "holiday_list", "company"],
		ignore_permissions=True,
	)
	company_default = {
		c.name: c.default_holiday_list
		for c in frappe.get_all(
			"Company",
			filters={"name": ["in", list({r.company for r in rows if r.company}) or [""]]},
			fields=["name", "default_holiday_list"],
		)
	}
	lists = {r.name: r.holiday_list or company_default.get(r.company) for r in rows}
	wanted = {hl for hl in lists.values() if hl}
	if not wanted:
		return set()
	off = set(
		frappe.get_all(
			"Holiday", filters={"parent": ["in", list(wanted)], "holiday_date": getdate(d)}, pluck="parent"
		)
	)
	return {emp for emp, hl in lists.items() if hl in off}


# ---------------------------------------------------------------------------- generation
def generate(for_date=None) -> int:
	"""Create today's / this week's / this month's entries that do not exist yet. Idempotent."""
	d = getdate(for_date or today())
	rules = _rules()
	masters = frappe.get_all(
		WORKLIST_MASTER,
		filters={"is_active": 1},
		fields=["name", "frequency", "start_date", "end_date", "verification_required", "evidence_required"],
	)
	if not masters:
		return 0
	designations = {}
	for row in frappe.get_all(
		"Worklist Master Designation",
		filters={"parenttype": WORKLIST_MASTER, "parent": ["in", [m.name for m in masters]]},
		fields=["parent", "designation"],
	):
		designations.setdefault(row.parent, set()).add(row.designation)
	all_designations = set().union(*designations.values()) if designations else set()
	active, by_designation = {}, {}
	for e in frappe.get_all(
		"Employee",
		filters={"designation": ["in", list(all_designations) or [""]], "status": "Active"},
		fields=["name", "designation", "date_of_joining"],
		ignore_permissions=True,
	):
		active[e.name] = e
		by_designation.setdefault(e.designation, set()).add(e.name)
	assigned = {
		master: set().union(*(by_designation.get(x, set()) for x in desigs))
		for master, desigs in designations.items()
	}
	off_today = _holidays_on(d, active.keys())

	wanted = []
	for m in masters:
		start, end, due = period_for(m.frequency, d, rules.weekly_day, rules.monthly_day)
		if getdate(m.start_date) > end or (m.end_date and getdate(m.end_date) < start):
			continue
		for emp in sorted(assigned.get(m.name, ())):
			e = active.get(emp)
			if not e or (e.date_of_joining and getdate(e.date_of_joining) > end):
				continue
			if m.frequency == Worklist.DAILY and emp in off_today:
				continue
			wanted.append((m, emp, start, end, due))
	if not wanted:
		return 0
	keys = [entry_key(m.name, emp, start) for m, emp, start, _e, _d in wanted]
	existing = set(frappe.get_all(WORKLIST_ENTRY, filters={"entry_key": ["in", keys]}, pluck="entry_key"))
	created = 0
	for (m, emp, start, end, due), key in zip(wanted, keys, strict=True):
		if key in existing:
			continue
		doc = frappe.get_doc(
			{
				"doctype": WORKLIST_ENTRY,
				"worklist": m.name,
				"frequency": m.frequency,
				"employee": emp,
				"period_start": start,
				"period_end": end,
				"due_on": due_datetime(due, rules.deadline_time),
				"status": Worklist.PENDING,
				"verification_required": cint(m.verification_required),
				"evidence_required": cint(m.evidence_required),
				"submit_count": 0,
				"entry_key": key,
			}
		)
		doc.flags.epms_service = True
		doc.insert(ignore_permissions=True)
		created += 1
	return created


# ---------------------------------------------------------------------------- employee actions
def _clean(value, label, required=False):
	text = (value or "").strip()
	if required and not text:
		frappe.throw(_("{0} is required.").format(label))
	if len(text) > TEXT_MAX:
		frappe.throw(_("{0} is too long (at most {1} characters).").format(label, TEXT_MAX))
	return text


def deadline_of(doc):
	"""The deadline that currently applies: the resubmission deadline after a send-back."""
	if doc.verification_status in Worklist.SENT_BACK and doc.resubmit_by:
		return get_datetime(doc.resubmit_by)
	return get_datetime(doc.due_on)


def _own_open_entry(name: str):
	emp = permissions.require_employee()
	doc = frappe.get_doc(WORKLIST_ENTRY, name)
	if doc.employee != emp.name:
		frappe.throw(_("You can only update your own worklists."), frappe.PermissionError)
	if doc.status != Worklist.PENDING:
		frappe.throw(_("This task is {0} and cannot be submitted.").format(_(doc.status).lower()))
	if now_datetime() >= deadline_of(doc):
		frappe.throw(
			_("The deadline was {0}. Late work is recorded as missed.").format(
				frappe.format_value(deadline_of(doc), {"fieldtype": "Datetime"})
			),
			title=_("Deadline passed"),
		)
	return doc


def submit(name: str, remarks: str | None = None, attachment: str | None = None):
	doc = _own_open_entry(name)
	doc.remarks = _clean(remarks, _("Remarks"))
	if attachment:
		attached = frappe.db.get_value(
			"File",
			{"file_url": attachment, "attached_to_doctype": WORKLIST_ENTRY, "attached_to_name": doc.name},
			"name",
		)
		if not attached:
			frappe.throw(_("Upload the evidence for this task first."))
		doc.attachment = attachment
	if cint(doc.evidence_required) and not doc.attachment:
		frappe.throw(_("This task needs evidence. Attach a photo or PDF."))
	now = now_datetime()
	doc.submitted_on = now
	doc.first_submitted_on = doc.first_submitted_on or now
	doc.submit_count = cint(doc.submit_count) + 1
	if cint(doc.verification_required):
		doc.status = Worklist.SUBMITTED
		doc.verification_status = Worklist.PENDING_VERIFICATION
	else:
		doc.status = Worklist.COMPLETED
		doc.verification_status = None
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	return doc


def save_evidence(name: str, filename: str, content: bytes) -> dict:
	"""Store an evidence file privately on the entry. Only the employee and their management can open it."""
	doc = _own_open_entry(name)
	ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
	if ext not in EVIDENCE_EXTENSIONS:
		frappe.throw(_("Attach a photo (JPG, PNG, WebP) or a PDF."))
	if not content:
		frappe.throw(_("The file is empty."))
	if len(content) > EVIDENCE_MAX_BYTES:
		frappe.throw(_("The file is larger than 5 MB."))
	f = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{doc.name}-evidence.{ext}",
			"attached_to_doctype": WORKLIST_ENTRY,
			"attached_to_name": doc.name,
			"is_private": 1,
			"content": content,
		}
	)
	f.flags.ignore_permissions = True
	_insert_file(f)
	return {"file_url": f.file_url, "file_name": f.file_name}


# ---------------------------------------------------------------------------- verification
def verify(name: str, decision: str, remarks: str | None = None):
	doc = frappe.get_doc(WORKLIST_ENTRY, name)
	ctx = permissions.require_can_manage(doc.employee)
	if decision not in Worklist.DECISIONS:
		frappe.throw(_("Choose Verified, Rejected or Rework Required."))
	if doc.status != Worklist.SUBMITTED or doc.verification_status != Worklist.PENDING_VERIFICATION:
		frappe.throw(_("Only submitted work waiting for verification can be checked."))
	doc.verification_remarks = _clean(remarks, _("Remarks"), required=decision in Worklist.SENT_BACK)
	doc.verification_status = decision
	doc.verified_by = ctx.user
	doc.verified_on = now_datetime()
	if decision == Worklist.VERIFIED:
		doc.status = Worklist.COMPLETED
	else:
		rules = _rules()
		resubmit_by = due_datetime(frappe.utils.add_days(today(), rules.rework_days), rules.deadline_time)
		if resubmit_by <= now_datetime():
			resubmit_by = due_datetime(
				frappe.utils.add_days(today(), rules.rework_days + 1), rules.deadline_time
			)
		doc.status = Worklist.PENDING
		doc.resubmit_by = resubmit_by
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)

	user = users_for_employees([doc.employee]).get(doc.employee)
	if user:
		if decision == Worklist.VERIFIED:
			message = _("{0} was verified.").format(doc.worklist)
		else:
			message = _("{0}: {1}. Please resubmit by {2}.").format(
				doc.worklist, _(decision), frappe.format_value(doc.resubmit_by, {"fieldtype": "Datetime"})
			)
		notify.notify(
			[user],
			message,
			WORKLIST_ENTRY,
			doc.name,
			"worklist_verified" if decision == Worklist.VERIFIED else "worklist_sent_back",
			f"worklist:{doc.name}:{decision}:{doc.submit_count}",
		)
	return doc


# ---------------------------------------------------------------------------- scheduler
def _on_leave(employee, d) -> bool:
	return bool(
		frappe.db.exists(
			"Attendance",
			{"employee": employee, "attendance_date": getdate(d), "status": "On Leave", "docstatus": 1},
		)
	)


def _missed_mistake_type(worklist: str) -> str | None:
	name = frappe.db.get_value(WORKLIST_MASTER, worklist, "mistake") or DEFAULT_WORKLIST_MISTAKE
	m = frappe.db.get_value(MISTAKE_MASTER, name, ["name", "is_active", "source_type"], as_dict=True)
	if not m or not m.is_active or m.source_type != Source.WORKLIST:
		return None
	return m.name


def mark_missed(batch: int = 500) -> dict:
	"""Close entries whose deadline passed: Missed (with one mistake) or Excused (leave)."""
	from bb_performance_manager.services import mistakes

	now = now_datetime()
	rows = frappe.db.sql(
		f"""select name from `tab{WORKLIST_ENTRY}`
		where status = %(pending)s and (
			(verification_status in %(sent_back)s and resubmit_by < %(now)s)
			or (ifnull(verification_status, '') not in %(sent_back)s and due_on < %(now)s)
		)
		order by due_on limit %(batch)s""",
		{"pending": Worklist.PENDING, "sent_back": Worklist.SENT_BACK, "now": now, "batch": cint(batch)},
		pluck=True,
	)
	rules = _rules()
	out = {"missed": 0, "excused": 0, "mistakes": 0}
	for name in rows:
		doc = frappe.get_doc(WORKLIST_ENTRY, name, for_update=True)
		if doc.status != Worklist.PENDING or deadline_of(doc) >= now:
			continue
		if doc.frequency == Worklist.DAILY and _on_leave(doc.employee, doc.period_start):
			doc.status = Worklist.EXCUSED
			doc.excused_reason = _("Approved leave on {0}.").format(
				frappe.format_value(doc.period_start, {"fieldtype": "Date"})
			)
			doc.flags.epms_service = True
			doc.save(ignore_permissions=True)
			out["excused"] += 1
			continue
		doc.status = Worklist.MISSED
		mistake_type = _missed_mistake_type(doc.worklist) if rules.auto_mistake else None
		if mistake_type:
			sent_back = doc.verification_status in Worklist.SENT_BACK
			m, created = mistakes.record_automatic(
				employee=doc.employee,
				mistake=mistake_type,
				mistake_date=getdate(doc.due_on),
				auto_key=f"worklist:{doc.name}",
				source_type=Source.WORKLIST,
				source_doctype=WORKLIST_ENTRY,
				source_name=doc.name,
				description=(
					_("{0} was sent back ({1}) and not resubmitted by {2}.")
					if sent_back
					else _("{0} was not submitted by its deadline, {2}.")
				).format(
					doc.worklist,
					_(doc.verification_status or ""),
					frappe.format_value(deadline_of(doc), {"fieldtype": "Datetime"}),
				),
			)
			doc.mistake = m.name
			out["mistakes"] += 1 if created else 0
		elif rules.auto_mistake:
			frappe.log_error(
				title="EPMS: missed worklist has no usable mistake type",
				message=f"{doc.name} ({doc.worklist}): set an active Worklist mistake type on the Worklist Master.",
			)
		doc.flags.epms_service = True
		doc.save(ignore_permissions=True)
		out["missed"] += 1
	return out


def remind_deadlines() -> int:
	"""Tell employees about pending work due within the next few hours (once per entry and deadline)."""
	now = now_datetime()
	soon = add_to_date(now, hours=REMIND_BEFORE_HOURS)
	rows = frappe.db.sql(
		f"""select name, employee, worklist, due_on, resubmit_by, verification_status, reminded_on
		from `tab{WORKLIST_ENTRY}`
		where status = %(pending)s and (
			(verification_status in %(sent_back)s and resubmit_by between %(now)s and %(soon)s)
			or (ifnull(verification_status, '') not in %(sent_back)s and due_on between %(now)s and %(soon)s)
		)""",
		{"pending": Worklist.PENDING, "sent_back": Worklist.SENT_BACK, "now": now, "soon": soon},
		as_dict=True,
	)
	users = users_for_employees([r.employee for r in rows])
	sent = 0
	for r in rows:
		user = users.get(r.employee)
		deadline = deadline_of(r)
		if not user:
			continue
		delivered = notify.notify(
			[user],
			_("{0} is due by {1}.").format(
				r.worklist, frappe.format_value(deadline, {"fieldtype": "Datetime"})
			),
			WORKLIST_ENTRY,
			r.name,
			"worklist_due",
			f"worklist:{r.name}:due:{deadline.isoformat()}",
			from_user="Administrator",
		)
		if delivered:
			frappe.db.set_value(WORKLIST_ENTRY, r.name, "reminded_on", now, update_modified=False)
			sent += 1
	return sent


def run_due() -> dict:
	"""Scheduler step: generate current entries, close missed ones, remind about upcoming ones."""
	return {"generated": generate(), **mark_missed(), "reminded": remind_deadlines()}


# ---------------------------------------------------------------------------- ranking tie-breaker
def on_time_counts(period, rows) -> dict[str, int]:
	"""Tie-breaker "More worklists on time": minus the count of tasks due in the period that were
	first submitted before their deadline and were not sent back unresolved (lower ranks higher)."""
	employees = [r.employee for r in rows]
	if not employees:
		return {}
	result = frappe.db.sql(
		f"""select employee, count(*) from `tab{WORKLIST_ENTRY}`
		where employee in %(emps)s and date(due_on) between %(start)s and %(end)s
			and status in %(done)s and first_submitted_on <= due_on
		group by employee""",
		{
			"emps": tuple(employees),
			"start": period.start,
			"end": period.end,
			"done": (Worklist.SUBMITTED, Worklist.COMPLETED),
		},
	)
	return {emp: -cint(n) for emp, n in result}


# ---------------------------------------------------------------------------- views
VIEW_FIELDS = (
	"name",
	"worklist",
	"frequency",
	"employee",
	"employee_name",
	"employee_image",
	"department",
	"period_start",
	"period_end",
	"due_on",
	"status",
	"verification_status",
	"remarks",
	"attachment",
	"submitted_on",
	"submit_count",
	"resubmit_by",
	"verification_required",
	"evidence_required",
	"verified_by",
	"verified_on",
	"verification_remarks",
	"mistake",
	"excused_reason",
)


def decorate(rows):
	descriptions = dict(
		frappe.get_all(
			WORKLIST_MASTER,
			filters={"name": ["in", list({r.worklist for r in rows}) or [""]]},
			fields=["name", "description"],
			as_list=True,
		)
	)
	now = now_datetime()
	for r in rows:
		r["description"] = descriptions.get(r.worklist)
		deadline = deadline_of(r)
		r["deadline"] = deadline
		r["can_submit"] = r.status == Worklist.PENDING and now < deadline
		r["sent_back"] = r.verification_status in Worklist.SENT_BACK and r.status == Worklist.PENDING
	return rows


def _insert_file(f):
	"""Insert an uploaded File; a damaged PDF/image gets a plain message instead of a traceback."""
	try:
		f.insert()
	except frappe.ValidationError:
		raise
	except Exception:
		frappe.log_error(title="EPMS: uploaded file could not be read")
		frappe.throw(_("This file could not be read. Save it again (or export a fresh PDF) and retry."))
