# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

"""One employee's GK test. Created by allocation and changed only by services/exams.py
(``doc.flags.epms_service``), so Version keeps the attempt's full history."""

import frappe
from frappe import _
from frappe.model.document import Document


class GKTestAllocation(Document):
	def validate(self):
		if not self.flags.epms_service:
			frappe.throw(
				_("GK tests are allocated and taken from the Performance app."), frappe.PermissionError
			)

	def on_trash(self):
		if "System Manager" not in frappe.get_roles():
			frappe.throw(_("GK tests are kept for examination history. Cancel it instead."))
