"""The one performance calculation engine. Every total, rank and winner comes from here.

Ranking rule
------------
1. Lowest total penalty points: counted mistakes' points plus GK test penalty points (wrong
   answers of first attempts, see services/exams.py; retests add none).
2. The tie-breakers chosen in settings, in order (default: fewer mistakes).
3. Still tied: the rank is shared (competition ranking 1, 1, 3). Every rank-1 employee wins.

Which mistakes count
--------------------
Active records dated inside the period, except resolution *Withdrawn*. Disputed mistakes without
a resolution count while *Count disputed mistakes until they are resolved* is on (the default).
"Points Reduced" mistakes count with their reduced points.

Who is ranked
-------------
Employees employed for at least one day of the period (joining and relieving dates), active or
relieved during it, outside the excluded departments. Those employed fewer than *Minimum days
employed in the period* are listed but not ranked. Employees with no mistakes are included.

Live and final
--------------
The current period, and a finished one still inside *Results become final after (days)*, are
computed live from mistakes. After that, ``finalize`` writes one Performance Ranking row per
employee; from then on that period is read from those rows and never changes, whatever happens to
settings or masters. Periods ending before *Rankings start on* are never ranked.

Queries are set-based (one aggregate per period), never one query per employee.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, now_datetime, today

from bb_performance_manager.constants import EMPLOYEE_MISTAKE, Ack, RecordStatus, Resolution
from bb_performance_manager.services import periods
from bb_performance_manager.services.periods import MONTHLY, WEEKLY, Period
from bb_performance_manager.utils import get_settings

RANKING = "Performance Ranking"

LIVE = "Live"
PROVISIONAL = "Provisional"
FINAL = "Final"
NOT_RANKED = "Not ranked"  # before "Rankings start on"


# ---------------------------------------------------------------------------- counted mistakes
def counted_condition(alias: str = "m", count_disputed: bool | None = None) -> str:
	"""SQL for the mistakes that count toward rankings (and escalation)."""
	if count_disputed is None:
		count_disputed = bool(cint(get_settings().count_disputed_mistakes))
	parts = [
		f"{alias}.record_status = {frappe.db.escape(RecordStatus.ACTIVE)}",
		f"ifnull({alias}.resolution_status, '') != {frappe.db.escape(Resolution.WITHDRAWN)}",
	]
	if not count_disputed:
		parts.append(
			f"not ({alias}.acknowledgement_status = {frappe.db.escape(Ack.DISPUTED)}"
			f" and ifnull({alias}.resolution_status, '') = '')"
		)
	return " and ".join(parts)


def mistake_totals(period: Period, employees=None) -> dict[str, tuple[float, int]]:
	"""{employee: (points, mistakes)} for counted mistakes in ``period``."""
	params = {"start": period.start, "end": period.end}
	extra = ""
	if employees is not None:
		if not employees:
			return {}
		params["employees"] = tuple(employees)
		extra = " and m.employee in %(employees)s"
	rows = frappe.db.sql(
		f"""select m.employee, sum(m.points), count(*)
		from `tab{EMPLOYEE_MISTAKE}` m
		where m.mistake_date between %(start)s and %(end)s and {counted_condition("m")}{extra}
		group by m.employee""",
		params,
	)
	return {r[0]: (flt(r[1]), cint(r[2])) for r in rows}


# ---------------------------------------------------------------------------- eligibility
def excluded_departments() -> set[str]:
	return {r.department for r in get_settings().get("excluded_departments") or [] if r.department}


def eligible_employees(period: Period, only=None) -> list[frappe._dict]:
	"""Employees employed during ``period`` outside excluded departments, with days employed."""
	params = {"start": period.start, "end": period.end}
	conditions = [
		"(e.date_of_joining is null or e.date_of_joining <= %(end)s)",
		"(e.relieving_date is null or e.relieving_date >= %(start)s)",
		"(e.status = 'Active' or e.relieving_date is not null)",
	]
	excluded = excluded_departments()
	if excluded:
		params["excluded"] = tuple(sorted(excluded))
		conditions.append("(e.department is null or e.department not in %(excluded)s)")
	if only is not None:
		if not only:
			return []
		params["only"] = tuple(only)
		conditions.append("e.name in %(only)s")
	rows = frappe.db.sql(
		f"""select e.name as employee, e.employee_name, e.image, e.department, e.designation,
			e.date_of_joining, e.relieving_date
		from `tabEmployee` e where {" and ".join(conditions)}
		order by e.employee_name""",
		params,
		as_dict=True,
	)
	for r in rows:
		r.days = periods.overlap_days(period, r.date_of_joining, r.relieving_date)
	return rows


# ---------------------------------------------------------------------------- tie-breakers
def _fewer_mistakes(period, rows):
	return {r.employee: r.mistakes for r in rows}


# name -> function(period, rows) returning {employee: value}; lower values rank higher.
# A breaker with no data for an employee counts as 0 for them.
def _worklists_on_time(period, rows):
	from bb_performance_manager.services import worklists

	return worklists.on_time_counts(period, rows)


def _gk_average(period, rows):
	from bb_performance_manager.services import exams

	return exams.average_percentages(period, rows)


TIE_BREAKERS = {
	"Fewer mistakes": _fewer_mistakes,
	"More worklists on time": _worklists_on_time,
	"Higher GK exam average": _gk_average,
}


def register_tie_breaker(name: str, fn):
	TIE_BREAKERS[name] = fn


def tie_breaker_chain() -> list[str]:
	s = get_settings()
	return [t for t in (s.tie_breaker_1, s.tie_breaker_2, s.tie_breaker_3) if t]


def rule_text(chain=None) -> str:
	chain = tie_breaker_chain() if chain is None else chain
	names = {
		"Fewer mistakes": _("fewer mistakes"),
		"Higher GK exam average": _("a higher GK exam average"),
		"More worklists on time": _("more worklists done on time"),
	}
	steps = [names.get(c, c) for c in chain]
	if steps:
		return _("Fewest penalty points wins. Ties go to {0}, then share the rank.").format(
			_(", then ").join(steps)
		)
	return _("Fewest penalty points wins. Ties share the rank.")


# ---------------------------------------------------------------------------- compute
def compute(period: Period, only=None) -> list[frappe._dict]:
	"""Live standings for ``period``: ranked rows first (best first), then unranked ones."""
	rows = eligible_employees(period, only)
	from bb_performance_manager.services import exams

	employees = [r.employee for r in rows]
	totals = mistake_totals(period, employees)
	exam_points = exams.penalty_totals(period, employees)
	minimum = cint(get_settings().minimum_days_in_period)
	for r in rows:
		mistake_points, r.mistakes = totals.get(r.employee, (0.0, 0))
		r.exam_points = exam_points.get(r.employee, 0.0)
		r.points = flt(mistake_points) + r.exam_points
		r.ranked = r.days >= max(minimum, 1)
		r.rank = None
		r.is_winner = False

	ranked = [r for r in rows if r.ranked]
	chain = tie_breaker_chain()
	values = [TIE_BREAKERS.get(name, lambda p, rs: {})(period, ranked) for name in chain]
	for r in ranked:
		r.sort_key = (r.points, *[v.get(r.employee, 0) for v in values])
	ranked.sort(key=lambda r: (r.sort_key, (r.employee_name or "").lower()))
	for i, r in enumerate(ranked):
		r.rank = 1 if i == 0 else (ranked[i - 1].rank if r.sort_key == ranked[i - 1].sort_key else i + 1)
		r.is_winner = r.rank == 1
	unranked = sorted(
		(r for r in rows if not r.ranked), key=lambda r: (r.points, (r.employee_name or "").lower())
	)
	for r in rows:
		r.pop("sort_key", None)
		r.pop("date_of_joining", None)
		r.pop("relieving_date", None)
	return ranked + unranked


# ---------------------------------------------------------------------------- status & history
def rankings_start():
	start = get_settings().rankings_start_date
	return getdate(start) if start else None


def is_finalized(period: Period) -> bool:
	return bool(frappe.db.exists(RANKING, {"period_type": period.period_type, "period_start": period.start}))


def status_of(period: Period) -> str:
	# saved history always shows, even if "Rankings start on" is later moved past it
	if is_finalized(period):
		return FINAL
	start = rankings_start()
	if start and period.end < start:
		return NOT_RANKED
	if period.end >= getdate(today()):
		return LIVE
	return PROVISIONAL


def final_after(period: Period):
	"""The first day on which ``period`` may be finalized."""
	days = cint(get_settings().results_final_after_days)
	return add_days(period.end, max(days, 0) + 1)


def snapshot_rows(period: Period) -> list[frappe._dict]:
	rows = frappe.get_all(
		RANKING,
		filters={"period_type": period.period_type, "period_start": period.start},
		fields=[
			"employee",
			"employee_name",
			"department",
			"designation",
			"points",
			"mistakes",
			"exam_points",
			"rank",
			"ranked",
			"is_winner",
		],
		order_by="ranked desc, rank asc, points asc, employee_name asc",
		ignore_permissions=True,
	)
	images = dict(
		frappe.get_all(
			"Employee",
			filters={"name": ["in", [r.employee for r in rows] or [""]]},
			fields=["name", "image"],
			as_list=True,
			ignore_permissions=True,
		)
	)
	for r in rows:
		r.image = images.get(r.employee)
		r.ranked = bool(r.ranked)
		r.is_winner = bool(r.is_winner)
		r.rank = r.rank if r.ranked else None
	return rows


def standings(period: Period) -> tuple[str, list[frappe._dict]]:
	"""(status, rows) for any period: saved history when final, live otherwise."""
	status = status_of(period)
	if status == NOT_RANKED:
		return status, []
	if status == FINAL:
		return status, snapshot_rows(period)
	return status, compute(period)


def finalize(period: Period, force: bool = False) -> int:
	"""Save ``period``'s standings to history once. Returns rows written (0 if already saved or not due)."""
	if is_finalized(period):
		return 0
	start = rankings_start()
	if start and period.end < start:
		return 0
	if not force and getdate(today()) < getdate(final_after(period)):
		return 0
	rows = compute(period)
	ranked_count = sum(1 for r in rows if r.ranked)
	rule = rule_text()
	stamp = now_datetime()
	for r in rows:
		frappe.get_doc(
			{
				"doctype": RANKING,
				"period_type": period.period_type,
				"period_start": period.start,
				"period_end": period.end,
				"employee": r.employee,
				"employee_name": r.employee_name,
				"department": r.department,
				"designation": r.designation,
				"ranked": 1 if r.ranked else 0,
				"rank": r.rank or 0,
				"is_winner": 1 if r.is_winner else 0,
				"points": r.points,
				"mistakes": r.mistakes,
				"exam_points": r.exam_points,
				"eligible_count": ranked_count,
				"ranking_rule": rule,
				"ranking_key": f"{period.key}:{r.employee}",
				"finalized_on": stamp,
			}
		).insert(ignore_permissions=True)
	return len(rows)


LOOKBACK = {MONTHLY: 3, WEEKLY: 6}


def finalize_due() -> dict:
	"""Scheduler step: save every finished, settled period not yet saved (looking back a few periods)."""
	s = get_settings()
	enabled = {MONTHLY: cint(s.enable_monthly_kpi), WEEKLY: cint(s.enable_star_performer)}
	written = {}
	for period_type, on in enabled.items():
		if not on:
			continue
		period = periods.previous_period(periods.period_for(period_type, today()))
		count = 0
		for _i in range(LOOKBACK[period_type]):
			count += finalize(period)
			period = periods.previous_period(period)
		written[period_type] = count
	return written


def win_counts(period_type: str, employees=None) -> dict[str, int]:
	filters = {"period_type": period_type, "is_winner": 1}
	if employees is not None:
		filters["employee"] = ["in", list(employees) or [""]]
	rows = frappe.get_all(
		RANKING,
		filters=filters,
		fields=["employee", {"COUNT": "*", "as": "wins"}],
		group_by="employee",
		ignore_permissions=True,
	)
	return {r.employee: cint(r.wins) for r in rows}


def winners(period_type: str, year: int | None = None, limit: int = 60) -> list[dict]:
	"""Saved winners, newest period first: [{period, winners: [...]}]."""
	filters = {"period_type": period_type, "is_winner": 1}
	if year:
		filters["period_start"] = ["between", [f"{int(year)}-01-01", f"{int(year)}-12-31"]]
	rows = frappe.get_all(
		RANKING,
		filters=filters,
		fields=[
			"period_start",
			"period_end",
			"employee",
			"employee_name",
			"department",
			"points",
			"mistakes",
		],
		order_by="period_start desc, employee_name asc",
		limit=limit * 5,
		ignore_permissions=True,
	)
	images = dict(
		frappe.get_all(
			"Employee",
			filters={"name": ["in", list({r.employee for r in rows}) or [""]]},
			fields=["name", "image"],
			as_list=True,
			ignore_permissions=True,
		)
	)
	out, index = [], {}
	for r in rows:
		key = str(r.period_start)
		if key not in index:
			if len(out) >= limit:
				break
			p = Period(period_type, getdate(r.period_start), getdate(r.period_end))
			index[key] = {"period": p.as_dict(), "winners": []}
			out.append(index[key])
		r.image = images.get(r.employee)
		index[key]["winners"].append(r)
	return out


def employee_history(employee: str, period_type: str, limit: int = 24) -> dict:
	"""Saved standings of one employee, newest first, with win totals."""
	rows = frappe.get_all(
		RANKING,
		filters={"period_type": period_type, "employee": employee},
		fields=[
			"period_start",
			"period_end",
			"rank",
			"ranked",
			"is_winner",
			"points",
			"mistakes",
			"exam_points",
			"eligible_count",
		],
		order_by="period_start desc",
		limit=cint(limit) or 24,
		ignore_permissions=True,
	)
	history = []
	for r in rows:
		p = Period(period_type, getdate(r.period_start), getdate(r.period_end))
		history.append(
			{
				"period": p.as_dict(),
				"rank": r.rank if r.ranked else None,
				"ranked": bool(r.ranked),
				"is_winner": bool(r.is_winner),
				"points": flt(r.points),
				"mistakes": cint(r.mistakes),
				"exam_points": flt(r.exam_points),
				"of": cint(r.eligible_count),
			}
		)
	wins = win_counts(period_type, [employee]).get(employee, 0)
	return {"wins": wins, "periods_won": [h["period"] for h in history if h["is_winner"]], "history": history}
