# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from bb_performance_manager.constants import DEFAULT_WORKLIST_MISTAKE, MISTAKE_MASTER, Source, Worklist


class WorklistMaster(Document):
	def validate(self):
		self.worklist_name = (self.worklist_name or "").strip()
		if self.frequency not in Worklist.FREQUENCIES:
			frappe.throw(_("Choose Daily, Weekly or Monthly."))
		if self.end_date and getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(_("'Applies until' cannot be before 'Applies from'."))
		if not self.mistake and frappe.db.exists(MISTAKE_MASTER, DEFAULT_WORKLIST_MISTAKE):
			self.mistake = DEFAULT_WORKLIST_MISTAKE
		if self.mistake:
			source = frappe.db.get_value(MISTAKE_MASTER, self.mistake, "source_type")
			if source != Source.WORKLIST:
				frappe.throw(
					_(
						"{0} is not a Worklist mistake type. Choose one whose 'Recorded by' is Worklist."
					).format(self.mistake)
				)
		seen = set()
		for row in self.designations:
			if row.designation in seen:
				frappe.throw(_("Row {0}: {1} is assigned twice.").format(row.idx, row.designation))
			seen.add(row.designation)
