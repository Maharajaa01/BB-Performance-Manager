# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

"""Invariants of an escalation meeting. Who may change it is decided in services/escalation.py.

Meetings are created only by the escalation service and changed only through it
(``doc.flags.epms_service``), so the status history in Version is a complete audit trail.
"""

import frappe
from frappe import _
from frappe.model.document import Document

from bb_performance_manager.constants import MEETING_TRANSITIONS, Meeting


class EmployeeMeeting(Document):
	def validate(self):
		if not self.flags.epms_service:
			frappe.throw(
				_("Escalation meetings are created and updated from the Performance app."),
				frappe.PermissionError,
			)
		if self.is_new():
			return
		before = self.get_doc_before_save()
		if not before or before.status == self.status:
			return
		if (
			before.status == Meeting.NOT_REQUIRED
			and self.status == Meeting.PENDING
			and self.flags.epms_reopen
		):
			return  # the system re-opens a closed meeting when the threshold is reached again
		if self.status == Meeting.NOT_REQUIRED:
			if before.status not in Meeting.CLOSABLE:
				frappe.throw(_("A meeting that was held cannot be marked Not Required."))
		elif self.status not in MEETING_TRANSITIONS.get(before.status, frozenset()):
			frappe.throw(_("A meeting cannot move from {0} to {1}.").format(_(before.status), _(self.status)))

	def on_trash(self):
		if "System Manager" not in frappe.get_roles():
			frappe.throw(_("Escalation meetings are kept for the audit trail."))
