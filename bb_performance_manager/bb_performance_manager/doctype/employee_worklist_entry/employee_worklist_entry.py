# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

"""One employee's task for one period. Created and changed only by services/worklists.py
(``doc.flags.epms_service``), so Version holds the full submission and verification trail."""

import frappe
from frappe import _
from frappe.model.document import Document


class EmployeeWorklistEntry(Document):
	def validate(self):
		if not self.flags.epms_service:
			frappe.throw(_("Worklist entries are updated from the Performance app."), frappe.PermissionError)

	def on_trash(self):
		if "System Manager" not in frappe.get_roles():
			frappe.throw(_("Worklist entries are kept for the audit trail."))
