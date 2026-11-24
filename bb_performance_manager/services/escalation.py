"""Escalation meetings at mistake thresholds (default 3 Manager, 5 Senior Manager, 10 MD).

Counting
--------
Mistakes are counted per window (Settings > "Count mistakes over": calendar month by default,
the Star Performer week, or all time) with the same rule as the rankings (services/ranking.py,
``counted_condition``), limited to categories with "Counts toward meeting thresholds" on.

Meetings
--------
* One meeting per employee, level and window, guaranteed by a unique ``escalation_key``, so
  recounting any number of times never duplicates. Each level is tracked on its own; jumping
  straight to 10 creates all three.
* Checked immediately when a mistake is recorded, cancelled or resolved, and by a scheduled sweep
  (current and previous window) that also catches backdated mistakes and threshold changes.
* If the count later drops below a level's threshold (mistake cancelled or withdrawn), a meeting
  of that level that has not happened yet becomes "Not Required" with the reason recorded.
  Held meetings are never closed.

Authority
---------
A meeting is handled by management at its level or above (Manager 1, Senior Manager 2, MD 3)
who may act on the employee. Verification is by someone other than the person who held it,
except at MD level, where nobody is above the MD.
"""

import datetime

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, now_datetime, today

from bb_performance_manager import permissions
from bb_performance_manager.constants import (
	EMPLOYEE_MEETING,
	EMPLOYEE_MISTAKE,
	MEETING_TRANSITIONS,
	MISTAKE_CATEGORY,
	Meeting,
)
from bb_performance_manager.services import notify, periods
from bb_performance_manager.utils import get_settings, users_for_employees

CALENDAR_MONTH = "Calendar month"
STAR_WEEK = "Star Performer week"
ALL_TIME = "All time"
ALL_TIME_START = datetime.date(2000, 1, 1)
TEXT_MAX = 1000


# ---------------------------------------------------------------------------- windows & counts
class Window:
	__slots__ = ("end", "start", "window_type")

	def __init__(self, window_type, start, end):
		self.window_type, self.start, self.end = window_type, start, end

	def label(self) -> str:
		if self.window_type == ALL_TIME:
			return _("all time")
		kind = periods.MONTHLY if self.window_type == CALENDAR_MONTH else periods.WEEKLY
		return periods.Period(kind, self.start, self.end).label()


def window_type() -> str:
	value = get_settings().escalation_window
	return value if value in (CALENDAR_MONTH, STAR_WEEK, ALL_TIME) else CALENDAR_MONTH


def window_for(d) -> Window:
	kind = window_type()
	if kind == ALL_TIME:
		return Window(ALL_TIME, ALL_TIME_START, None)
	p = periods.period_for(periods.MONTHLY if kind == CALENDAR_MONTH else periods.WEEKLY, d)
	return Window(kind, p.start, p.end)


def previous_window(window: Window) -> Window | None:
	if window.window_type == ALL_TIME:
		return None
	return window_for(window.start - datetime.timedelta(days=1))


def thresholds() -> list[tuple[int, str, int]]:
	"""[(level, label, threshold)] from settings, lowest first."""
	s = get_settings()
	return [
		(level, label, cint(s.get(field))) for level, label, field in Meeting.LEVELS if cint(s.get(field)) > 0
	]


def counts(window: Window, employees=None) -> dict[str, tuple[int, float]]:
	"""{employee: (mistakes, points)} counted toward escalation in ``window``."""
	from bb_performance_manager.services.ranking import counted_condition

	params = {"start": window.start, "end": window.end or datetime.date(2999, 12, 31)}
	extra = ""
	if employees is not None:
		if not employees:
			return {}
		params["employees"] = tuple(employees)
		extra = " and m.employee in %(employees)s"
	rows = frappe.db.sql(
		f"""select m.employee, count(*), sum(m.points)
		from `tab{EMPLOYEE_MISTAKE}` m
		join `tab{MISTAKE_CATEGORY}` c on c.name = m.category
		where m.mistake_date between %(start)s and %(end)s
			and c.counts_for_escalation = 1
			and {counted_condition("m")}{extra}
		group by m.employee""",
		params,
	)
	return {r[0]: (cint(r[1]), flt(r[2])) for r in rows}


def escalation_key(employee: str, level: int, window: Window) -> str:
	return f"{employee}:{level}:{window.start.isoformat()}"


# ---------------------------------------------------------------------------- reconcile
def reconcile(window: Window, employees=None) -> dict:
	"""Create missing meetings and close unneeded ones in ``window``. Idempotent."""
	levels = thresholds()
	if not levels:
		return {"created": 0, "closed": 0}
	current = counts(window, employees)

	# employees that might need a change: anyone over the lowest threshold, plus anyone with an
	# open, not-yet-held meeting in this window (their count may have dropped)
	open_rows = frappe.get_all(
		EMPLOYEE_MEETING,
		filters={
			"window_start": window.start,
			"window_type": window.window_type,
			"status": ["in", Meeting.CLOSABLE],
			**({"employee": ["in", list(employees) or [""]]} if employees is not None else {}),
		},
		fields=["name", "employee", "level", "threshold"],
	)
	lowest = min(t for _l, _n, t in levels)
	active = set(
		frappe.get_all(
			"Employee",
			filters={
				"name": ["in", [e for e, (c, _p) in current.items() if c >= lowest] or [""]],
				"status": "Active",
			},
			pluck="name",
		)
	)

	created = 0
	for employee in sorted(active):
		count, points = current[employee]
		for level, label, threshold in levels:
			if count >= threshold and _create(employee, level, label, threshold, count, points, window):
				created += 1

	closed = 0
	for row in open_rows:
		count = current.get(row.employee, (0, 0.0))[0]
		threshold = dict((lv, t) for lv, _n, t in levels).get(row.level, row.threshold)
		if count < threshold:
			_close(row.name, count, threshold)
			closed += 1
	return {"created": created, "closed": closed}


def check_employee(employee: str, on_date=None):
	"""Re-check one employee's window for ``on_date`` (called after mistake changes)."""
	return reconcile(window_for(on_date or today()), [employee])


def sweep() -> dict:
	"""Scheduler step: the current and previous window for everyone."""
	window = window_for(today())
	out = reconcile(window)
	prev = previous_window(window)
	if prev:
		earlier = reconcile(prev)
		out = {k: out[k] + earlier[k] for k in out}
	return out


def _create(employee, level, label, threshold, count, points, window) -> bool:
	key = escalation_key(employee, level, window)
	existing = frappe.db.get_value(
		EMPLOYEE_MEETING, {"escalation_key": key}, ["name", "status"], as_dict=True
	)
	if existing and existing.status != Meeting.NOT_REQUIRED:
		return False
	if existing:
		# the count dropped and has now climbed back: the same meeting is required again
		doc = frappe.get_doc(EMPLOYEE_MEETING, existing.name)
		doc.update(
			{
				"status": Meeting.PENDING,
				"closed_reason": None,
				"mistake_count": count,
				"total_points": points,
				"threshold": threshold,
				"required_by": add_days(today(), max(cint(get_settings().meeting_due_days), 1)),
			}
		)
		doc.flags.epms_service = True
		doc.flags.epms_reopen = True
		doc.save(ignore_permissions=True)
		_notify_required(doc, label, count, window, level, reopened=True)
		return True
	doc = frappe.get_doc(
		{
			"doctype": EMPLOYEE_MEETING,
			"employee": employee,
			"escalation_level": label,
			"level": level,
			"threshold": threshold,
			"mistake_count": count,
			"total_points": points,
			"window_type": window.window_type,
			"window_start": window.start,
			"window_end": window.end,
			"required_by": add_days(today(), max(cint(get_settings().meeting_due_days), 1)),
			"status": Meeting.PENDING,
			"escalation_key": key,
		}
	)
	doc.flags.epms_service = True
	doc.insert(ignore_permissions=True)
	_notify_required(doc, label, count, window, level)
	return True


def _notify_required(doc, label, count, window, level, reopened=False):
	notify.notify(
		notify.managers_of(doc.employee, min_level=level),
		_("{0} reached {1} mistakes ({2}). A {3} meeting is required by {4}.").format(
			doc.employee_name,
			count,
			window.label(),
			_(label),
			frappe.format_value(doc.required_by, {"fieldtype": "Date"}),
		),
		EMPLOYEE_MEETING,
		doc.name,
		"meeting_required",
		f"meeting:{doc.name}:required:{doc.required_by}" if reopened else f"meeting:{doc.name}:required",
		from_user="Administrator",
	)


def _close(name, count, threshold):
	doc = frappe.get_doc(EMPLOYEE_MEETING, name)
	doc.status = Meeting.NOT_REQUIRED
	doc.closed_reason = _(
		"Mistakes counted in this window dropped to {0}, below the threshold of {1} (a mistake was cancelled or withdrawn)."
	).format(count, threshold)
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)


# ---------------------------------------------------------------------------- reminders
def remind_due() -> int:
	"""Remind the responsible people about open meetings from the due date on, every N days."""
	every = cint(get_settings().meeting_reminder_days)
	if every <= 0:
		return 0
	day = getdate(today())
	rows = frappe.get_all(
		EMPLOYEE_MEETING,
		filters={"status": ["in", Meeting.OPEN], "required_by": ["<=", day]},
		fields=[
			"name",
			"employee",
			"employee_name",
			"level",
			"escalation_level",
			"required_by",
			"last_reminder_on",
		],
	)
	sent = 0
	for r in rows:
		if r.last_reminder_on and (day - getdate(r.last_reminder_on)).days < every:
			continue
		overdue = getdate(r.required_by) < day
		notify.notify(
			notify.managers_of(r.employee, min_level=r.level),
			(
				_("Overdue: the {0} meeting with {1} was due {2}.")
				if overdue
				else _("Reminder: the {0} meeting with {1} is due today ({2}).")
			).format(
				_(r.escalation_level),
				r.employee_name,
				frappe.format_value(r.required_by, {"fieldtype": "Date"}),
			),
			EMPLOYEE_MEETING,
			r.name,
			"meeting_reminder",
			f"meeting:{r.name}:reminder:{day.isoformat()}",
			from_user="Administrator",
		)
		frappe.db.set_value(EMPLOYEE_MEETING, r.name, "last_reminder_on", day, update_modified=False)
		sent += 1
	return sent


# ---------------------------------------------------------------------------- actions
def _clean(value, label, required=False):
	text = (value or "").strip()
	if required and not text:
		frappe.throw(_("{0} is required.").format(label))
	if len(text) > TEXT_MAX:
		frappe.throw(_("{0} is too long (at most {1} characters).").format(label, TEXT_MAX))
	return text


def can_handle(doc, user: str | None = None) -> bool:
	ctx = permissions.get_context(user)
	return permissions.management_level(ctx) >= cint(doc.level) and permissions.can_manage_employee(
		doc.employee, user
	)


def _require_handle(doc):
	ctx = permissions.require_management()
	if ctx.employee and ctx.employee.name == doc.employee:
		frappe.throw(_("You cannot handle a meeting about yourself."), frappe.PermissionError)
	if not can_handle(doc):
		frappe.throw(
			_("This meeting needs a {0} or above.").format(_(doc.escalation_level)), frappe.PermissionError
		)
	return ctx


def update(name: str, status: str, scheduled_on=None, meeting_date=None, remarks: str | None = None):
	doc = frappe.get_doc(EMPLOYEE_MEETING, name)
	ctx = _require_handle(doc)
	if status not in Meeting.SETTABLE:
		frappe.throw(_("Choose a valid meeting status."))
	if status not in MEETING_TRANSITIONS.get(doc.status, frozenset()):
		frappe.throw(_("A meeting cannot move from {0} to {1}.").format(_(doc.status), _(status)))
	if doc.verification_status == "Verified":
		frappe.throw(_("This meeting is verified and can no longer change."))
	if remarks is not None:
		doc.remarks = _clean(remarks, _("Meeting remarks"))

	if status == Meeting.SCHEDULED:
		if not scheduled_on:
			frappe.throw(_("Choose when the meeting will be held."))
		doc.scheduled_on = get_datetime(scheduled_on)
	elif status == Meeting.COMPLETED:
		held = get_datetime(meeting_date) if meeting_date else None
		if not held:
			frappe.throw(_("Enter when the meeting was held."))
		if held > now_datetime():
			frappe.throw(_("A completed meeting cannot be in the future."))
		if not (doc.remarks or "").strip():
			frappe.throw(_("Add remarks about what was discussed."))
		doc.meeting_date = held
		doc.conducted_by = ctx.user
		# a (re-)held meeting needs fresh verification, e.g. after an earlier "Not Verified"
		doc.verification_status = None
		doc.verified_by = None
		doc.verified_on = None
		doc.verification_remarks = None
	elif status == Meeting.FOLLOW_UP and doc.status == Meeting.COMPLETED:
		# a new discussion is needed: the employee acknowledges again after it
		doc.employee_acknowledged = 0
		doc.employee_acknowledged_on = None
		doc.verification_status = None

	doc.status = status
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)

	user = users_for_employees([doc.employee]).get(doc.employee)
	if user and status in (Meeting.SCHEDULED, Meeting.COMPLETED):
		when = doc.scheduled_on if status == Meeting.SCHEDULED else doc.meeting_date
		message = (
			_("A meeting with your {0} is scheduled for {1}.")
			if status == Meeting.SCHEDULED
			else _("Please confirm the meeting with your {0} held on {1}, and your commitment to improve.")
		)
		notify.notify(
			[user],
			message.format(_(doc.escalation_level), frappe.format_value(when, {"fieldtype": "Datetime"})),
			EMPLOYEE_MEETING,
			doc.name,
			f"meeting_{status.lower().replace(' ', '_')}",
			f"meeting:{doc.name}:{status}:{when}",
		)
	return doc


def acknowledge(name: str, commitment: str, comments: str | None = None):
	emp = permissions.require_employee()
	doc = frappe.get_doc(EMPLOYEE_MEETING, name)
	if doc.employee != emp.name:
		frappe.throw(_("You can only acknowledge your own meetings."), frappe.PermissionError)
	if doc.status != Meeting.COMPLETED:
		frappe.throw(_("You can acknowledge the meeting after it has been held."))
	if doc.employee_acknowledged:
		frappe.throw(_("You already acknowledged this meeting."))
	doc.employee_commitment = _clean(commitment, _("Your commitment"), required=True)
	doc.employee_comments = _clean(comments, _("Comments"))
	doc.employee_acknowledged = 1
	doc.employee_acknowledged_on = now_datetime()
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	return doc


def verify(name: str, verified, remarks: str | None = None):
	doc = frappe.get_doc(EMPLOYEE_MEETING, name)
	ctx = _require_handle(doc)
	if doc.status != Meeting.COMPLETED:
		frappe.throw(_("Only a held meeting can be verified."))
	if doc.verification_status:
		frappe.throw(_("This meeting was already checked: {0}.").format(_(doc.verification_status)))
	if doc.conducted_by == ctx.user and cint(doc.level) < 3:
		frappe.throw(
			_("Someone other than the person who held the meeting must verify it."), frappe.PermissionError
		)
	verified = cint(verified)
	doc.verification_remarks = _clean(remarks, _("Verification remarks"), required=not verified)
	doc.verification_status = "Verified" if verified else "Not Verified"
	doc.verified_by = ctx.user
	doc.verified_on = now_datetime()
	if not verified:
		# it did not happen as recorded: it must be held (and recorded) again
		doc.status = Meeting.FOLLOW_UP
		doc.employee_acknowledged = 0
		doc.employee_acknowledged_on = None
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	return doc


# ---------------------------------------------------------------------------- views
def serialize(doc, user: str | None = None) -> dict:
	fields = (
		"name employee employee_name employee_image department designation escalation_level level threshold "
		"mistake_count total_points window_type window_start window_end required_by status scheduled_on "
		"meeting_date conducted_by remarks employee_acknowledged employee_acknowledged_on employee_commitment "
		"employee_comments verification_status verified_by verified_on verification_remarks closed_reason"
	).split()
	out = {f: doc.get(f) for f in fields}
	out["overdue"] = doc.status in Meeting.OPEN and getdate(doc.required_by) < getdate(today())
	return out
