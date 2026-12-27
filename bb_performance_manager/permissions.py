"""Who is asking, and which employees may they act on?

Every API call and every desk list goes through this module. Hiding a button in the app is never
the control; these checks are.

Scope
-----
* Administrator, System Manager, Helpdesk MD, Helpdesk Senior Manager: every employee.
* Helpdesk Manager: every employee while Settings > "Managers can act on every employee" is on
  (the default); otherwise the employees below them in the Employee ``reports_to`` tree.
* Employee (a user linked to an Active Employee): their own records only, through the API. They
  get no desk permission on EPMS transactions.
* Nobody in management may act on *their own* records as a manager (record a mistake against
  themselves, resolve their own dispute, verify their own work).

Two mirrors of each rule exist, as in bbhelp_desk: SQL for ``permission_query_conditions`` and
Python for ``has_permission`` and API checks. tests/integration.py checks they agree.
"""

import frappe
from frappe import _

from bb_performance_manager.constants import (
	ADMIN_ROLES,
	EMPLOYEE_MISTAKE,
	ROLE_MANAGER,
	ROLE_MD,
	ROLE_SENIOR_MANAGER,
	SETTINGS,
)
from bb_performance_manager.utils import employee_for_user

UNRESTRICTED = ""
NOTHING = "1=0"


# ---------------------------------------------------------------------------- user context
def get_context(user: str | None = None) -> frappe._dict:
	"""Roles, employee record and scope for ``user``, memoised for the current request or job."""
	user = user or frappe.session.user
	cache = getattr(frappe.local, "epms_perm_ctx", None)
	if cache is None:
		cache = frappe.local.epms_perm_ctx = {}
	if user not in cache:
		roles = set(frappe.get_roles(user)) if user != "Guest" else set()
		is_admin = user == "Administrator" or bool(roles & set(ADMIN_ROLES))
		is_md = ROLE_MD in roles
		is_senior = ROLE_SENIOR_MANAGER in roles
		is_manager = ROLE_MANAGER in roles
		employee = employee_for_user(user)
		sees_all = is_admin or is_md or is_senior
		if is_manager and not sees_all:
			sees_all = bool(frappe.db.get_single_value(SETTINGS, "managers_see_all"))
		cache[user] = frappe._dict(
			user=user,
			roles=roles,
			employee=employee,
			is_admin=is_admin,
			is_md=is_md or is_admin,
			is_senior=is_senior,
			is_manager=is_manager,
			is_management=is_admin or is_md or is_senior or is_manager,
			sees_all=sees_all,
		)
	return cache[user]


def clear_context_cache():
	frappe.local.epms_perm_ctx = {}


def management_level(ctx) -> int:
	"""0 = none, 1 = Manager, 2 = Senior Manager, 3 = MD/admin. Used for escalation authority."""
	if ctx.is_md:
		return 3
	if ctx.is_senior:
		return 2
	if ctx.is_manager:
		return 1
	return 0


# ---------------------------------------------------------------------------- employee scope
def managed_employees(user: str | None = None) -> set[str] | None:
	"""Employees ``user`` may manage: None means everyone, a set otherwise (possibly empty)."""
	ctx = get_context(user)
	if not ctx.is_management:
		return set()
	if ctx.sees_all:
		return None
	key = "epms_subordinates"
	cache = getattr(frappe.local, key, None)
	if cache is None:
		cache = {}
		setattr(frappe.local, key, cache)
	if ctx.user not in cache:
		emp = ctx.employee
		if not emp or emp.lft is None or emp.rgt is None:
			cache[ctx.user] = set()
		else:
			cache[ctx.user] = set(
				frappe.get_all(
					"Employee",
					filters={"lft": [">", emp.lft], "rgt": ["<", emp.rgt]},
					pluck="name",
					ignore_permissions=True,
				)
			)
	return cache[ctx.user]


def can_manage_employee(employee: str, user: str | None = None) -> bool:
	"""May ``user`` act as management on ``employee``'s records? Never on their own."""
	ctx = get_context(user)
	if not employee or not ctx.is_management:
		return False
	if ctx.employee and ctx.employee.name == employee:
		return False
	scope = managed_employees(user)
	return scope is None or employee in scope


def can_view_employee(employee: str, user: str | None = None) -> bool:
	"""Own records, or records management may see (including a manager's own, read-only)."""
	ctx = get_context(user)
	if ctx.employee and ctx.employee.name == employee:
		return True
	if not ctx.is_management:
		return False
	scope = managed_employees(user)
	return scope is None or employee in scope


def employee_condition(table: str, column: str = "employee", user: str | None = None) -> str:
	"""SQL mirror of :func:`can_view_employee` for ``table``.``column``."""
	ctx = get_context(user)
	own = f"{table}.`{column}` = {frappe.db.escape(ctx.employee.name)}" if ctx.employee else None
	if ctx.is_management:
		scope = managed_employees(user)
		if scope is None:
			return UNRESTRICTED
		names = set(scope)
		if ctx.employee:
			names.add(ctx.employee.name)
		if not names:
			return NOTHING
		return f"{table}.`{column}` in ({', '.join(frappe.db.escape(n) for n in sorted(names))})"
	return own or NOTHING


# ---------------------------------------------------------------------------- guards for the API
def require_login(user: str | None = None) -> frappe._dict:
	ctx = get_context(user)
	if ctx.user == "Guest":
		frappe.throw(_("Please sign in."), frappe.AuthenticationError)
	return ctx


def require_employee(user: str | None = None) -> frappe._dict:
	"""The caller's Active Employee record, or a clear permission error."""
	ctx = require_login(user)
	if not ctx.employee:
		frappe.throw(
			_(
				"Your login is not linked to an active employee record. Ask HR to set your user on your Employee profile."
			),
			frappe.PermissionError,
			title=_("No employee record"),
		)
	return ctx.employee


def require_management(user: str | None = None, level: int = 1) -> frappe._dict:
	ctx = require_login(user)
	if management_level(ctx) < level:
		frappe.throw(_("This needs a management role."), frappe.PermissionError)
	return ctx


def require_can_manage(employee: str, user: str | None = None) -> frappe._dict:
	ctx = require_management(user)
	if ctx.employee and ctx.employee.name == employee:
		frappe.throw(_("You cannot do this on your own record."), frappe.PermissionError)
	if not can_manage_employee(employee, user):
		frappe.throw(_("This employee is outside the team you manage."), frappe.PermissionError)
	return ctx


def require_can_view(employee: str, user: str | None = None) -> frappe._dict:
	ctx = require_login(user)
	if not can_view_employee(employee, user):
		frappe.throw(_("You do not have access to this employee's records."), frappe.PermissionError)
	return ctx


# ---------------------------------------------------------------------------- desk hooks
def get_employee_mistake_conditions(user=None, doctype=None):
	return employee_condition(f"`tab{EMPLOYEE_MISTAKE}`", "employee", user)


def has_employee_mistake_permission(doc, ptype="read", user=None, debug=False):
	ctx = get_context(user)
	if ctx.is_admin:
		return True
	if not doc.get("employee"):
		# a new, still empty form: role permissions decide; the employee is checked on save
		return ctx.is_management
	if ptype in ("read", "print", "export", "report"):
		return can_view_employee(doc.employee, user)
	# writes from desk are management-only and never on oneself
	return can_manage_employee(doc.employee, user)


def get_employee_meeting_conditions(user=None, doctype=None):
	return employee_condition("`tabEmployee Meeting`", "employee", user)


def has_employee_meeting_permission(doc, ptype="read", user=None, debug=False):
	ctx = get_context(user)
	if ctx.is_admin:
		return True
	if not doc.get("employee"):
		return False
	if ptype in ("read", "print", "export", "report"):
		return can_view_employee(doc.employee, user)
	return False  # every change goes through services/escalation.py


def get_worklist_entry_conditions(user=None, doctype=None):
	return employee_condition("`tabEmployee Worklist Entry`", "employee", user)


def has_worklist_entry_permission(doc, ptype="read", user=None, debug=False):
	"""Read (incl. private evidence files attached to the entry) for the employee and their
	management; every change goes through services/worklists.py."""
	ctx = get_context(user)
	if ctx.is_admin:
		return True
	if not doc.get("employee"):
		return False
	if ptype in ("read", "print", "export", "report"):
		return can_view_employee(doc.employee, user)
	return False


def get_gk_allocation_conditions(user=None, doctype=None):
	return employee_condition("`tabGK Test Allocation`", "employee", user)


def has_gk_allocation_permission(doc, ptype="read", user=None, debug=False):
	"""Desk read for management in scope. Employees use the API, which hides answers until
	submission, so they get no desk access even to their own attempt."""
	ctx = get_context(user)
	if ctx.is_admin:
		return True
	if not doc.get("employee") or not ctx.is_management:
		return False
	if ctx.employee and ctx.employee.name == doc.employee:
		return False
	if ptype in ("read", "print", "export", "report"):
		return can_manage_employee(doc.employee, user)
	return False


def get_staff_referral_conditions(user=None, doctype=None):
	"""Reviewers (Settings > "Who reviews referrals") see all; others only what they referred."""
	from bb_performance_manager.services import referrals

	if referrals.is_reviewer(user):
		return UNRESTRICTED
	return f"`tabStaff Referral`.`referred_by_user` = {frappe.db.escape(user or frappe.session.user)}"


def has_staff_referral_permission(doc, ptype="read", user=None, debug=False):
	"""Read (incl. the private resume file) for reviewers and the referrer; changes go through
	services/referrals.py."""
	from bb_performance_manager.services import referrals

	if ptype in ("read", "print", "export", "report"):
		return referrals.can_read(doc, user)
	return get_context(user).is_admin


def check_app_permission():
	"""Shows the Performance tile on the apps screen only to management and linked employees."""
	ctx = get_context()
	return ctx.user != "Guest" and bool(ctx.is_management or ctx.employee)
