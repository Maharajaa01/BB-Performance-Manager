"""Install / migrate setup. Safe to run any number of times.

``sync()`` is the live-site entry point: it syncs only this app's DocTypes and then runs setup,
without the full ``bench migrate`` (which re-runs every other app's hooks on production):

    bench --site bbacademy-erp.dreamtechsolution.com execute bb_performance_manager.setup.install.sync
"""

import frappe

from bb_performance_manager.constants import (
	DEFAULT_CATEGORIES,
	MANAGEMENT_ROLES,
	MISTAKE_CATEGORY,
	SETTINGS,
)

APP = "bb_performance_manager"

# Settings filled only while they have never been set, so admin changes survive migrations.
SETTINGS_DEFAULTS = {
	"default_mistake_points": 1,
	"duplicate_window_minutes": 2,
	"acknowledgement_period_hours": 24,
	"tie_breaker_1": "Fewer mistakes",
	"minimum_days_in_period": 0,
	"week_start_day": "Monday",
	"week_end_day": "Saturday",
	"manager_threshold": 3,
	"senior_manager_threshold": 5,
	"md_threshold": 10,
	"escalation_window": "Calendar month",
	"meeting_due_days": 3,
	"meeting_reminder_days": 1,
	"daily_deadline_time": "23:59:00",
	"weekly_deadline_day": "Saturday",
	"monthly_deadline_day": 31,
	"rework_days": 1,
	"default_test_minutes": 30,
	"default_question_seconds": 60,
	"gk_wrong_answer_points": 1,
	"gk_missed_test_points": 10,
	"gk_missed_retest_points": 20,
	"result_visibility": "Right after submitting",
	"results_final_after_days": 3,
	"leaderboard_visibility": "Top three and their own rank",
	"attendance_lookback_days": 7,
	"referral_daily_limit": 10,
}

# Filled once, at the first install or sync: no period ending earlier is ever ranked, so months
# before the system existed cannot produce zero-mistake "winners".
DATE_DEFAULTS = ("rankings_start_date",)

# Check fields: a stored 0 is a real choice, so these are filled only when the field was never saved.
CHECK_DEFAULTS = {
	"enable_automation": 0,
	"managers_see_all": 1,
	"allow_points_override": 1,
	"enable_auto_acknowledgement": 1,
	"enable_monthly_kpi": 1,
	"enable_star_performer": 1,
	"count_disputed_mistakes": 1,
	"auto_missed_worklist_mistake": 1,
	"worklist_verification_default": 1,
	"show_answer_review": 1,
}


def after_install():
	setup()


def after_migrate():
	setup()


def sync():
	"""Sync this app's schema and run setup, touching nothing that belongs to other apps."""
	from frappe.model.sync import sync_for

	sync_for(APP, force=False, reset_permissions=False)
	setup()
	sync_scheduled_jobs()
	frappe.db.commit()
	frappe.clear_cache(doctype=SETTINGS)
	print("bb_performance_manager: schema synced and setup complete")


def sync_scheduled_jobs():
	"""Create/update the Scheduled Job Types for *this app's* hooks only.

	``bench migrate`` does this for every app; Frappe's ``sync_jobs`` would also delete other
	apps' job rows it considers stale, so the app-only sync uses ``insert_events`` alone.
	"""
	from frappe.core.doctype.scheduled_job_type.scheduled_job_type import insert_events

	insert_events(frappe.get_hooks("scheduler_events", app_name=APP) or {})


def setup():
	create_roles()
	set_default_settings()
	create_default_categories()
	create_default_mistake_types()
	create_default_attendance_rules()
	create_default_referral_reviewers()
	create_indexes()


def create_roles():
	"""The management roles normally come from bbhelp_desk; create them only on a site without it."""
	for role in MANAGEMENT_ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
				ignore_permissions=True
			)


def set_default_settings():
	for fieldname, value in SETTINGS_DEFAULTS.items():
		# Read the raw row: get_single_value casts a missing Time/Int to a non-empty default.
		# Only never-saved fields are filled; a stored 0 (e.g. rework_days) is a real choice.
		raw = frappe.db.get_value(
			"Singles", {"doctype": SETTINGS, "field": fieldname}, "value", order_by=None
		)
		if raw is None or raw == "":
			frappe.db.set_single_value(SETTINGS, fieldname, value)
	for fieldname in DATE_DEFAULTS:
		if not frappe.db.get_value(
			"Singles", {"doctype": SETTINGS, "field": fieldname}, "value", order_by=None
		):
			frappe.db.set_single_value(SETTINGS, fieldname, frappe.utils.today())
	for fieldname, value in CHECK_DEFAULTS.items():
		if not frappe.db.exists("Singles", {"doctype": SETTINGS, "field": fieldname}):
			frappe.db.set_single_value(SETTINGS, fieldname, value)


def create_default_categories():
	if not frappe.db.table_exists(MISTAKE_CATEGORY):
		return
	points = frappe.db.get_single_value(SETTINGS, "default_mistake_points") or 1
	for name, description in DEFAULT_CATEGORIES:
		if frappe.db.exists(MISTAKE_CATEGORY, name):
			continue
		frappe.get_doc(
			{
				"doctype": MISTAKE_CATEGORY,
				"category_name": name,
				"description": description,
				"enabled": 1,
				"default_points": points,
			}
		).insert(ignore_permissions=True)


def create_default_mistake_types():
	"""System mistake types: missed worklists, and one per attendance rule. Never overwritten."""
	from bb_performance_manager.constants import (
		ATTENDANCE_CATEGORY,
		DEFAULT_ATTENDANCE_MISTAKES,
		DEFAULT_WORKLIST_MISTAKE,
		MISTAKE_MASTER,
		WORKLIST_CATEGORY,
	)

	if not frappe.db.table_exists(MISTAKE_MASTER):
		return
	wanted = [
		(
			DEFAULT_WORKLIST_MISTAKE,
			WORKLIST_CATEGORY,
			"Worklist",
			"Recorded automatically when an assigned worklist is not submitted by its deadline.",
		),
		*(
			(
				name,
				ATTENDANCE_CATEGORY,
				"Attendance",
				f"Recorded automatically by the {condition} attendance rule.",
			)
			for condition, name in DEFAULT_ATTENDANCE_MISTAKES.items()
		),
	]
	for name, category, source, description in wanted:
		if frappe.db.exists(MISTAKE_MASTER, name) or not frappe.db.exists(MISTAKE_CATEGORY, category):
			continue
		frappe.get_doc(
			{
				"doctype": MISTAKE_MASTER,
				"mistake_name": name,
				"category": category,
				"default_points": 1,
				"source_type": source,
				"is_active": 1,
				"description": description,
			}
		).insert(ignore_permissions=True)


def create_default_attendance_rules():
	"""One disabled rule per condition, added only while the rules table is empty."""
	from bb_performance_manager.constants import DEFAULT_ATTENDANCE_MISTAKES, MISTAKE_MASTER

	if not frappe.db.table_exists("Attendance Mistake Rule"):
		return
	if frappe.db.count("Attendance Mistake Rule", {"parent": SETTINGS, "parenttype": SETTINGS}):
		return
	if not all(frappe.db.exists(MISTAKE_MASTER, n) for n in DEFAULT_ATTENDANCE_MISTAKES.values()):
		return
	settings = frappe.get_doc(SETTINGS)
	for condition, mistake in DEFAULT_ATTENDANCE_MISTAKES.items():
		settings.append("attendance_rules", {"condition": condition, "enabled": 0, "mistake": mistake})
	settings.flags.ignore_permissions = True
	settings.save()


REFERRAL_ROLES_MARKER = "epms_referral_reviewers_initialised"


def create_default_referral_reviewers():
	"""Seed "Who reviews referrals" once. A marker remembers it was done, so an admin who later
	empties the list on purpose is not overridden by the next migration."""
	from bb_performance_manager.constants import DEFAULT_REFERRAL_REVIEWER_ROLES

	if frappe.db.get_default(REFERRAL_ROLES_MARKER) or not frappe.db.table_exists("Performance Role"):
		return
	settings = frappe.get_doc(SETTINGS)
	if not settings.get("referral_reviewer_roles"):
		for role in DEFAULT_REFERRAL_REVIEWER_ROLES:
			if frappe.db.exists("Role", role):
				settings.append("referral_reviewer_roles", {"role": role})
		settings.flags.ignore_permissions = True
		settings.save()
	frappe.db.set_default(REFERRAL_ROLES_MARKER, "1")


# Composite indexes the DocType JSON cannot express: (doctype, index name, columns).
INDEXES = (
	("Employee Mistake", "epms_employee_date", ("employee", "mistake_date")),
	("Performance Ranking", "epms_period", ("period_type", "period_start")),
	("Employee Worklist Entry", "epms_status_due", ("status", "due_on")),
	("Employee Worklist Entry", "epms_employee_due", ("employee", "due_on")),
	("Staff Referral", "epms_mobile_status", ("mobile_key", "status")),
)


def create_indexes():
	"""Idempotent. Plain SQL, so no Property Setter is created (frappe.db.add_index makes one)."""
	for doctype, index, columns in INDEXES:
		if not frappe.db.table_exists(doctype):
			continue
		cols = ", ".join(f"`{c}`" for c in columns)
		frappe.db.sql_ddl(f"create index if not exists `{index}` on `tab{doctype}` ({cols})")
