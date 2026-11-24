"""Staff referrals: submission, resume upload, review and status tracking.

Privacy
-------
* Candidate details are personal data. Only the referring employee (their own referrals) and
  users holding a role in Settings > "Who reviews referrals" can read them. Management scope
  over employees does not apply: candidates are not employees.
* The referrer sees the status and the "note for the referrer"; reviewers' internal notes never
  leave the review side.
* Resumes (PDF/DOC/DOCX, 5 MB) are private files attached to the referral; the same rule governs
  who can open them.

Duplicates: the same mobile number cannot be referred again while an earlier referral of it is
still open (Submitted to Shortlisted). The message does not reveal who referred them.
Spam guard: Settings > "Referrals one employee may submit per day" (10).
"""

import os
import re

import frappe
from frappe import _
from frappe.utils import cint, now_datetime, today, validate_email_address

from bb_performance_manager import permissions
from bb_performance_manager.constants import STAFF_REFERRAL, Referral
from bb_performance_manager.services import notify
from bb_performance_manager.utils import get_settings

RESUME_EXTENSIONS = {"pdf", "doc", "docx"}
RESUME_MAX_BYTES = 5 * 1024 * 1024
TEXT_MAX = 1000
SHORT_MAX = 140


# ---------------------------------------------------------------------------- who reviews
def reviewer_roles() -> set[str]:
	return {r.role for r in get_settings().get("referral_reviewer_roles") or [] if r.role}


def is_reviewer(user: str | None = None) -> bool:
	ctx = permissions.get_context(user)
	return ctx.is_admin or bool(ctx.roles & reviewer_roles())


def can_read(doc, user: str | None = None) -> bool:
	if is_reviewer(user):
		return True
	return doc.get("referred_by_user") == (user or frappe.session.user)


def require_reviewer():
	ctx = permissions.require_login()
	if not is_reviewer():
		frappe.throw(_("Only referral reviewers can do this."), frappe.PermissionError)
	return ctx


# ---------------------------------------------------------------------------- helpers
def mobile_key(mobile: str) -> str:
	"""Last 10 digits, so +91 98765 43210 and 9876543210 match."""
	digits = re.sub(r"\D", "", mobile or "")
	return digits[-10:]


def _text(value, label, required=False, limit=TEXT_MAX):
	text = (value or "").strip()
	if required and not text:
		frappe.throw(_("{0} is required.").format(label))
	if len(text) > limit:
		frappe.throw(_("{0} is too long (at most {1} characters).").format(label, limit))
	return text


# ---------------------------------------------------------------------------- referrer actions
def submit(
	candidate_name: str,
	mobile_number: str,
	position: str,
	email: str | None = None,
	qualification: str | None = None,
	experience: str | None = None,
	remarks: str | None = None,
):
	emp = permissions.require_employee()
	user = frappe.session.user
	digits = re.sub(r"\D", "", mobile_number or "")
	if not 10 <= len(digits) <= 13:
		frappe.throw(_("Enter a valid mobile number (10 digits, optionally with the country code)."))
	email = _text(email, _("Email"), limit=SHORT_MAX)
	if email and not validate_email_address(email):
		frappe.throw(_("Enter a valid email address or leave it empty."))
	key = mobile_key(mobile_number)

	limit = cint(get_settings().referral_daily_limit)
	if (
		limit
		and frappe.db.count(STAFF_REFERRAL, {"referred_by": emp.name, "referral_date": today()}) >= limit
	):
		frappe.throw(_("You can submit up to {0} referrals a day. Please try again tomorrow.").format(limit))
	if frappe.db.exists(STAFF_REFERRAL, {"mobile_key": key, "status": ["in", Referral.OPEN]}):
		frappe.throw(
			_("This candidate has already been referred and is being considered. Thank you!"),
			title=_("Already referred"),
		)

	doc = frappe.get_doc(
		{
			"doctype": STAFF_REFERRAL,
			"candidate_name": _text(candidate_name, _("Candidate name"), required=True, limit=SHORT_MAX),
			"mobile_number": mobile_number.strip(),
			"email": email or None,
			"position": _text(position, _("Position interested in"), required=True, limit=SHORT_MAX),
			"qualification": _text(qualification, _("Qualification"), limit=SHORT_MAX),
			"experience": _text(experience, _("Experience"), limit=SHORT_MAX),
			"remarks": _text(remarks, _("Remarks")),
			"referred_by": emp.name,
			"referred_by_user": user,
			"referral_date": today(),
			"status": Referral.SUBMITTED,
			"mobile_key": key,
		}
	)
	doc.flags.epms_service = True
	doc.insert(ignore_permissions=True)
	reviewers = [u for u in _reviewer_users() if u != user]
	notify.notify(
		reviewers,
		_("New referral from {0}: {1} for {2}.").format(emp.employee_name, doc.candidate_name, doc.position),
		STAFF_REFERRAL,
		doc.name,
		"referral_submitted",
		f"referral:{doc.name}:submitted",
	)
	return doc


def save_resume(name: str, filename: str, content: bytes) -> dict:
	"""The referrer attaches (or replaces) the resume while the referral is still Submitted."""
	doc = frappe.get_doc(STAFF_REFERRAL, name)
	if doc.referred_by_user != frappe.session.user:
		frappe.throw(_("You can only attach a resume to your own referral."), frappe.PermissionError)
	if doc.status != Referral.SUBMITTED:
		frappe.throw(_("The referral is already being reviewed; the resume can no longer be changed."))
	ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
	if ext not in RESUME_EXTENSIONS:
		frappe.throw(_("Attach the resume as PDF, DOC or DOCX."))
	if not content:
		frappe.throw(_("The file is empty."))
	if len(content) > RESUME_MAX_BYTES:
		frappe.throw(_("The file is larger than 5 MB."))
	f = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{doc.name}-resume.{ext}",
			"attached_to_doctype": STAFF_REFERRAL,
			"attached_to_name": doc.name,
			"is_private": 1,
			"content": content,
		}
	)
	f.flags.ignore_permissions = True
	_insert_file(f)
	doc.resume = f.file_url
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	return {"file_url": f.file_url, "file_name": f.file_name}


# ---------------------------------------------------------------------------- reviewer actions
def update_status(name: str, status: str, note: str | None = None, internal_notes: str | None = None):
	ctx = require_reviewer()
	doc = frappe.get_doc(STAFF_REFERRAL, name, for_update=True)
	if doc.referred_by_user == ctx.user:
		frappe.throw(_("You cannot review a candidate you referred."), frappe.PermissionError)
	if status not in Referral.ALL or status == Referral.SUBMITTED:
		frappe.throw(_("Choose Under Review, Contacted, Shortlisted, Rejected or Hired."))
	if doc.status in Referral.FINAL:
		frappe.throw(_("This candidate was hired; the referral is closed."))
	if status == doc.status and note is None and internal_notes is None:
		return doc
	if note is not None:
		doc.status_note = _text(note, _("Note for the referrer"))
	if internal_notes is not None:
		doc.internal_notes = _text(internal_notes, _("Internal notes"))
	changed = status != doc.status
	doc.status = status
	doc.status_updated_by = ctx.user
	doc.status_updated_on = now_datetime()
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	if changed and doc.referred_by_user:
		notify.notify(
			[doc.referred_by_user],
			_("Your referral of {0} is now: {1}.").format(doc.candidate_name, _(status)),
			STAFF_REFERRAL,
			doc.name,
			"referral_status",
			f"referral:{doc.name}:{status}:{doc.status_updated_on.isoformat()}",
		)
	return doc


def _reviewer_users() -> list[str]:
	roles = reviewer_roles()
	if not roles:
		return []
	users = set(
		frappe.get_all(
			"Has Role", filters={"role": ["in", list(roles)], "parenttype": "User"}, pluck="parent"
		)
	)
	return frappe.get_all(
		"User",
		filters=[
			["name", "in", list(users) or [""]],
			["enabled", "=", 1],
			["name", "not in", ("Administrator", "Guest")],
		],
		pluck="name",
	)


# ---------------------------------------------------------------------------- views
REFERRER_FIELDS = (
	"name",
	"candidate_name",
	"mobile_number",
	"email",
	"position",
	"qualification",
	"experience",
	"remarks",
	"resume",
	"referral_date",
	"status",
	"status_note",
	"status_updated_on",
	"creation",
)
REVIEWER_FIELDS = (*REFERRER_FIELDS, "referred_by", "referred_by_name", "status_updated_by", "internal_notes")


def serialize(doc, reviewer: bool) -> dict:
	out = {f: doc.get(f) for f in (REVIEWER_FIELDS if reviewer else REFERRER_FIELDS)}
	out["can_attach_resume"] = (
		doc.referred_by_user == frappe.session.user and doc.status == Referral.SUBMITTED
	)
	out["can_update"] = (
		reviewer and doc.referred_by_user != frappe.session.user and doc.status not in Referral.FINAL
	)
	return out


def _insert_file(f):
	"""Insert an uploaded File; a damaged PDF/image gets a plain message instead of a traceback."""
	try:
		f.insert()
	except frappe.ValidationError:
		raise
	except Exception:
		frappe.log_error(title="EPMS: uploaded file could not be read")
		frappe.throw(_("This file could not be read. Save it again (or export a fresh PDF) and retry."))
