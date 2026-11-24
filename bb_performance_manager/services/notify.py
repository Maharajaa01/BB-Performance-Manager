"""In-app notifications through Frappe's Notification Log (desk bell + the app's inbox).

Same contract as bbhelp_desk/services/notify.py:

* ``type="Alert"`` never sends email (the site has no outgoing mail server).
* Every delivery is recorded in EPMS Notification under a ``dedup_key``; the same key never
  reaches the same person twice, however often a job or request is retried.
* The acting user is never notified about their own action.
* Subjects must only contain what the recipient may see; callers build them.
"""

import frappe
from frappe.utils import now_datetime

from bb_performance_manager.constants import MANAGEMENT_ROLES

APP = "/performance"

DOC_LINKS = {
	"Employee Mistake": "/mistakes/{}",
	"Employee Meeting": "/meetings/{}",
	"Employee Worklist Entry": "/worklists/{}",
	"GK Test Allocation": "/exams/{}",
	"Staff Referral": "/referrals/{}",
}


def app_link(doctype: str, name: str) -> str:
	return APP + DOC_LINKS.get(doctype, "/").format(name)


def notify(
	recipients, subject: str, doctype: str, name: str, event: str, key: str, from_user: str | None = None
) -> int:
	"""Notify each recipient once per ``key``. Returns how many were delivered now."""
	actor = from_user or frappe.session.user
	delivered = 0
	for user in sorted({r for r in recipients or [] if r and r not in ("Guest", "Administrator", actor)}):
		dedup_key = f"{key}:{user}"[:140]
		if frappe.db.exists("EPMS Notification", {"dedup_key": dedup_key}):
			continue
		frappe.get_doc(
			{
				"doctype": "EPMS Notification",
				"dedup_key": dedup_key,
				"event": event,
				"reference_doctype": doctype,
				"reference_name": name,
				"recipient": user,
				"sent_on": now_datetime(),
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": user,
				"from_user": actor if actor not in ("Guest", "Administrator") else None,
				"type": "Alert",
				"subject": subject,
				"document_type": doctype,
				"document_name": name,
				"link": app_link(doctype, name),
			}
		).insert(ignore_permissions=True)
		delivered += 1
	return delivered


def management_users() -> list[str]:
	"""Enabled users holding any EPMS management role."""
	users = set(
		frappe.get_all(
			"Has Role", filters={"role": ["in", MANAGEMENT_ROLES], "parenttype": "User"}, pluck="parent"
		)
	)
	if not users:
		return []
	return frappe.get_all(
		"User",
		filters=[
			["name", "in", list(users)],
			["name", "not in", ("Administrator", "Guest")],
			["enabled", "=", 1],
		],
		pluck="name",
	)


def managers_of(employee: str, min_level: int = 1) -> list[str]:
	"""Management users at ``min_level`` or above who may act on ``employee``."""
	from bb_performance_manager import permissions

	out = []
	for user in management_users():
		ctx = permissions.get_context(user)
		if permissions.management_level(ctx) >= min_level and permissions.can_manage_employee(employee, user):
			out.append(user)
	return out


# ---------------------------------------------------------------------------- inbox
APP_DOCTYPES = tuple(DOC_LINKS)


def inbox(limit: int = 30) -> dict:
	rows = frappe.get_all(
		"Notification Log",
		filters={"for_user": frappe.session.user, "document_type": ["in", APP_DOCTYPES]},
		fields=["name", "subject", "document_type", "document_name", "read", "creation"],
		order_by="creation desc",
		limit_page_length=min(max(int(limit or 30), 1), 100),
	)
	for r in rows:
		r["link"] = DOC_LINKS.get(r.document_type, "/").format(r.document_name)
		r["subject"] = frappe.utils.strip_html_tags(r.subject or "")
	return {"rows": rows, "unread": unread_count()}


def unread_count() -> int:
	return frappe.db.count(
		"Notification Log",
		{"for_user": frappe.session.user, "read": 0, "document_type": ["in", APP_DOCTYPES]},
	)


def mark_read(name: str | None = None) -> dict:
	filters = {"for_user": frappe.session.user, "read": 0, "document_type": ["in", APP_DOCTYPES]}
	if name:
		filters["name"] = name
	for n in frappe.get_all("Notification Log", filters=filters, pluck="name"):
		frappe.db.set_value("Notification Log", n, "read", 1, update_modified=False)
	return {"unread": unread_count()}
