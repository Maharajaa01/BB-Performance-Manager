"""Worklist endpoints for the /performance app. Every call checks scope server-side."""

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from bb_performance_manager import permissions
from bb_performance_manager.constants import WORKLIST_ENTRY, Worklist
from bb_performance_manager.services import worklists

PAGE_MAX = 100

# employee views -> filters
MINE_VIEWS = {
	"pending": [["status", "=", Worklist.PENDING]],
	"rejected": [["status", "=", Worklist.PENDING], ["verification_status", "in", Worklist.SENT_BACK]],
	"submitted": [["status", "=", Worklist.SUBMITTED]],
	"completed": [["status", "=", Worklist.COMPLETED]],
	"missed": [["status", "in", (Worklist.MISSED, Worklist.EXCUSED)]],
}


def _page(limit, start):
	return min(max(cint(limit) or 20, 1), PAGE_MAX), max(cint(start), 0)


def _list(filters, order_by, limit, start):
	limit, start = _page(limit, start)
	rows = frappe.get_all(
		WORKLIST_ENTRY,
		filters=filters,
		fields=list(worklists.VIEW_FIELDS),
		order_by=order_by,
		limit_start=start,
		limit_page_length=limit,
		ignore_permissions=True,
	)
	return worklists.decorate(rows), frappe.db.count(WORKLIST_ENTRY, filters)


@frappe.whitelist(methods=["GET"])
def mine(view: str = "pending", limit=20, start=0) -> dict:
	"""The caller's tasks. Views: pending, rejected, submitted, completed, missed."""
	emp = permissions.require_employee()
	base = [["employee", "=", emp.name]]
	filters = base + MINE_VIEWS.get(view, MINE_VIEWS["pending"])
	order = "due_on asc" if view in ("pending", "rejected") else "due_on desc"
	rows, total = _list(filters, order, limit, start)
	counts = {key: frappe.db.count(WORKLIST_ENTRY, base + f) for key, f in MINE_VIEWS.items()}
	counts["due_today"] = frappe.db.count(
		WORKLIST_ENTRY,
		[*base, ["status", "=", Worklist.PENDING], ["due_on", "<=", f"{frappe.utils.today()} 23:59:59"]],
	)
	return {"rows": rows, "total": total, "counts": counts}


@frappe.whitelist(methods=["GET"])
def get(name: str) -> dict:
	doc = frappe.get_doc(WORKLIST_ENTRY, name)
	ctx = permissions.require_can_view(doc.employee)
	row = worklists.decorate([frappe._dict({f: doc.get(f) for f in worklists.VIEW_FIELDS})])[0]
	own = bool(ctx.employee and ctx.employee.name == doc.employee)
	row["can_submit"] = own and row["can_submit"]
	row["can_verify"] = (
		not own
		and permissions.can_manage_employee(doc.employee)
		and doc.status == Worklist.SUBMITTED
		and doc.verification_status == Worklist.PENDING_VERIFICATION
	)
	return row


@frappe.whitelist(methods=["POST"])
def submit(name: str, remarks: str | None = None, attachment: str | None = None) -> dict:
	doc = worklists.submit(name, remarks, attachment)
	return get(doc.name)


@frappe.whitelist(methods=["POST"])
def upload_evidence(name: str) -> dict:
	"""Multipart upload (field "file") of a photo or PDF for one of the caller's open tasks."""
	upload = frappe.request.files.get("file") if frappe.request and frappe.request.files else None
	if not upload:
		frappe.throw(_("Choose a file to upload."))
	content = upload.stream.read(worklists.EVIDENCE_MAX_BYTES + 1)
	return worklists.save_evidence(name, upload.filename, content)


@frappe.whitelist(methods=["GET"])
def verify_queue(
	employee: str | None = None, worklist: str | None = None, frequency: str | None = None, limit=20, start=0
) -> dict:
	"""Submitted work waiting for verification, oldest first, for employees the caller manages."""
	ctx = permissions.require_management()
	filters = [
		["status", "=", Worklist.SUBMITTED],
		["verification_status", "=", Worklist.PENDING_VERIFICATION],
	]
	scope = permissions.managed_employees()
	if scope is not None:
		filters.append(["employee", "in", list(scope) or [""]])
	if ctx.employee:
		filters.append(["employee", "!=", ctx.employee.name])  # nobody verifies their own work
	if employee:
		permissions.require_can_view(employee)
		filters.append(["employee", "=", employee])
	if worklist:
		filters.append(["worklist", "=", worklist])
	if frequency in Worklist.FREQUENCIES:
		filters.append(["frequency", "=", frequency])
	rows, total = _list(filters, "submitted_on asc", limit, start)
	return {"rows": rows, "total": total}


@frappe.whitelist(methods=["POST"])
def verify(name: str, decision: str, remarks: str | None = None) -> dict:
	doc = worklists.verify(name, decision, remarks)
	return get(doc.name)


@frappe.whitelist(methods=["GET"])
def team(
	employee: str | None = None,
	status: str | None = None,
	worklist: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	limit=20,
	start=0,
) -> dict:
	"""Management overview of task entries, with counts by status for the same filters."""
	permissions.require_management()
	filters = []
	scope = permissions.managed_employees()
	if scope is not None:
		filters.append(["employee", "in", list(scope) or [""]])
	if employee:
		permissions.require_can_view(employee)
		filters.append(["employee", "=", employee])
	if worklist:
		filters.append(["worklist", "=", worklist])
	if from_date:
		filters.append(["due_on", ">=", f"{from_date} 00:00:00"])
	if to_date:
		filters.append(["due_on", "<=", f"{to_date} 23:59:59"])
	statuses = (Worklist.PENDING, Worklist.SUBMITTED, Worklist.COMPLETED, Worklist.MISSED, Worklist.EXCUSED)
	counts = {s: frappe.db.count(WORKLIST_ENTRY, [*filters, ["status", "=", s]]) for s in statuses}
	if status in statuses:
		filters.append(["status", "=", status])
	rows, total = _list(filters, "due_on desc", limit, start)
	return {"rows": rows, "total": total, "counts": counts, "as_of": now_datetime()}
