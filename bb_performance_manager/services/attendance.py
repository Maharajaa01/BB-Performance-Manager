"""Attendance mistakes from HRMS, with reconciliation.

Source data on this site (docs/CODEBASE_ANALYSIS.md, section 6)
-----------------------------------------------------------------
* Attendance: one submitted record per employee per day, created by BB HR from check-ins or
  marked by HR. ``late_entry`` / ``early_exit`` are never set here, so they are not used.
* Employee Checkin: the actual IN/OUT punches.
* Shifts: HRMS Shift Assignment / default shift; grace from the Shift Type.

Rules (Settings > Attendance mistakes; every rule is off until enabled)
-----------------------------------------------------------------------
Judged only for days that have ended, from the day each rule was switched on, and never on a
holiday (holiday list) or a day of approved leave.

* Absent: a submitted Attendance with status Absent.
* Half Day: a submitted Attendance with status Half Day.
* Late Arrival: Present, and the first IN is later than shift start + grace.
* Early Departure: Present, and the last punch is an OUT earlier than shift end - grace.
* Missing Attendance: a working day with no submitted Attendance and no approved leave.
Grace is the Shift Type's late-entry / early-exit grace, unless the rule has "Use own grace" on.
An employee with no shift, no IN, or no final OUT is not judged for late/early: there is
nothing reliable to compare.

Reconciliation
--------------
Every run re-evaluates the last *Re-check the last (days)* days. One mistake per employee,
day and condition (``auto_key = attendance:<employee>:<date>:<condition>``):
* condition now holds and no mistake yet: recorded;
* mistake exists but the condition no longer holds (attendance corrected, cancelled, or now
  marked): the mistake is withdrawn (cancelled by the system) with the reason;
* attendance was cancelled and amended and the condition still holds: the mistake now points
  at the amended record.
A rule that is switched off stops creating mistakes but does not withdraw existing ones.
"""

import datetime

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, getdate, today

from bb_performance_manager.constants import (
	EMPLOYEE_MISTAKE,
	MISTAKE_MASTER,
	AttendanceRule,
	RecordStatus,
	Source,
)
from bb_performance_manager.utils import get_settings


# ---------------------------------------------------------------------------- rules
def active_rules() -> dict[str, frappe._dict]:
	"""{condition: rule} for enabled rules whose mistake type is usable."""
	rules = {}
	for row in get_settings().get("attendance_rules") or []:
		if not cint(row.enabled) or row.condition not in AttendanceRule.ALL or not row.applies_from:
			continue
		m = frappe.db.get_value(MISTAKE_MASTER, row.mistake, ["is_active", "source_type"], as_dict=True)
		if not m or not m.is_active or m.source_type != Source.ATTENDANCE:
			frappe.log_error(
				title="EPMS: attendance rule skipped",
				message=f"Rule {row.condition}: mistake type {row.mistake!r} must be an active Attendance type.",
			)
			continue
		rules[row.condition] = frappe._dict(
			condition=row.condition,
			mistake=row.mistake,
			grace=cint(row.grace_minutes) if cint(row.own_grace) else None,
			applies_from=getdate(row.applies_from),
		)
	return rules


def auto_key(employee: str, d, condition: str) -> str:
	return f"attendance:{employee}:{getdate(d).isoformat()}:{condition}"


# ---------------------------------------------------------------------------- facts for one day
def _employees_on(d):
	return frappe.db.sql(
		"""select name, employee_name from `tabEmployee`
		where (date_of_joining is null or date_of_joining <= %(d)s)
			and (status = 'Active' or relieving_date >= %(d)s)
			and (relieving_date is null or relieving_date >= %(d)s)""",
		{"d": d},
		as_dict=True,
	)


def _shift(employee: str, d) -> frappe._dict | None:
	"""The HRMS shift starting on ``d`` (assignment or default), with grace minutes."""
	from hrms.hr.doctype.shift_assignment.shift_assignment import get_employee_shift

	try:
		details = get_employee_shift(
			employee,
			datetime.datetime.combine(d, datetime.time.min),
			consider_default_shift=True,
			next_shift_direction="forward",
		)
	except Exception:
		frappe.log_error(title="EPMS: shift lookup failed")
		return None
	if not details or not details.get("shift_type") or not details.get("start_datetime"):
		return None
	if getdate(details.start_datetime) != d:
		return None
	name = details.shift_type.get("name")
	grace = _shift_grace(name)
	return frappe._dict(
		name=name,
		start=get_datetime(details.start_datetime),
		end=get_datetime(details.end_datetime),
		late_grace=grace.late,
		early_grace=grace.early,
	)


def _shift_grace(shift_type: str) -> frappe._dict:
	"""Grace minutes from the Shift Type (HRMS's shift details omit them). Cached per request."""
	cache = getattr(frappe.local, "epms_shift_grace", None)
	if cache is None:
		cache = frappe.local.epms_shift_grace = {}
	if shift_type not in cache:
		row = (
			frappe.db.get_value(
				"Shift Type", shift_type, ["late_entry_grace_period", "early_exit_grace_period"], as_dict=True
			)
			or {}
		)
		cache[shift_type] = frappe._dict(
			late=cint(row.get("late_entry_grace_period")), early=cint(row.get("early_exit_grace_period"))
		)
	return cache[shift_type]


def _minutes(a, b) -> int:
	return int((get_datetime(a) - get_datetime(b)).total_seconds() // 60)


def evaluate_day(d, rules: dict, employees=None) -> dict:
	"""{(employee, condition): (source_doctype, source_name, description)} for day ``d``."""
	from bb_performance_manager.services.worklists import _holidays_on

	d = getdate(d)
	applicable = {c: r for c, r in rules.items() if r.applies_from <= d}
	if not applicable:
		return {}
	people = {e.name: e for e in _employees_on(d) if employees is None or e.name in employees}
	if not people:
		return {}
	names = tuple(people)
	att = {
		a.employee: a
		for a in frappe.db.sql(
			"""select name, employee, status, in_time, out_time from `tabAttendance`
			where attendance_date = %(d)s and docstatus = 1 and employee in %(e)s""",
			{"d": d, "e": names},
			as_dict=True,
		)
	}
	punches = {}
	if AttendanceRule.LATE in applicable or AttendanceRule.EARLY in applicable:
		for p in frappe.db.sql(
			"""select employee, log_type, time from `tabEmployee Checkin`
			where employee in %(e)s and time between %(s)s and %(t)s order by time, creation""",
			{"e": names, "s": f"{d} 00:00:00", "t": f"{d} 23:59:59.999999"},
			as_dict=True,
		):
			punches.setdefault(p.employee, []).append(p)
	on_leave = set(
		frappe.db.sql_list(
			"""select employee from `tabLeave Application`
			where docstatus = 1 and status = 'Approved' and employee in %(e)s
				and from_date <= %(d)s and to_date >= %(d)s""",
			{"e": names, "d": d},
		)
	)
	holiday = _holidays_on(d, names)
	date_label = frappe.format_value(d, {"fieldtype": "Date"})

	out = {}
	for emp in names:
		if emp in holiday or emp in on_leave:
			continue
		a = att.get(emp)
		if not a:
			if AttendanceRule.MISSING in applicable:
				out[(emp, AttendanceRule.MISSING)] = (
					"Employee",
					emp,
					_("No attendance was marked for {0}, a working day.").format(date_label),
				)
			continue
		if a.status == "Absent" and AttendanceRule.ABSENT in applicable:
			out[(emp, AttendanceRule.ABSENT)] = (
				"Attendance",
				a.name,
				_("Marked absent on {0}.").format(date_label),
			)
		elif a.status == "Half Day" and AttendanceRule.HALF_DAY in applicable:
			out[(emp, AttendanceRule.HALF_DAY)] = (
				"Attendance",
				a.name,
				_("Half day on {0}.").format(date_label),
			)
		elif a.status == "Present" and (
			AttendanceRule.LATE in applicable or AttendanceRule.EARLY in applicable
		):
			logs = punches.get(emp, [])
			first_in = next((p.time for p in logs if p.log_type == "IN"), None) or a.in_time
			last_out = (
				logs[-1].time if logs and logs[-1].log_type == "OUT" else (None if logs else a.out_time)
			)
			shift = _shift(emp, d) if (first_in or last_out) else None
			if not shift:
				continue
			late_rule = applicable.get(AttendanceRule.LATE)
			if late_rule and first_in:
				grace = shift.late_grace if late_rule.grace is None else late_rule.grace
				late = _minutes(first_in, shift.start)
				if late > grace:
					out[(emp, AttendanceRule.LATE)] = (
						"Attendance",
						a.name,
						_(
							"Arrived {0} minutes after the shift start ({1}) on {2}; {3} minutes' grace."
						).format(late, shift.start.strftime("%H:%M"), date_label, grace),
					)
			early_rule = applicable.get(AttendanceRule.EARLY)
			if early_rule and last_out:
				grace = shift.early_grace if early_rule.grace is None else early_rule.grace
				early = _minutes(shift.end, last_out)
				if early > grace:
					out[(emp, AttendanceRule.EARLY)] = (
						"Attendance",
						a.name,
						_("Left {0} minutes before the shift end ({1}) on {2}; {3} minutes' grace.").format(
							early, shift.end.strftime("%H:%M"), date_label, grace
						),
					)
	return out


# ---------------------------------------------------------------------------- reconcile
def window(as_of=None) -> list[datetime.date]:
	"""Finished days to evaluate, oldest first."""
	end = getdate(add_days(as_of or today(), -1))
	days = max(cint(get_settings().attendance_lookback_days), 1)
	return [getdate(add_days(end, -i)) for i in range(days - 1, -1, -1)]


def run(as_of=None, employees=None) -> dict:
	"""Scheduler step: create, withdraw and re-point attendance mistakes for the window."""
	from bb_performance_manager.services import mistakes

	rules = active_rules()
	summary = {"created": 0, "withdrawn": 0, "repointed": 0}
	if not rules:
		return summary
	days = [d for d in window(as_of) if d >= min(r.applies_from for r in rules.values())]
	for d in days:
		found = evaluate_day(d, rules, employees)

		existing = frappe.get_all(
			EMPLOYEE_MISTAKE,
			filters={
				"source_type": Source.ATTENDANCE,
				"mistake_date": d,
				"record_status": RecordStatus.ACTIVE,
				**({"employee": ["in", list(employees)]} if employees is not None else {}),
			},
			fields=["name", "employee", "auto_key", "source_doctype", "source_name"],
		)
		by_key = {m.auto_key: m for m in existing if m.auto_key}
		for m in existing:
			condition = (m.auto_key or "").rsplit(":", 1)[-1]
			rule = rules.get(condition)
			if not rule or d < rule.applies_from:
				continue  # rule switched off (or re-enabled later): leave existing mistakes alone
			hit = found.get((m.employee, condition))
			if not hit:
				doc = frappe.get_doc(EMPLOYEE_MISTAKE, m.name)
				if mistakes.withdraw_automatic(doc, _withdraw_reason(m, condition, d)):
					summary["withdrawn"] += 1
			elif (hit[0], hit[1]) != (m.source_doctype, m.source_name):
				doc = frappe.get_doc(EMPLOYEE_MISTAKE, m.name)
				doc.source_doctype, doc.source_name = hit[0], hit[1]
				doc.flags.epms_service = True
				doc.save(ignore_permissions=True)
				summary["repointed"] += 1

		for (emp, condition), (src_dt, src_name, description) in found.items():
			key = auto_key(emp, d, condition)
			if key in by_key:
				continue
			_doc, created = mistakes.record_automatic(
				employee=emp,
				mistake=rules[condition].mistake,
				mistake_date=d,
				auto_key=key,
				source_type=Source.ATTENDANCE,
				source_doctype=src_dt,
				source_name=src_name,
				description=description,
			)
			summary["created"] += 1 if created else 0
	return summary


def _withdraw_reason(m, condition, d) -> str:
	now = frappe.db.get_value(
		"Attendance",
		{"employee": m.employee, "attendance_date": d, "docstatus": 1},
		["name", "status"],
		as_dict=True,
	)
	if (
		m.source_doctype == "Attendance"
		and frappe.db.get_value("Attendance", m.source_name, "docstatus") == 2
	):
		if now:
			return _("The attendance was cancelled and re-marked as {0}; {1} no longer applies.").format(
				_(now.status), _(condition)
			)
		return _("The attendance record {0} was cancelled.").format(m.source_name)
	if condition == AttendanceRule.MISSING and now:
		return _("Attendance has since been marked ({0}).").format(_(now.status))
	if now:
		return _("The attendance was corrected; {0} no longer applies (now {1}).").format(
			_(condition), _(now.status)
		)
	return _(
		"{0} no longer applies: the day is now a holiday or approved leave, or the record changed."
	).format(_(condition))
