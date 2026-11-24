"""Staff referral endpoints for the /performance app. Every call checks access server-side."""

import frappe
from frappe import _
from frappe.utils import cint

from bb_performance_manager import permissions
from bb_performance_manager.constants import STAFF_REFERRAL, Referral
from bb_performance_manager.services import referrals

PAGE_MAX = 100


@frappe.whitelist(methods=["POST"])
def submit(
	candidate_name: str,
	mobile_number: str,
	position: str,
	email: str | None = None,
	qualification: str | None = None,
	experience: str | None = None,
	remarks: str | None = None,
) -> dict:
	doc = referrals.submit(candidate_name, mobile_number, position, email, qualification, experience, remarks)
	return referrals.serialize(doc, reviewer=False)


@frappe.whitelist(methods=["POST"])
def upload_resume(name: str) -> dict:
	"""Multipart upload (field "file") of the candidate's resume."""
	upload = frappe.request.files.get("file") if frappe.request and frappe.request.files else None
	if not upload:
		frappe.throw(_("Choose the resume file."))
	return referrals.save_resume(name, upload.filename, upload.stream.read(referrals.RESUME_MAX_BYTES + 1))


@frappe.whitelist(methods=["GET"])
def mine(limit=20, start=0) -> dict:
	emp = permissions.require_employee()
	filters = {"referred_by": emp.name}
	rows = frappe.get_all(
		STAFF_REFERRAL,
		filters=filters,
		fields=list(referrals.REFERRER_FIELDS),
		order_by="creation desc",
		limit_start=max(cint(start), 0),
		limit_page_length=min(max(cint(limit) or 20, 1), PAGE_MAX),
	)
	counts = {s: frappe.db.count(STAFF_REFERRAL, {**filters, "status": s}) for s in Referral.ALL}
	return {"rows": rows, "total": frappe.db.count(STAFF_REFERRAL, filters), "counts": counts}


@frappe.whitelist(methods=["GET"])
def get(name: str) -> dict:
	doc = frappe.get_doc(STAFF_REFERRAL, name)
	permissions.require_login()
	if not referrals.can_read(doc):
		frappe.throw(_("You do not have access to this referral."), frappe.PermissionError)
	return referrals.serialize(doc, reviewer=referrals.is_reviewer())


@frappe.whitelist(methods=["GET"])
def review_list(
	status: str | None = None,
	search: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	limit=20,
	start=0,
) -> dict:
	referrals.require_reviewer()
	filters = []
	if status in Referral.ALL:
		filters.append(["status", "=", status])
	if from_date:
		filters.append(["referral_date", ">=", from_date])
	if to_date:
		filters.append(["referral_date", "<=", to_date])
	or_filters = None
	if search and search.strip():
		like = f"%{search.strip()}%"
		or_filters = [
			["candidate_name", "like", like],
			["position", "like", like],
			["referred_by_name", "like", like],
			["mobile_number", "like", like],
		]
	rows = frappe.get_all(
		STAFF_REFERRAL,
		filters=filters,
		or_filters=or_filters,
		fields=list(referrals.REVIEWER_FIELDS),
		order_by="creation desc",
		limit_start=max(cint(start), 0),
		limit_page_length=min(max(cint(limit) or 20, 1), PAGE_MAX),
	)
	total = len(frappe.get_all(STAFF_REFERRAL, filters=filters, or_filters=or_filters, pluck="name"))
	counts = {s: frappe.db.count(STAFF_REFERRAL, {"status": s}) for s in Referral.ALL}
	return {"rows": rows, "total": total, "counts": counts}


@frappe.whitelist(methods=["POST"])
def update_status(name: str, status: str, note: str | None = None, internal_notes: str | None = None) -> dict:
	doc = referrals.update_status(name, status, note, internal_notes)
	return referrals.serialize(doc, reviewer=True)
