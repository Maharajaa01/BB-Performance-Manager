"""Month and week windows for KPI (monthly) and Star Performer (weekly).

Pure date arithmetic on site-local dates; the settings-aware wrappers sit at the bottom.

Week rule: a week runs from the configured start day to the configured end day, inclusive.
With Monday-Saturday, Sunday belongs to no week; asking for "the week of" a Sunday returns the
week that just ended, which is what a leaderboard should show on that day.
"""

import calendar
import datetime

from frappe.utils import getdate

from bb_performance_manager.constants import WEEKDAYS

MONTHLY = "Monthly"
WEEKLY = "Weekly"
PERIOD_TYPES = (MONTHLY, WEEKLY)


class Period:
	__slots__ = ("end", "period_type", "start")

	def __init__(self, period_type: str, start: datetime.date, end: datetime.date):
		self.period_type, self.start, self.end = period_type, start, end

	@property
	def key(self) -> str:
		return f"{self.period_type}:{self.start.isoformat()}"

	@property
	def days(self) -> int:
		return (self.end - self.start).days + 1

	def contains(self, d) -> bool:
		return self.start <= getdate(d) <= self.end

	def label(self) -> str:
		if self.period_type == MONTHLY:
			return self.start.strftime("%B %Y")
		if self.start.year == self.end.year:
			return f"{self.start.day} {self.start:%b} – {self.end.day} {self.end:%b} {self.end.year}"  # noqa: RUF001 (en dash for ranges)
		return f"{self.start.day} {self.start:%b} {self.start.year} – {self.end.day} {self.end:%b} {self.end.year}"  # noqa: RUF001

	def as_dict(self) -> dict:
		return {
			"period_type": self.period_type,
			"start": self.start.isoformat(),
			"end": self.end.isoformat(),
			"label": self.label(),
			"key": self.key,
		}

	def __eq__(self, other):
		return isinstance(other, Period) and (self.period_type, self.start, self.end) == (
			other.period_type,
			other.start,
			other.end,
		)

	def __repr__(self):
		return f"Period({self.period_type}, {self.start}, {self.end})"


# ---------------------------------------------------------------------------- pure rules
def month_of(d) -> Period:
	d = getdate(d)
	last = calendar.monthrange(d.year, d.month)[1]
	return Period(MONTHLY, d.replace(day=1), d.replace(day=last))


def month(year: int, month_no: int) -> Period:
	return month_of(datetime.date(int(year), int(month_no), 1))


def week_span(start_day: str, end_day: str) -> int:
	"""Days from start to end, inclusive (Monday-Saturday -> 6)."""
	return (WEEKDAYS.index(end_day) - WEEKDAYS.index(start_day)) % 7 + 1


def week_of(d, start_day: str = "Monday", end_day: str = "Saturday") -> Period:
	"""The week containing ``d``, or the one that just ended when ``d`` falls between weeks."""
	d = getdate(d)
	back = (d.weekday() - WEEKDAYS.index(start_day)) % 7
	start = d - datetime.timedelta(days=back)
	return Period(WEEKLY, start, start + datetime.timedelta(days=week_span(start_day, end_day) - 1))


def previous(period: Period, start_day: str = "Monday", end_day: str = "Saturday") -> Period:
	if period.period_type == MONTHLY:
		return month_of(period.start - datetime.timedelta(days=1))
	return week_of(period.start - datetime.timedelta(days=7), start_day, end_day)


def overlap_days(period: Period, joined=None, relieved=None) -> int:
	"""Days of ``period`` an employee was employed (0 when none)."""
	start = max(period.start, getdate(joined)) if joined else period.start
	end = min(period.end, getdate(relieved)) if relieved else period.end
	return max((end - start).days + 1, 0)


# ---------------------------------------------------------------------------- settings-aware
def week_days() -> tuple[str, str]:
	from bb_performance_manager.utils import get_settings

	s = get_settings()
	start = s.week_start_day if s.week_start_day in WEEKDAYS else "Monday"
	end = s.week_end_day if s.week_end_day in WEEKDAYS else "Saturday"
	return start, end


def period_for(period_type: str, d) -> Period:
	if period_type == MONTHLY:
		return month_of(d)
	if period_type == WEEKLY:
		return week_of(d, *week_days())
	raise ValueError(f"Unknown period type {period_type!r}")


def previous_period(period: Period) -> Period:
	return previous(period, *week_days())


def next_period(period: Period) -> Period:
	"""The period after ``period`` (for a week: the next start day, skipping any gap days)."""
	if period.period_type == MONTHLY:
		return month_of(period.end + datetime.timedelta(days=1))
	start_day, end_day = week_days()
	return week_of(period.start + datetime.timedelta(days=7), start_day, end_day)
