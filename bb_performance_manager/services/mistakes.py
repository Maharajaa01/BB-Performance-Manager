"""Mistake lifecycle: record, acknowledge, dispute, resolve, cancel, auto-acknowledge.

The Employee Mistake controller guards invariants (points from the master, deadline, immutable
fields). This module decides *who* may do *what* and performs every state change, setting
``doc.flags.epms_service`` so the controller accepts it. Every change is saved through the
document, so Frappe's version history is the audit trail.

Which mistakes count toward rankings is decided in services/ranking.py from the fields set here;
see docs/IMPLEMENTATION_PLAN.md, "Which mistakes count toward rankings".
"""

import datetime
import os
import re

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, get_datetime, getdate, now_datetime

from bb_performance_manager import permissions
from bb_performance_manager.constants import (
	EMPLOYEE_MISTAKE,
	MISTAKE_MASTER,
	Ack,
	RecordStatus,
	Resolution,
	Source,
)
from bb_performance_manager.services import notify
from bb_performance_manager.utils import get_settings, setting_check, setting_int

REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
TEXT_MAX = 1000
PROOF_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
PROOF_MAX_BYTES = 5 * 1024 * 1024
ACK_AUDIO_FIELD = "acknowledgement_audio"
EXPLANATION_AUDIO_FIELD = "explanation_audio"
# what the staff member says in the acknowledgement recording (shown in the app while recording)
ACK_STATEMENT = "I have accepted the mistake. I will not repeat the mistake again."
AUDIO_EXTENSIONS = {"webm", "ogg", "oga", "opus", "m4a", "mp4", "aac", "mp3", "wav"}
AUDIO_MAX_BYTES = 5 * 1024 * 1024
AUDIO_FIELDS = (ACK_AUDIO_FIELD, EXPLANATION_AUDIO_FIELD)
PROOF_FIELDS = {  # field -> file name suffix
	"proof_photo": "proof",
	EXPLANATION_AUDIO_FIELD: "explanation-audio",
	ACK_AUDIO_FIELD: "ack-audio",
}


# ---------------------------------------------------------------------------- pure rules
def acknowledgement_deadline(recorded_on, period_hours: int) -> datetime.datetime:
	"""First midnight (site time) after ``recorded_on`` + ``period_hours``.

	Recorded Monday 15:00 with a 24 h period -> Tuesday 15:00 -> deadline Wednesday 00:00.
	"""
	due = get_datetime(recorded_on) + datetime.timedelta(hours=max(int(period_hours), 1))
	return datetime.datetime.combine(due.date() + datetime.timedelta(days=1), datetime.time.min)


def deadline_text(deadline) -> str:
	"""Midnight deadlines read as "the end of 15-11-2026": the last day the employee has."""
	dt = get_datetime(deadline)
	if dt.time() == datetime.time.min:
		return _("the end of {0}").format(
			frappe.format_value(dt.date() - datetime.timedelta(days=1), {"fieldtype": "Date"})
		)
	return frappe.format_value(dt, {"fieldtype": "Datetime"})


def clean_text(value, field_label: str, required: bool = False) -> str:
	text = (value or "").strip()
	if required and not text:
		frappe.throw(_("{0} is required.").format(field_label))
	if len(text) > TEXT_MAX:
		frappe.throw(_("{0} is too long (at most {1} characters).").format(field_label, TEXT_MAX))
	return text


# ---------------------------------------------------------------------------- identifiers
def identifier_designations() -> list[str]:
	"""Designations (Posting Staff and Higher Posting Staff) whose staff may be named as "Identified by"."""
	return [r.designation for r in get_settings().get("identifier_designations") or [] if r.designation]


def identifier_employees() -> list[dict]:
	"""Active staff who may be named as having identified a mistake; none until designations are set."""
	designations = identifier_designations()
	if not designations:
		return []
	return frappe.get_all(
		"Employee",
		filters={"status": "Active", "designation": ["in", designations]},
		fields=["name", "employee_name", "image", "department", "designation"],
		order_by="employee_name asc",
		ignore_permissions=True,
	)


# ---------------------------------------------------------------------------- record
def record(
	employee: str,
	mistake: str,
	mistake_date=None,
	mistake_time=None,
	description: str | None = None,
	points=None,
	override_reason: str | None = None,
	request_id: str | None = None,
	identified_by: str | None = None,
	photo: tuple[str, bytes] | None = None,
	ack_audio: tuple[str, bytes] | None = None,
	explanation_audio: tuple[str, bytes] | None = None,
):
	"""Record a manual mistake as the current user (management only, never on oneself).

	``identified_by``, the mistake explanation audio and the acknowledgement audio (each
	``(filename, content)``) are required; the photo proof is optional. The files are attached in
	the same transaction, so a mistake is never saved without the required ones. In the
	acknowledgement audio the staff member says ``ACK_STATEMENT``."""
	ctx = permissions.require_can_manage(employee)

	if request_id:
		if not REQUEST_ID_RE.match(request_id):
			frappe.throw(_("Invalid request id."))
		existing = frappe.db.get_value(
			EMPLOYEE_MISTAKE, {"request_id": request_id}, ["name", "recorded_by"], as_dict=True
		)
		if existing:
			if existing.recorded_by != ctx.user:
				frappe.throw(_("Invalid request id."))
			return frappe.get_doc(EMPLOYEE_MISTAKE, existing.name)  # a retried submission

	if not identified_by:
		frappe.throw(_("Choose who identified the mistake."))
	if not frappe.db.exists(
		"Employee",
		{"name": identified_by, "status": "Active", "designation": ["in", identifier_designations() or [""]]},
	):
		frappe.throw(_("Choose who identified the mistake from the list."))
	proof_ext = _check_proof(*photo) if photo else None
	if not explanation_audio:
		frappe.throw(_("Record the mistake explanation audio."))
	explanation_ext = _check_audio(*explanation_audio)
	if not ack_audio:
		frappe.throw(_("Record the staff member's acknowledgement audio."))
	ack_ext = _check_audio(*ack_audio)

	master = frappe.db.get_value(MISTAKE_MASTER, mistake, ["name", "is_active", "source_type"], as_dict=True)
	if not master:
		frappe.throw(_("Choose a mistake from the list."))
	if master.source_type != Source.MANUAL:
		frappe.throw(_("{0} is recorded automatically by the system.").format(master.name))

	# Serialise recordings for this employee so the duplicate check below cannot race.
	frappe.db.get_value("Employee", employee, "name", for_update=True)
	mistake_date = getdate(mistake_date or frappe.utils.today())
	window = setting_int("duplicate_window_minutes", 2)
	if window:
		recent = frappe.db.exists(
			EMPLOYEE_MISTAKE,
			{
				"employee": employee,
				"mistake": mistake,
				"mistake_date": mistake_date,
				"recorded_by": ctx.user,
				"record_status": RecordStatus.ACTIVE,
				"creation": [">=", add_to_date(now_datetime(), minutes=-window)],
			},
		)
		if recent:
			frappe.throw(
				_("You recorded this mistake for this employee {0} minutes ago or less ({1}).").format(
					window, recent
				),
				title=_("Possible duplicate"),
			)

	doc = frappe.get_doc(
		{
			"doctype": EMPLOYEE_MISTAKE,
			"employee": employee,
			"mistake": mistake,
			"mistake_date": mistake_date,
			"mistake_time": mistake_time or None,
			"description": clean_text(description, _("What happened")),
			"identified_by": identified_by,
			"source_type": Source.MANUAL,
			"request_id": request_id or None,
		}
	)
	if points not in (None, ""):
		doc.points = flt(points)
		doc.override_reason = clean_text(override_reason, _("Reason for changing the points"))
	doc.flags.epms_service = True
	doc.insert()
	# re-read the stored values (e.g. "10:15" is stored as 10:15:00) so attaching the files does
	# not look like a change to set-once fields such as the time
	doc.reload()
	if photo:
		_attach_proof(doc, proof_ext, photo[1])
	_attach_proof(doc, explanation_ext, explanation_audio[1], EXPLANATION_AUDIO_FIELD)
	_attach_proof(doc, ack_ext, ack_audio[1], ACK_AUDIO_FIELD)
	return doc


def _check_proof(filename: str, content: bytes) -> str:
	"""Validate a photo proof upload and return its extension."""
	ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
	if ext not in PROOF_EXTENSIONS:
		frappe.throw(_("Attach a photo (JPG, PNG or WebP)."))
	if not content:
		frappe.throw(_("The file is empty."))
	if len(content) > PROOF_MAX_BYTES:
		frappe.throw(_("The photo is larger than 5 MB."))
	return ext


def _check_audio(filename: str, content: bytes) -> str:
	"""Validate an audio upload (explanation or acknowledgement) and return its extension."""
	ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
	if ext not in AUDIO_EXTENSIONS:
		frappe.throw(_("Attach an audio recording (WebM, OGG, M4A, MP3 or WAV)."))
	if not content:
		frappe.throw(_("The recording is empty."))
	if len(content) > AUDIO_MAX_BYTES:
		frappe.throw(_("The recording is larger than 5 MB."))
	return ext


def _attach_proof(doc, ext: str, content: bytes, field: str = "proof_photo"):
	"""Save the file as a private File on the mistake and point ``field`` at it."""
	from bb_performance_manager.services import worklists

	f = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{doc.name}-{PROOF_FIELDS[field]}.{ext}",
			"attached_to_doctype": EMPLOYEE_MISTAKE,
			"attached_to_name": doc.name,
			"attached_to_field": field,
			"is_private": 1,
			"content": content,
		}
	)
	f.flags.ignore_permissions = True
	worklists._insert_file(f)
	# the employee has no desk access to Employee Mistake, so the private file is shared with
	# them (read only) for the app to show it; management reads it through the mistake
	from bb_performance_manager.utils import users_for_employees

	employee_user = users_for_employees([doc.employee]).get(doc.employee)
	if employee_user:
		frappe.share.add_docshare(
			"File", f.name, employee_user, read=1, flags={"ignore_share_permission": True}, notify=0
		)
	doc.set(field, f.file_url)
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)


def save_proof(name: str, filename: str, content: bytes, field: str = "proof_photo") -> dict:
	"""Attach the photo proof, the explanation audio or the acknowledgement audio to an active mistake (replacing any
	earlier one). Only someone who manages the employee may do this; the file is private, so only
	people who can see the mistake can open it."""
	doc = frappe.get_doc(EMPLOYEE_MISTAKE, name)
	permissions.require_can_manage(doc.employee)
	if doc.record_status != RecordStatus.ACTIVE:
		frappe.throw(_("A cancelled mistake cannot be changed."))
	if field not in PROOF_FIELDS:
		frappe.throw(_("Unknown attachment."))
	check = _check_audio if field in AUDIO_FIELDS else _check_proof
	_attach_proof(doc, check(filename, content), content, field)
	return doc


def record_automatic(
	employee: str,
	mistake: str,
	mistake_date,
	auto_key: str,
	source_type: str,
	source_doctype: str,
	source_name: str,
	description: str,
):
	"""Create a system-generated mistake once per ``auto_key``. Returns (doc, created)."""
	existing = frappe.db.get_value(EMPLOYEE_MISTAKE, {"auto_key": auto_key}, "name")
	if existing:
		return frappe.get_doc(EMPLOYEE_MISTAKE, existing), False
	doc = frappe.get_doc(
		{
			"doctype": EMPLOYEE_MISTAKE,
			"employee": employee,
			"mistake": mistake,
			"mistake_date": getdate(mistake_date),
			"description": description,
			"source_type": source_type,
			"source_doctype": source_doctype,
			"source_name": source_name,
			"auto_key": auto_key,
			"recorded_by": "Administrator",
		}
	)
	doc.flags.epms_service = True
	doc.flags.epms_automatic = True
	doc.insert(ignore_permissions=True)
	return doc, True


def _recheck_escalation(doc):
	from bb_performance_manager.services import escalation

	escalation.check_employee(doc.employee, doc.mistake_date)


def after_insert(doc):
	"""Tell the employee and check meeting thresholds (called by the controller, so desk-created
	mistakes behave the same)."""
	from bb_performance_manager.utils import users_for_employees

	_recheck_escalation(doc)
	user = users_for_employees([doc.employee]).get(doc.employee)
	if not user:
		return
	points = flt(doc.points)
	points_text = f"{points:g} point" if points == 1 else f"{points:g} points"
	title = doc.mistake_title or doc.mistake
	if doc.acknowledgement_status == Ack.PENDING:
		message = _("New mistake recorded: {0} ({1}). Please agree or disagree by {2}.").format(
			title, points_text, deadline_text(doc.acknowledgement_deadline)
		)
	else:
		message = _("New mistake recorded: {0} ({1}).").format(title, points_text)
	notify.notify(
		[user],
		message,
		EMPLOYEE_MISTAKE,
		doc.name,
		"mistake_recorded",
		f"mistake:{doc.name}:recorded",
		from_user=doc.recorded_by,
	)


# ---------------------------------------------------------------------------- employee responses
def _own_pending(name: str):
	emp = permissions.require_employee()
	doc = frappe.get_doc(EMPLOYEE_MISTAKE, name)
	if doc.employee != emp.name:
		frappe.throw(_("You can only respond to your own mistakes."), frappe.PermissionError)
	if doc.record_status != RecordStatus.ACTIVE:
		frappe.throw(_("This mistake was cancelled, so there is nothing to respond to."))
	if doc.acknowledgement_status != Ack.PENDING:
		if doc.source_type == Source.MANUAL and doc.acknowledged_on and doc.acknowledged_on == doc.recorded_on:
			frappe.throw(_("This mistake was acknowledged in person, with an audio recording, when it was recorded."))
		frappe.throw(_("You already responded: {0}.").format(_(doc.acknowledgement_status)))
	if doc.acknowledgement_deadline and now_datetime() >= get_datetime(doc.acknowledgement_deadline):
		# the scheduled job marks it Auto-Acknowledged; a late answer is refused, never half-applied
		frappe.throw(
			_("The deadline to respond was {0}, so this mistake is auto-acknowledged.").format(
				frappe.format_value(doc.acknowledgement_deadline, {"fieldtype": "Datetime"})
			),
			title=_("Deadline passed"),
		)
	return doc


def acknowledge(name: str, comments: str | None = None):
	doc = _own_pending(name)
	doc.acknowledgement_status = Ack.AGREED
	doc.acknowledged_on = now_datetime()
	doc.employee_comments = clean_text(comments, _("Comments"))
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	return doc


def dispute(name: str, reason: str, comments: str | None = None):
	doc = _own_pending(name)
	doc.acknowledgement_status = Ack.DISPUTED
	doc.disputed_on = now_datetime()
	doc.dispute_reason = clean_text(reason, _("Reason for disagreeing"), required=True)
	doc.employee_comments = clean_text(comments, _("Comments"))
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	notify.notify(
		notify.managers_of(doc.employee),
		_("{0} disagrees with a mistake: {1}").format(doc.employee_name, (doc.mistake_title or doc.mistake)),
		EMPLOYEE_MISTAKE,
		doc.name,
		"mistake_disputed",
		f"mistake:{doc.name}:disputed",
	)
	return doc


# ---------------------------------------------------------------------------- management actions
def resolve(name: str, resolution: str, remarks: str, points=None):
	doc = frappe.get_doc(EMPLOYEE_MISTAKE, name)
	ctx = permissions.require_can_manage(doc.employee)
	if doc.acknowledgement_status != Ack.DISPUTED:
		frappe.throw(_("Only disputed mistakes can be resolved."))
	if doc.resolution_status:
		frappe.throw(_("This dispute was already resolved: {0}.").format(_(doc.resolution_status)))
	if doc.record_status != RecordStatus.ACTIVE:
		frappe.throw(_("This mistake was cancelled."))
	if resolution not in Resolution.ALL:
		frappe.throw(_("Choose Upheld, Points Reduced or Withdrawn."))
	doc.resolution_remarks = clean_text(remarks, _("Resolution remarks"), required=True)
	if resolution == Resolution.REDUCED:
		new_points = flt(points)
		if points in (None, "") or new_points < 0 or new_points >= flt(doc.points):
			frappe.throw(_("Enter reduced points between 0 and {0}.").format(flt(doc.points)))
		doc.points_before_resolution = doc.points
		doc.points = new_points
	doc.resolution_status = resolution
	doc.resolved_by = ctx.user
	doc.resolved_on = now_datetime()
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	_recheck_escalation(doc)

	from bb_performance_manager.utils import users_for_employees

	user = users_for_employees([doc.employee]).get(doc.employee)
	if user:
		notify.notify(
			[user],
			_("Your dispute about {0} was reviewed: {1}.").format((doc.mistake_title or doc.mistake), _(resolution)),
			EMPLOYEE_MISTAKE,
			doc.name,
			"dispute_resolved",
			f"mistake:{doc.name}:resolved",
		)
	return doc


def cancel(name: str, reason: str):
	doc = frappe.get_doc(EMPLOYEE_MISTAKE, name)
	ctx = permissions.require_can_manage(doc.employee)
	if doc.record_status == RecordStatus.CANCELLED:
		return doc
	doc.record_status = RecordStatus.CANCELLED
	doc.cancel_reason = clean_text(reason, _("Reason for cancelling"), required=True)
	doc.cancelled_by = ctx.user
	doc.cancelled_on = now_datetime()
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	_recheck_escalation(doc)
	return doc


def withdraw_automatic(doc, reason: str):
	"""System cancellation of an automatic mistake whose source no longer applies (reconciliation)."""
	if doc.record_status == RecordStatus.CANCELLED:
		return False
	doc.record_status = RecordStatus.CANCELLED
	doc.cancel_reason = reason
	doc.cancelled_by = "Administrator"
	doc.cancelled_on = now_datetime()
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	_recheck_escalation(doc)
	return True


# ---------------------------------------------------------------------------- scheduler
def _auto_acknowledge(doc):
	doc.acknowledgement_status = Ack.AUTO
	doc.acknowledged_on = now_datetime()
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)


def auto_acknowledge_due(batch: int = 500) -> int:
	"""Mark Pending mistakes past their deadline as Auto-Acknowledged. Disputes are never touched."""
	if not setting_check("enable_auto_acknowledgement"):
		return 0
	names = frappe.get_all(
		EMPLOYEE_MISTAKE,
		filters={
			"acknowledgement_status": Ack.PENDING,
			"record_status": RecordStatus.ACTIVE,
			"acknowledgement_deadline": ["<=", now_datetime()],
		},
		pluck="name",
		order_by="acknowledgement_deadline asc",
		limit=cint(batch),
	)
	done = 0
	for name in names:
		doc = frappe.get_doc(EMPLOYEE_MISTAKE, name, for_update=True)
		if doc.acknowledgement_status != Ack.PENDING:  # answered since the query ran
			continue
		_auto_acknowledge(doc)
		done += 1
	return done


# ---------------------------------------------------------------------------- views
EMPLOYEE_VIEW_FIELDS = (
	"name",
	"employee",
	"employee_name",
	"employee_image",
	"department",
	"designation",
	"mistake",
	"mistake_title",
	"category",
	"points",
	"default_points",
	"points_overridden",
	"mistake_date",
	"mistake_time",
	"description",
	"identified_by",
	"identified_by_name",
	"proof_photo",
	"explanation_audio",
	"acknowledgement_audio",
	"recorded_by",
	"recorded_on",
	"acknowledgement_status",
	"acknowledgement_deadline",
	"acknowledged_on",
	"employee_comments",
	"dispute_reason",
	"disputed_on",
	"resolution_status",
	"resolved_on",
	"resolution_remarks",
	"points_before_resolution",
	"record_status",
	"cancel_reason",
	"source_type",
)
MANAGEMENT_EXTRA_FIELDS = (
	"override_reason",
	"resolved_by",
	"cancelled_by",
	"cancelled_on",
	"source_doctype",
	"source_name",
)


def serialize(doc, for_management: bool = False) -> dict:
	fields = EMPLOYEE_VIEW_FIELDS + (MANAGEMENT_EXTRA_FIELDS if for_management else ())
	out = {f: doc.get(f) for f in fields}
	from bb_performance_manager.utils import display_name

	out["recorded_by_name"] = (
		display_name(doc.recorded_by) if doc.recorded_by != "Administrator" else _("System")
	)
	if for_management and doc.resolved_by:
		out["resolved_by_name"] = display_name(doc.resolved_by)
	return out
