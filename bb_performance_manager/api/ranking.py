"""KPI (monthly) and Star Performer (weekly) leaderboards, winner history and employee history.

Numbers come only from services/ranking.py. Visibility:
* Management sees every row.
* Employees see the podium, the period summary and their own row; the full table too when
  Settings > "Employees see" is "The full leaderboard".
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today

from bb_performance_manager import permissions
from bb_performance_manager.services import periods, ranking
from bb_performance_manager.services.periods import MONTHLY, WEEKLY
from bb_performance_manager.utils import get_settings

FULL = "The full leaderboard"
PAGE_MAX = 100


def _require_access():
	ctx = permissions.require_login()
	if not (ctx.employee or ctx.is_management):
		frappe.throw(_("Your login is not linked to an active employee record."), frappe.PermissionError)
	return ctx


def _period(period_type: str, year=None, month=None, date=None) -> periods.Period:
	if period_type not in (MONTHLY, WEEKLY):
		frappe.throw(_("Choose the monthly KPI or the weekly Star Performer."))
	settings = get_settings()
	if period_type == MONTHLY and not cint(settings.enable_monthly_kpi):
		frappe.throw(_("The monthly KPI leaderboard is switched off."))
	if period_type == WEEKLY and not cint(settings.enable_star_performer):
		frappe.throw(_("Star Performer is switched off."))
	if period_type == MONTHLY and year and month:
		if not (1 <= cint(month) <= 12 and 2000 <= cint(year) <= 2100):
			frappe.throw(_("Choose a valid month and year."))
		return periods.month(cint(year), cint(month))
	return periods.period_for(period_type, getdate(date) if date else today())


def _public(row, wins: dict) -> dict:
	return {
		"employee": row.employee,
		"employee_name": row.employee_name,
		"image": row.image,
		"department": row.department,
		"designation": row.designation,
		"points": row.points,
		"mistakes": row.mistakes,
		"exam_points": flt(row.get("exam_points")),
		"rank": row.rank,
		"ranked": bool(row.ranked),
		"is_winner": bool(row.is_winner),
		"wins": wins.get(row.employee, 0),
	}


@frappe.whitelist(methods=["GET"])
def leaderboard(
	period_type: str = MONTHLY,
	year=None,
	month=None,
	date: str | None = None,
	search: str | None = None,
	department: str | None = None,
	designation: str | None = None,
	limit=25,
	start=0,
) -> dict:
	"""``designation``: who is the star within one designation. The podium, ranks, summary and
	"me" are then for that designation only; ``overall_rank`` keeps the academy-wide rank."""
	ctx = _require_access()
	period = _period(period_type, year, month, date)
	status, rows = ranking.standings(period)
	wins = ranking.win_counts(period.period_type, [r.employee for r in rows])
	public = [_public(r, wins) for r in rows]
	designations = sorted({r["designation"] for r in public if r["designation"]})
	if designation:
		public = _rank_within([r for r in public if r["designation"] == designation])
	ranked = [r for r in public if r["ranked"]]

	full = ctx.is_management or get_settings().leaderboard_visibility == FULL
	me = next((r for r in public if ctx.employee and r["employee"] == ctx.employee.name), None)

	table = public if full else []
	if full and department:
		table = [r for r in table if r["department"] == department]
	if full and search:
		needle = search.strip().lower()
		table = [
			r
			for r in table
			if needle in (r["employee_name"] or "").lower() or needle in r["employee"].lower()
		]
	limit, start = min(max(cint(limit) or 25, 1), PAGE_MAX), max(cint(start), 0)

	rule = ranking.rule_text()
	if status == ranking.FINAL:
		rule = (
			frappe.db.get_value(
				ranking.RANKING,
				{"period_type": period.period_type, "period_start": period.start},
				"ranking_rule",
			)
			or rule
		)
	start_date = ranking.rankings_start()
	return {
		"period": period.as_dict(),
		"previous": periods.previous_period(period).as_dict(),
		"next": periods.next_period(period).as_dict() if period.end < getdate(today()) else None,
		"status": status,
		"final_after": str(ranking.final_after(period))
		if status in (ranking.LIVE, ranking.PROVISIONAL)
		else None,
		"rankings_start": str(start_date) if start_date else None,
		"rule": rule,
		"podium": ranked[:3],
		"winners_count": sum(1 for r in ranked if r["is_winner"]),
		"summary": {
			"ranked": len(ranked),
			"listed": len(public),
			"mistakes": sum(r["mistakes"] for r in public),
			"points": sum(r["points"] for r in public),
			"clean": sum(1 for r in ranked if not r["mistakes"]),
		},
		"me": me,
		"full_access": full,
		"rows": table[start : start + limit],
		"total": len(table),
		"departments": sorted({r["department"] for r in public if r["department"]}) if full else [],
		"designations": designations,
		"designation": designation or None,
	}


def _rank_within(group: list[dict]) -> list[dict]:
	"""Re-rank a subset by the overall order. Overall ranks already encode every tie-breaker, so
	competition ranking on them keeps ties shared (1, 1, 3) and the subset's rank 1s win."""
	for r in group:
		r["overall_rank"] = r["rank"]
	ranked = [r for r in group if r["ranked"]]
	for r in ranked:
		r["rank"] = 1 + sum(1 for o in ranked if o["overall_rank"] < r["overall_rank"])
		r["is_winner"] = r["rank"] == 1
	return group


@frappe.whitelist(methods=["GET"])
def winners(period_type: str = MONTHLY, year=None) -> dict:
	_require_access()
	_period(period_type)  # feature switch check
	return {"period_type": period_type, "rows": ranking.winners(period_type, cint(year) or None)}


@frappe.whitelist(methods=["GET"])
def employee_history(employee: str | None = None) -> dict:
	"""Win totals, months/weeks won and past ranks for one employee (default: the caller)."""
	ctx = _require_access()
	if not employee:
		employee = permissions.require_employee().name
	permissions.require_can_view(employee)
	emp = frappe.db.get_value(
		"Employee", employee, ["name", "employee_name", "image", "department", "designation"], as_dict=True
	)
	settings = get_settings()
	out = {"employee": emp, "own": bool(ctx.employee and ctx.employee.name == employee)}
	for key, period_type, enabled in (
		("kpi", MONTHLY, settings.enable_monthly_kpi),
		("star", WEEKLY, settings.enable_star_performer),
	):
		if not cint(enabled):
			out[key] = None
			continue
		current = periods.period_for(period_type, today())
		status, rows = ranking.standings(current)
		mine = next((r for r in rows if r.employee == employee), None)
		out[key] = {
			**ranking.employee_history(employee, period_type),
			"current": {
				"period": current.as_dict(),
				"status": status,
				"rank": mine.rank if mine else None,
				"of": sum(1 for r in rows if r.ranked),
				"points": mine.points if mine else 0,
				"mistakes": mine.mistakes if mine else 0,
				"exam_points": flt(mine.get("exam_points")) if mine else 0,
			},
			**_period_mistakes(employee, current),
		}
	return out


def _period_mistakes(employee: str, period: periods.Period) -> dict:
	"""The mistakes behind the period's points (same rule as the ranking), newest first, and a
	breakdown by mistake type, most points first."""
	from bb_performance_manager.constants import EMPLOYEE_MISTAKE
	from bb_performance_manager.services import mistakes

	names = frappe.db.sql_list(
		f"""select m.name from `tab{EMPLOYEE_MISTAKE}` m
		where m.employee = %(employee)s and m.mistake_date between %(start)s and %(end)s
			and {ranking.counted_condition("m")}""",
		{"employee": employee, "start": period.start, "end": period.end},
	)
	rows = (
		frappe.get_all(
			EMPLOYEE_MISTAKE,
			filters={"name": ["in", names]},
			fields=list(mistakes.EMPLOYEE_VIEW_FIELDS),
			order_by="mistake_date desc, creation desc",
			ignore_permissions=True,
		)
		if names
		else []
	)
	by_type: dict[str, dict] = {}
	for r in rows:
		t = by_type.setdefault(
			r.mistake,
			{"mistake": r.mistake, "category": r.category, "source_type": r.source_type, "count": 0, "points": 0.0},
		)
		t["count"] += 1
		t["points"] += flt(r.points)
	return {
		"mistake_list": rows,
		"mistake_types": sorted(by_type.values(), key=lambda t: (-t["points"], -t["count"], t["mistake"])),
	}


@frappe.whitelist(methods=["GET"])
def years() -> list[int]:
	"""Years that can be chosen in the period picker."""
	_require_access()
	start = ranking.rankings_start() or getdate(today())
	return list(range(getdate(today()).year, start.year - 1, -1))
