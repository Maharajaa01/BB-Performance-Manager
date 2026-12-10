"""Mistake endpoints for the /performance app. Every call checks scope server-side."""

import frappe
from frappe import _
from frappe.utils import cint

from bb_performance_manager import permissions
from bb_performance_manager.constants import (
	EMPLOYEE_MISTAKE,
	MISTAKE_CATEGORY,
	MISTAKE_MASTER,
	Ack,
	RecordStatus,
	Source,
)
from bb_performance_manager.services import mistakes

PAGE_MAX = 100


def _page(limit, start):
	return min(max(cint(limit) or 20, 1), PAGE_MAX), max(cint(start), 0)


def _search_filters(search: str | None, with_employee: bool = False) -> list | None:
	"""OR filters matching ``search`` against the mistake title, type, category and description."""
	term = (search or "").strip()
	if not term:
		return None
	like = f"%{term}%"
	fields = ["mistake_title", "mistake", "category", "description"]
	if with_employee:
		fields += ["employee_name", "employee"]
	return [[f, "like", like] for f in fields]


def _list(filters, or_filters, order_by: str, limit, start) -> dict:
	limit, start = _page(limit, start)
	rows = frappe.get_all(
		EMPLOYEE_MISTAKE,
		filters=filters,
		or_filters=or_filters,
		fields=list(mistakes.EMPLOYEE_VIEW_FIELDS),
		order_by=order_by,
		limit_start=start,
		limit_page_length=limit,
		ignore_permissions=True,
	)
	if or_filters:
		total = len(
			frappe.get_all(
				EMPLOYEE_MISTAKE, filters=filters, or_filters=or_filters, pluck="name", ignore_permissions=True
			)
		)
	else:
		total = frappe.db.count(EMPLOYEE_MISTAKE, filters)
	return {"rows": rows, "total": total}


@frappe.whitelist(methods=["GET"])
def options() -> dict:
	"""Mistake types and the employees the caller may record against."""
	ctx = permissions.require_management()
	categories = frappe.get_all(
		MISTAKE_CATEGORY, filters={"enabled": 1}, fields=["name", "description"], order_by="name asc"
	)
	masters = frappe.get_all(
		MISTAKE_MASTER,
		filters={
			"is_active": 1,
			"source_type": Source.MANUAL,
			"category": ["in", [c.name for c in categories] or [""]],
		},
		fields=["name", "mistake_name", "category", "default_points", "description"],
		order_by="name asc",
	)
	# only categories with a manually recorded type (Attendance / Worklist ones are automatic)
	used = {m.category for m in masters}
	categories = [c for c in categories if c.name in used]
	scope = permissions.managed_employees()
	filters = {"status": "Active"}
	if scope is not None:
		filters["name"] = ["in", list(scope) or [""]]
	own = ctx.employee.name if ctx.employee else None  # nobody records against themselves
	employees = [
		e
		for e in frappe.get_all(
			"Employee",
			filters=filters,
			fields=["name", "employee_name", "image", "department", "designation"],
			order_by="employee_name asc",
			ignore_permissions=True,
		)
		if e.name != own
	]
	# whoever spotted the mistake: Posting / Higher Posting Staff (designations set in Settings)
	identifiers = mistakes.identifier_employees()
	return {
		"categories": categories,
		"mistakes": masters,
		"employees": employees,
		"identifiers": identifiers,
		"allow_points_override": bool(
			frappe.db.get_single_value("Performance Management Settings", "allow_points_override")
		),
	}


@frappe.whitelist(methods=["POST"])
def record(
	employee: str,
	mistake: str,
	mistake_date: str | None = None,
	mistake_time: str | None = None,
	description: str | None = None,
	points=None,
	override_reason: str | None = None,
	request_id: str | None = None,
	identified_by: str | None = None,
) -> dict:
	"""Multipart: the form fields above plus the photo proof as field "file" (optional), the
	mistake explanation audio as field "explanation_audio" and the acknowledgement audio as field
	"ack_audio" (both required)."""
	photo = _read_upload("file")
	ack_audio = _read_upload("ack_audio")
	explanation_audio = _read_upload("explanation_audio")
	doc = mistakes.record(
		employee,
		mistake,
		mistake_date,
		mistake_time,
		description,
		points,
		override_reason,
		request_id,
		identified_by,
		photo,
		ack_audio,
		explanation_audio,
	)
	return mistakes.serialize(doc, for_management=True)


def _read_upload(field: str):
	upload = frappe.request.files.get(field) if frappe.request and frappe.request.files else None
	limit = max(mistakes.PROOF_MAX_BYTES, mistakes.AUDIO_MAX_BYTES)
	return (upload.filename, upload.stream.read(limit + 1)) if upload else None


@frappe.whitelist(methods=["POST"])
def upload_proof(name: str, kind: str = "proof") -> dict:
	"""Multipart upload (field "file") for a mistake the caller manages. ``kind`` is "proof"
	(photo proof), "explanation" (audio explaining the mistake) or "acknowledgement" (audio of the
	staff member accepting the mistake)."""
	upload = _read_upload("file")
	if not upload:
		frappe.throw(_("Choose a file to upload."))
	field = {
		"acknowledgement": mistakes.ACK_AUDIO_FIELD,
		"explanation": mistakes.EXPLANATION_AUDIO_FIELD,
	}.get(kind, "proof_photo")
	doc = mistakes.save_proof(name, upload[0], upload[1], field)
	return mistakes.serialize(doc, for_management=True)


@frappe.whitelist(methods=["GET"])
def get(name: str) -> dict:
	doc = frappe.get_doc(EMPLOYEE_MISTAKE, name)
	ctx = permissions.require_can_view(doc.employee)
	own = bool(ctx.employee and ctx.employee.name == doc.employee)
	out = mistakes.serialize(doc, for_management=not own and ctx.is_management)
	out["can_respond"] = (
		own and doc.record_status == RecordStatus.ACTIVE and doc.acknowledgement_status == Ack.PENDING
	)
	out["can_resolve"] = (
		not own
		and permissions.can_manage_employee(doc.employee)
		and doc.acknowledgement_status == Ack.DISPUTED
		and not doc.resolution_status
		and doc.record_status == RecordStatus.ACTIVE
	)
	out["can_add_proof"] = (
		not own and permissions.can_manage_employee(doc.employee) and doc.record_status == RecordStatus.ACTIVE
	)
	out["can_cancel"] = (
		not own and permissions.can_manage_employee(doc.employee) and doc.record_status == RecordStatus.ACTIVE
	)
	return out


@frappe.whitelist(methods=["GET"])
def mine(status: str | None = None, search: str | None = None, limit=20, start=0) -> dict:
	"""The caller's own mistakes, newest first. ``status`` filters by acknowledgement."""
	emp = permissions.require_employee()
	filters = {"employee": emp.name}
	if status == "Cancelled":
		filters["record_status"] = RecordStatus.CANCELLED
	else:
		filters["record_status"] = RecordStatus.ACTIVE
		if status in Ack.ALL:
			filters["acknowledgement_status"] = status
	out = _list(filters, _search_filters(search), "mistake_date desc, creation desc", limit, start)
	out["pending"] = _pending_count(emp.name)
	return out


def _pending_count(employee: str) -> int:
	return frappe.db.count(
		EMPLOYEE_MISTAKE,
		{"employee": employee, "record_status": RecordStatus.ACTIVE, "acknowledgement_status": Ack.PENDING},
	)


@frappe.whitelist(methods=["GET"])
def team(
	employee: str | None = None,
	department: str | None = None,
	category: str | None = None,
	acknowledgement_status: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	include_cancelled=0,
	search: str | None = None,
	limit=20,
	start=0,
) -> dict:
	"""Mistakes of the employees the caller manages, with filters and paging."""
	permissions.require_management()
	filters = []
	scope = permissions.managed_employees()
	if scope is not None:
		filters.append(["employee", "in", list(scope) or [""]])
	if employee:
		permissions.require_can_view(employee)
		filters.append(["employee", "=", employee])
	if department:
		filters.append(["department", "=", department])
	if category:
		filters.append(["category", "=", category])
	if acknowledgement_status in Ack.ALL:
		filters.append(["acknowledgement_status", "=", acknowledgement_status])
	if from_date:
		filters.append(["mistake_date", ">=", from_date])
	if to_date:
		filters.append(["mistake_date", "<=", to_date])
	if not cint(include_cancelled):
		filters.append(["record_status", "=", RecordStatus.ACTIVE])
	return _list(
		filters, _search_filters(search, with_employee=True), "mistake_date desc, creation desc", limit, start
	)


@frappe.whitelist(methods=["GET"])
def disputes(resolved=0, limit=20, start=0) -> dict:
	"""Disputed mistakes awaiting (or, with resolved=1, after) a management decision."""
	permissions.require_management()
	filters = [["acknowledgement_status", "=", Ack.DISPUTED], ["record_status", "=", RecordStatus.ACTIVE]]
	filters.append(["resolution_status", "is", "set" if cint(resolved) else "not set"])
	scope = permissions.managed_employees()
	if scope is not None:
		filters.append(["employee", "in", list(scope) or [""]])
	ctx = permissions.get_context()
	if ctx.employee:
		filters.append(["employee", "!=", ctx.employee.name])
	limit, start = _page(limit, start)
	rows = frappe.get_all(
		EMPLOYEE_MISTAKE,
		filters=filters,
		fields=list(mistakes.EMPLOYEE_VIEW_FIELDS),
		order_by="disputed_on asc",
		limit_start=start,
		limit_page_length=limit,
		ignore_permissions=True,
	)
	return {"rows": rows, "total": frappe.db.count(EMPLOYEE_MISTAKE, filters)}


@frappe.whitelist(methods=["POST"])
def acknowledge(name: str, comments: str | None = None) -> dict:
	return mistakes.serialize(mistakes.acknowledge(name, comments))


@frappe.whitelist(methods=["POST"])
def dispute(name: str, reason: str, comments: str | None = None) -> dict:
	return mistakes.serialize(mistakes.dispute(name, reason, comments))


@frappe.whitelist(methods=["POST"])
def resolve(name: str, resolution: str, remarks: str, points=None) -> dict:
	return mistakes.serialize(mistakes.resolve(name, resolution, remarks, points), for_management=True)


@frappe.whitelist(methods=["POST"])
def cancel(name: str, reason: str) -> dict:
	if not reason:
		frappe.throw(_("Say why this mistake is being cancelled."))
	return mistakes.serialize(mistakes.cancel(name, reason), for_management=True)
