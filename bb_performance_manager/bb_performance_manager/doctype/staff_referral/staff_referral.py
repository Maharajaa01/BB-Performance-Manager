# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

"""A candidate referred by staff. Created and updated only by services/referrals.py
(``doc.flags.epms_service``); Version keeps every status change."""

import frappe
from frappe import _
from frappe.model.document import Document


class StaffReferral(Document):
	def validate(self):
		if not self.flags.epms_service:
			frappe.throw(
				_("Referrals are submitted and updated from the Performance app."), frappe.PermissionError
			)

	def on_trash(self):
		if "System Manager" not in frappe.get_roles():
			frappe.throw(_("Referrals are kept for the record."))
