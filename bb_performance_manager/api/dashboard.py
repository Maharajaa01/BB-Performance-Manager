"""Home screens: the employee dashboard and the management dashboard.

All numbers come from the services (ranking engine, counted-mistake rule); this module only
gathers them. Management figures cover the employees the caller manages.
"""

import frappe
from frappe.utils import add_days, cint, flt, get_datetime, getdate, now_datetime, today

from bb_performance_manager import permissions
from bb_performance_manager.constants import (
	EMPLOYEE_MEETING,
	EMPLOYEE_MISTAKE,
	GK_ALLOCATION,
	STAFF_REFERRAL,
	WORKLIST_ENTRY,
	Ack,
	Exam,
	Meeting,
	RecordStatus,
	Referral,
	Worklist,
)
from bb_performance_manager.services import exams, notify, periods, ranking
from bb_performance_manager.utils import get_settings


def _standing(period_type: str, employee: str | None):
	period = periods.period_for(period_type, today())
	status, rows = ranking.standings(period)
	ranked = [r for r in rows if r.ranked]
	mine = next((r for r in rows if employee and r.employee == employee), None)
	return {
		"period": period.as_dict(),
		"status": status,
		"rank": mine.rank if mine else None,
		"of": len(ranked),
		"points": mine.points if mine else 0,
		"mistakes": mine.mistakes if mine else 0,
		"exam_points": flt(mine.get("exam_points")) if mine else 0,
		"is_winner": bool(mine and mine.is_winner),
		"winners_count": sum(1 for r in ranked if r.is_winner),
		"podium": [
			{
				k: r.get(k)
				for k in ("employee", "employee_name", "image", "department", "points", "mistakes", "rank")
			}
			for r in ranked[:3]
		],
	}


@frappe.whitelist(methods=["GET"])
def employee() -> dict:
	emp = permissions.require_employee()
	settings = get_settings()
	month = periods.period_for(periods.MONTHLY, today())
	counted = {"employee": emp.name, "record_status": RecordStatus.ACTIVE}
	# same counting rule as the leaderboard, so the two can never disagree
	month_points, month_mistakes = ranking.mistake_totals(month, [emp.name]).get(emp.name, (0.0, 0))
	month_exam_points = exams.penalty_totals(month, [emp.name]).get(emp.name, 0.0)
	pending = frappe.get_all(
		EMPLOYEE_MISTAKE,
		filters={**counted, "acknowledgement_status": Ack.PENDING},
		fields=["name", "mistake", "mistake_title", "category", "points", "mistake_date", "acknowledgement_deadline"],
		order_by="acknowledgement_deadline asc",
		limit=5,
	)
	end_of_today = f"{today()} 23:59:59"
	tasks_base = [["employee", "=", emp.name]]
	now = now_datetime()
	exams_rows = []
	# Only tests the employee can still take: a Scheduled one whose window closed is about to
	# become Missed, an In Progress one past its deadline about to be auto-submitted.
	for r in frappe.get_all(
		GK_ALLOCATION,
		filters={"employee": emp.name, "status": ["in", (Exam.SCHEDULED, Exam.IN_PROGRESS)]},
		fields=[
			"name",
			"paper",
			"status",
			"window_start",
			"window_end",
			"deadline",
			"duration_minutes",
			"total_questions",
			"total_marks",
			"attempt_no",
		],
		order_by="window_start asc",
		limit=20,
	):
		if r.status == Exam.SCHEDULED and get_datetime(r.window_end) <= now:
			continue
		if r.status == Exam.IN_PROGRESS and r.deadline and exams.is_past_deadline(r.deadline, now):
			continue  # time is up; it is submitted when opened or by the job
		r["can_start"] = r.status == Exam.IN_PROGRESS or get_datetime(r.window_start) <= now
		exams_rows.append(r)
	exams_rows = exams_rows[:5]
	return {
		"employee": {k: emp.get(k) for k in ("name", "employee_name", "image", "department", "designation")},
		"kpi": _standing(periods.MONTHLY, emp.name) if cint(settings.enable_monthly_kpi) else None,
		"star": _standing(periods.WEEKLY, emp.name) if cint(settings.enable_star_performer) else None,
		"month": {
			"period": month.as_dict(),
			"mistakes": month_mistakes,
			"points": flt(month_points) + month_exam_points,
			"exam_points": month_exam_points,
		},
		"pending_acknowledgements": {
			"count": frappe.db.count(EMPLOYEE_MISTAKE, {**counted, "acknowledgement_status": Ack.PENDING}),
			"rows": pending,
		},
		"worklists": {
			"due_today": frappe.db.count(
				WORKLIST_ENTRY,
				[*tasks_base, ["status", "=", Worklist.PENDING], ["due_on", "<=", end_of_today]],
			),
			"pending": frappe.db.count(WORKLIST_ENTRY, [*tasks_base, ["status", "=", Worklist.PENDING]]),
			"sent_back": frappe.db.count(
				WORKLIST_ENTRY,
				[
					*tasks_base,
					["status", "=", Worklist.PENDING],
					["verification_status", "in", Worklist.SENT_BACK],
				],
			),
			"completed_this_month": frappe.db.count(
				WORKLIST_ENTRY,
				[
					*tasks_base,
					["status", "in", (Worklist.SUBMITTED, Worklist.COMPLETED)],
					["due_on", "between", [f"{month.start} 00:00:00", f"{month.end} 23:59:59"]],
				],
			),
		},
		"exams": exams_rows,
		"meetings_to_acknowledge": frappe.db.count(
			EMPLOYEE_MEETING, {"employee": emp.name, "status": Meeting.COMPLETED, "employee_acknowledged": 0}
		),
		"referrals": {
			s: frappe.db.count(STAFF_REFERRAL, {"referred_by": emp.name, "status": s}) for s in Referral.ALL
		},
		"notifications": notify.inbox(5),
		"server_now": now_datetime(),
	}


@frappe.whitelist(methods=["GET"])
def management() -> dict:
	ctx = permissions.require_management()
	scope = permissions.managed_employees()
	settings = get_settings()
	month = periods.period_for(periods.MONTHLY, today())

	def in_scope(filters: list, field: str = "employee") -> list:
		return [*filters, [field, "in", list(scope) or [""]]] if scope is not None else filters

	emp_filters = {"status": "Active"}
	if scope is not None:
		emp_filters["name"] = ["in", list(scope) or [""]]
	employee_count = frappe.db.count("Employee", emp_filters)

	params = {"start": month.start, "end": month.end}
	scope_sql = ""
	if scope is not None:
		params["scope"] = tuple(scope) or ("",)
		scope_sql = " and m.employee in %(scope)s"
	counted = ranking.counted_condition("m")
	by_dept = frappe.db.sql(
		f"""select ifnull(m.department, '') as department, count(*) as mistakes, sum(m.points) as points,
			count(distinct m.employee) as employees
		from `tab{EMPLOYEE_MISTAKE}` m
		where m.mistake_date between %(start)s and %(end)s and {counted}{scope_sql}
		group by m.department order by points desc""",
		params,
		as_dict=True,
	)
	by_category = frappe.db.sql(
		f"""select m.category, count(*) as mistakes, sum(m.points) as points
		from `tab{EMPLOYEE_MISTAKE}` m
		where m.mistake_date between %(start)s and %(end)s and {counted}{scope_sql}
		group by m.category order by mistakes desc""",
		params,
		as_dict=True,
	)
	by_day = {
		str(r.day): cint(r.mistakes)
		for r in frappe.db.sql(
			f"""select m.mistake_date as day, count(*) as mistakes
			from `tab{EMPLOYEE_MISTAKE}` m
			where m.mistake_date between %(start)s and %(end)s and {counted}{scope_sql}
			group by m.mistake_date""",
			params,
			as_dict=True,
		)
	}
	last = min(getdate(today()), month.end)
	trend = []
	d = month.start
	while d <= last:
		trend.append({"date": str(d), "mistakes": by_day.get(str(d), 0)})
		d = getdate(add_days(d, 1))
	highest = frappe.db.sql(
		f"""select m.employee, max(m.employee_name) as employee_name, max(m.employee_image) as image,
			max(m.department) as department, count(*) as mistakes, sum(m.points) as points
		from `tab{EMPLOYEE_MISTAKE}` m
		where m.mistake_date between %(start)s and %(end)s and {counted}{scope_sql}
		group by m.employee order by points desc, mistakes desc limit 5""",
		params,
		as_dict=True,
	)
	now = now_datetime()
	open_meetings = in_scope([["status", "in", Meeting.OPEN]])
	return {
		"month": month.as_dict(),
		"level": permissions.management_level(ctx),
		"totals": {
			"employees": employee_count,
			"mistakes": sum(cint(r.mistakes) for r in by_dept),
			"points": sum(flt(r.points) for r in by_dept),
			"pending_acknowledgements": frappe.db.count(
				EMPLOYEE_MISTAKE,
				in_scope(
					[
						["acknowledgement_status", "=", Ack.PENDING],
						["record_status", "=", RecordStatus.ACTIVE],
					]
				),
			),
			"open_disputes": frappe.db.count(
				EMPLOYEE_MISTAKE,
				in_scope(
					[
						["acknowledgement_status", "=", Ack.DISPUTED],
						["resolution_status", "is", "not set"],
						["record_status", "=", RecordStatus.ACTIVE],
					]
				),
			),
			"pending_meetings": frappe.db.count(EMPLOYEE_MEETING, open_meetings),
			"overdue_meetings": frappe.db.count(
				EMPLOYEE_MEETING, [*open_meetings, ["required_by", "<", today()]]
			),
			"pending_verification": frappe.db.count(
				WORKLIST_ENTRY,
				in_scope(
					[
						["status", "=", Worklist.SUBMITTED],
						["verification_status", "=", Worklist.PENDING_VERIFICATION],
					]
				),
			),
			"upcoming_tests": frappe.db.count(
				GK_ALLOCATION, in_scope([["status", "=", Exam.SCHEDULED], ["window_end", ">", now]])
			),
			"retest_due": frappe.db.count(GK_ALLOCATION, in_scope([["retest_due", "=", 1]])),
		},
		"departments": by_dept,
		"categories": by_category,
		"trend": trend,
		"highest": highest,
		"escalations": frappe.get_all(
			EMPLOYEE_MEETING,
			filters=open_meetings,
			fields=[
				"name",
				"employee",
				"employee_name",
				"employee_image",
				"escalation_level",
				"mistake_count",
				"required_by",
				"status",
			],
			order_by="required_by asc",
			limit=5,
		),
		"kpi": _standing(periods.MONTHLY, None) if cint(settings.enable_monthly_kpi) else None,
		"star": _standing(periods.WEEKLY, None) if cint(settings.enable_star_performer) else None,
	}
