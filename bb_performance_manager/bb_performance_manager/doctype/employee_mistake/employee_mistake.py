# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

"""Invariants of a recorded mistake. Who may change it is decided in services/mistakes.py.

* Points come from the Mistake Master at recording time; a different value needs the override
  setting and a reason. Later master changes never touch recorded mistakes.
* Acknowledgement, resolution and record-status fields change only through the service layer
  (``doc.flags.epms_service``), so a desk edit cannot skip the workflow or the audit trail.
* A manual mistake is recorded in person with an audio recording of the staff member accepting
  it, so it starts as Agreed. Only automatic mistakes ask the employee to respond.
* Acknowledgement moves only along ``ACK_TRANSITIONS``; a dispute is closed by a resolution.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, now_datetime, today

from bb_performance_manager.constants import (
	ACK_TRANSITIONS,
	MISTAKE_CATEGORY,
	MISTAKE_MASTER,
	Ack,
	RecordStatus,
	Source,
)

# fields that only the service layer may change after insert
WORKFLOW_FIELDS = (
	"points",
	"points_before_resolution",
	"acknowledgement_status",
	"acknowledgement_deadline",
	"acknowledged_on",
	"employee_comments",
	"dispute_reason",
	"disputed_on",
	"resolution_status",
	"resolved_by",
	"resolved_on",
	"resolution_remarks",
	"record_status",
	"cancelled_by",
	"cancelled_on",
	"cancel_reason",
	"source_type",
	"source_doctype",
	"source_name",
	"auto_key",
	"request_id",
	"recorded_by",
	"recorded_on",
	"default_points",
	"points_overridden",
	"override_reason",
	"proof_photo",
	"explanation_audio",
	"acknowledgement_audio",
)


class EmployeeMistake(Document):
	def validate(self):
		if self.is_new():
			self.prepare_new()
		else:
			self.guard_workflow_fields()

	# ------------------------------------------------------------------ new record
	def prepare_new(self):
		from bb_performance_manager.services.mistakes import acknowledgement_deadline
		from bb_performance_manager.utils import setting_check, setting_int

		automatic = bool(self.flags.epms_automatic)
		self.source_type = self.source_type or Source.MANUAL
		if not automatic and self.source_type != Source.MANUAL:
			frappe.throw(_("Only the system records {0} mistakes.").format(_(self.source_type)))

		emp = frappe.db.get_value(
			"Employee",
			self.employee,
			["status", "date_of_joining", "relieving_date", "user_id"],
			as_dict=True,
		)
		if not emp:
			frappe.throw(_("Employee {0} does not exist.").format(self.employee))
		if emp.status != "Active" and not automatic:
			frappe.throw(_("{0} is not an active employee.").format(self.employee_name or self.employee))

		if not automatic:
			recorder_emp = frappe.db.get_value(
				"Employee", {"user_id": frappe.session.user, "status": "Active"}
			)
			if recorder_emp and recorder_emp == self.employee:
				frappe.throw(_("You cannot record a mistake against yourself."), frappe.PermissionError)

		master = frappe.db.get_value(
			MISTAKE_MASTER,
			self.mistake,
			["category", "default_points", "is_active", "source_type"],
			as_dict=True,
		)
		if not master:
			frappe.throw(_("Mistake {0} does not exist.").format(self.mistake))
		if not master.is_active:
			frappe.throw(_("{0} is no longer in use. Choose another mistake.").format(self.mistake))
		if not frappe.db.get_value(MISTAKE_CATEGORY, master.category, "enabled"):
			frappe.throw(_("The category {0} is disabled.").format(master.category))
		self.category = master.category

		self.mistake_date = getdate(self.mistake_date or today())
		if self.mistake_date > getdate(today()):
			frappe.throw(_("The mistake date cannot be in the future."))
		if emp.date_of_joining and self.mistake_date < getdate(emp.date_of_joining):
			frappe.throw(_("The mistake date is before the employee joined."))
		if emp.relieving_date and self.mistake_date > getdate(emp.relieving_date):
			frappe.throw(_("The mistake date is after the employee left."))

		self.default_points = flt(master.default_points)
		if self.points is None or self.points == "" or flt(self.points) == self.default_points:
			self.points = self.default_points
			self.points_overridden = 0
			self.override_reason = None
		else:
			if automatic or not setting_check("allow_points_override"):
				frappe.throw(_("Points cannot be changed when recording. They come from the mistake type."))
			if flt(self.points) < 0:
				frappe.throw(_("Points cannot be negative."))
			if not (self.override_reason or "").strip():
				frappe.throw(_("Say why the points differ from the usual {0}.").format(self.default_points))
			self.points_overridden = 1

		if not automatic and not self.flags.epms_service:
			frappe.throw(_("Record mistakes from the Performance app, which takes the explanation and acknowledgement audio."))
		if not automatic and not self.identified_by:
			frappe.throw(_("Choose who identified the mistake."))
		if self.identified_by and not frappe.db.exists("Employee", {"name": self.identified_by, "status": "Active"}):
			frappe.throw(_("The person who identified the mistake must be an active employee."))

		self.recorded_by = self.recorded_by or frappe.session.user
		self.recorded_on = now_datetime()
		self.record_status = RecordStatus.ACTIVE
		for fieldname in (
			"acknowledged_on",
			"acknowledgement_deadline",
			"employee_comments",
			"dispute_reason",
			"disputed_on",
			"resolution_status",
			"resolved_by",
			"resolved_on",
			"resolution_remarks",
			"points_before_resolution",
			"cancelled_by",
			"cancelled_on",
			"cancel_reason",
		):
			self.set(fieldname, None)
		if automatic:
			# no one was there to confirm it: the employee is asked to agree or dispute
			self.acknowledgement_status = Ack.PENDING
			self.acknowledgement_deadline = acknowledgement_deadline(
				self.recorded_on, setting_int("acknowledgement_period_hours", 24, minimum=1)
			)
		else:
			# recorded in person: the staff member's acknowledgement audio stands in for their agreement
			self.acknowledgement_status = Ack.AGREED
			self.acknowledged_on = self.recorded_on

	# ------------------------------------------------------------------ updates
	def guard_workflow_fields(self):
		before = self.get_doc_before_save()
		if not before:
			return
		changed = [f for f in WORKFLOW_FIELDS if (before.get(f) or None) != (self.get(f) or None)]
		if changed and not self.flags.epms_service:
			frappe.throw(
				_(
					"Acknowledgement, dispute and points changes are made from the Performance app, not this form."
				),
				frappe.PermissionError,
			)
		old, new = before.acknowledgement_status, self.acknowledgement_status
		if old != new and new not in ACK_TRANSITIONS.get(old, frozenset()):
			frappe.throw(_("A mistake cannot move from {0} to {1}.").format(_(old), _(new)))
		if before.resolution_status and before.resolution_status != self.resolution_status:
			frappe.throw(_("A resolved dispute cannot be changed."))
		if before.record_status == RecordStatus.CANCELLED and self.record_status != RecordStatus.CANCELLED:
			frappe.throw(_("A cancelled mistake cannot be restored. Record it again instead."))

	def after_insert(self):
		from bb_performance_manager.services import mistakes

		mistakes.after_insert(self)

	def on_trash(self):
		if not frappe.flags.in_test and "System Manager" not in frappe.get_roles():
			frappe.throw(_("Mistakes are kept for the audit trail. Cancel it instead."))
