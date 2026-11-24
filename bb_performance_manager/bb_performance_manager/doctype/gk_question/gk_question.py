# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class GKQuestion(Document):
	def validate(self):
		from bb_performance_manager.constants import GK_QUESTION, Exam
		from bb_performance_manager.services.exams import question_key

		self.question = (self.question or "").strip()
		for letter in Exam.OPTIONS:
			field = f"option_{letter.lower()}"
			self.set(field, (self.get(field) or "").strip())
			if not self.get(field):
				frappe.throw(_("Option {0} is required.").format(letter))
		if self.question_type not in Exam.QUESTION_TYPES:
			frappe.throw(_("Only single-choice questions are supported."))
		if self.correct_answer not in Exam.OPTIONS:
			frappe.throw(_("Choose the correct answer: A, B, C or D."))
		texts = [self.get(f"option_{x.lower()}").lower() for x in Exam.OPTIONS]
		if len(set(texts)) != len(texts):
			frappe.throw(_("Two options have the same text."))
		if flt(self.marks) <= 0:
			frappe.throw(_("Marks must be greater than zero."))
		self.question_key = question_key(self.question)
		other = frappe.db.get_value(
			GK_QUESTION, {"question_key": self.question_key, "name": ["!=", self.name]}
		)
		if other:
			frappe.throw(
				_("This question is already in the bank ({0}).").format(other), title=_("Duplicate question")
			)
