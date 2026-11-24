# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class MistakeCategory(Document):
	def validate(self):
		self.category_name = (self.category_name or "").strip()
		if flt(self.default_points) < 0:
			frappe.throw(_("Points cannot be negative."))

	def before_insert(self):
		"""New categories start from the settings' default points unless given."""
		if self.default_points in (None, ""):
			self.default_points = (
				frappe.db.get_single_value("Performance Management Settings", "default_mistake_points") or 1
			)
