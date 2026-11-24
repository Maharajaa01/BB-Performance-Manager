# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt


class GKQuestionPaper(Document):
	def validate(self):
		from bb_performance_manager.constants import GK_QUESTION

		if not self.questions:
			frappe.throw(_("Add at least one question."))
		info = {
			q.name: q
			for q in frappe.get_all(
				GK_QUESTION,
				filters={"name": ["in", [r.question for r in self.questions]]},
				fields=["name", "marks", "is_active"],
			)
		}
		seen = set()
		total = 0.0
		for row in self.questions:
			if row.question in seen:
				frappe.throw(_("Row {0}: question {1} is listed twice.").format(row.idx, row.question))
			seen.add(row.question)
			q = info.get(row.question)
			if not q:
				frappe.throw(_("Row {0}: question {1} does not exist.").format(row.idx, row.question))
			if not q.is_active:
				frappe.throw(_("Row {0}: question {1} is inactive.").format(row.idx, row.question))
			if not flt(row.marks):
				row.marks = flt(q.marks)
			row.time_limit_seconds = max(cint(row.time_limit_seconds), 0)
			total += flt(row.marks)
		self.total_questions = len(self.questions)
		self.total_marks = total
