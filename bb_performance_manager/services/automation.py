"""The one scheduler entry point for EPMS.

Nothing runs unless Performance Management Settings > "Enable scheduled automation" is on.
Each step is isolated: it commits on success, rolls back and logs on failure, and the next step
still runs. Every step is idempotent, so a retried or overlapping run cannot duplicate records.
"""

import frappe

from bb_performance_manager.utils import setting_check


def _steps():
	from bb_performance_manager.services import attendance, escalation, exams, mistakes, ranking, worklists

	return (
		("Auto-acknowledge mistakes", mistakes.auto_acknowledge_due),
		("Worklists: generate, close missed, remind", worklists.run_due),
		("Attendance mistakes: create and reconcile", attendance.run),
		("GK tests: auto-submit, missed, reminders", exams.run_due),
		("Finalize KPI and Star Performer results", ranking.finalize_due),
		("Check meeting thresholds", escalation.sweep),
		("Remind about meetings", escalation.remind_due),
	)


def run():
	if not setting_check("enable_automation"):
		return {}
	results = {}
	for title, step in _steps():
		try:
			results[title] = step()
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"EPMS automation: {title} failed")
			results[title] = "failed"
	return results
