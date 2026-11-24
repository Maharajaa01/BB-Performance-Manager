"""Small helpers shared by controllers and services.

All dates and times use the site timezone (Asia/Kolkata on BB Academy): ``now_datetime()`` and
``today()`` from frappe.utils already return site-local values, so nothing here converts zones.
"""

import frappe
from frappe.utils import cint, flt

from bb_performance_manager.constants import SETTINGS


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def setting_int(fieldname: str, fallback: int, minimum: int = 0) -> int:
	value = get_settings().get(fieldname)
	if value is None or value == "":
		return fallback
	value = cint(value)
	return value if value >= minimum else fallback


def setting_float(fieldname: str, fallback: float) -> float:
	value = get_settings().get(fieldname)
	return fallback if value is None or value == "" else flt(value)


def setting_check(fieldname: str) -> bool:
	return bool(cint(get_settings().get(fieldname)))


EMPLOYEE_FIELDS = (
	"name",
	"employee_name",
	"image",
	"department",
	"designation",
	"company",
	"status",
	"user_id",
	"reports_to",
	"lft",
	"rgt",
	"date_of_joining",
	"relieving_date",
)


def employee_for_user(user: str | None = None) -> frappe._dict | None:
	"""The Active Employee linked to ``user``, or None.

	Same rule as bb_academy_hrms: when several records point at one user, the oldest Active one wins.
	"""
	user = user or frappe.session.user
	if not user or user in ("Guest", "Administrator"):
		return None
	rows = frappe.get_all(
		"Employee",
		filters={"user_id": user, "status": "Active"},
		fields=list(EMPLOYEE_FIELDS),
		order_by="creation asc",
		limit=1,
		ignore_permissions=True,
	)
	return rows[0] if rows else None


def get_employee(employee: str) -> frappe._dict | None:
	return frappe.db.get_value("Employee", employee, list(EMPLOYEE_FIELDS), as_dict=True)


def users_for_employees(employees) -> dict[str, str]:
	"""{employee: user_id} for employees with a linked, enabled user."""
	employees = [e for e in dict.fromkeys(employees) if e]
	if not employees:
		return {}
	rows = frappe.get_all(
		"Employee",
		filters={"name": ["in", employees], "user_id": ["is", "set"]},
		fields=["name", "user_id"],
		ignore_permissions=True,
	)
	enabled = set(
		frappe.get_all(
			"User", filters={"name": ["in", [r.user_id for r in rows] or [""]], "enabled": 1}, pluck="name"
		)
	)
	return {r.name: r.user_id for r in rows if r.user_id in enabled}


def display_name(user: str | None) -> str | None:
	"""Employee name for a user when linked, else the User's full name."""
	if not user:
		return None
	emp = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "employee_name")
	return (emp or "").strip() or frappe.utils.get_fullname(user)
