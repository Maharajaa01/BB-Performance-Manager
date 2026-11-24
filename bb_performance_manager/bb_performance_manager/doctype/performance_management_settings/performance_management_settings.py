# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from bb_performance_manager.constants import WEEKDAYS


class PerformanceManagementSettings(Document):
	def validate(self):
		self.validate_positive()
		self.validate_thresholds()
		self.validate_week()
		self.validate_tie_breakers()
		self.validate_departments()
		self.validate_attendance_rules()

	def validate_positive(self):
		for fieldname in ("acknowledgement_period_hours", "meeting_due_days", "default_test_minutes"):
			if (self.get(fieldname) or 0) <= 0:
				frappe.throw(_("{0} must be greater than zero.").format(_(self.meta.get_label(fieldname))))
		if not 1 <= (self.monthly_deadline_day or 0) <= 31:
			frappe.throw(_("Monthly worklists due on day must be between 1 and 31."))

	def validate_thresholds(self):
		levels = (self.manager_threshold or 0, self.senior_manager_threshold or 0, self.md_threshold or 0)
		if min(levels) <= 0:
			frappe.throw(_("Every meeting threshold must be at least 1."))
		if not levels[0] < levels[1] < levels[2]:
			frappe.throw(
				_(
					"Meeting thresholds must increase: Manager ({0}) < Senior Manager ({1}) < Managing Director ({2})."
				).format(*levels)
			)

	def validate_week(self):
		if self.week_start_day not in WEEKDAYS or self.week_end_day not in WEEKDAYS:
			frappe.throw(_("Choose a start and end day for the Star Performer week."))
		if self.week_start_day == self.week_end_day:
			frappe.throw(_("The Star Performer week must span more than one day."))

	def validate_tie_breakers(self):
		chosen = [t for t in (self.tie_breaker_1, self.tie_breaker_2, self.tie_breaker_3) if t]
		if len(chosen) != len(set(chosen)):
			frappe.throw(_("Each tie-breaker can be used only once."))

	def validate_departments(self):
		seen = set()
		for row in self.excluded_departments:
			if row.department in seen:
				frappe.throw(
					_("{0} is listed twice under departments left out of rankings.").format(row.department)
				)
			seen.add(row.department)

	def validate_attendance_rules(self):
		from frappe.utils import today

		from bb_performance_manager.constants import MISTAKE_MASTER, Source

		before = self.get_doc_before_save()
		was_enabled = {
			r.condition for r in (before.get("attendance_rules") if before else []) or [] if r.enabled
		}
		seen = set()
		for row in self.attendance_rules:
			if row.condition in seen:
				frappe.throw(_("Row {0}: there is already a rule for {1}.").format(row.idx, _(row.condition)))
			seen.add(row.condition)
			if frappe.db.get_value(MISTAKE_MASTER, row.mistake, "source_type") != Source.ATTENDANCE:
				frappe.throw(
					_("Row {0}: {1} is not an Attendance mistake type.").format(row.idx, row.mistake)
				)
			# a rule judges days from when it is switched on, never earlier ones
			if row.enabled and (row.condition not in was_enabled or not row.applies_from):
				row.applies_from = today()

	def on_update(self):
		from bb_performance_manager import permissions

		permissions.clear_context_cache()
