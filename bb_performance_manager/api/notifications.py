"""The app's notification inbox (a filtered view of Frappe's Notification Log)."""

import frappe

from bb_performance_manager import permissions
from bb_performance_manager.services import notify


@frappe.whitelist(methods=["GET"])
def inbox(limit=30) -> dict:
	permissions.require_login()
	return notify.inbox(limit)


@frappe.whitelist(methods=["POST"])
def mark_read(name: str | None = None) -> dict:
	permissions.require_login()
	return notify.mark_read(name)
