"""Escalation meeting endpoints for the /performance app. Every call checks scope server-side."""

import frappe
from frappe import _
from frappe.utils import cint, today

from bb_performance_manager import permissions
from bb_performance_manager.constants import (
	EMPLOYEE_MEETING,
	EMPLOYEE_MISTAKE,
	MEETING_TRANSITIONS,
	Meeting,
	RecordStatus,
)
from bb_performance_manager.services import escalation

PAGE_MAX = 100
LIST_FIELDS = [
	"name",
	"employee",
	"employee_name",
	"employee_image",
	"department",
	"designation",
	"escalation_level",
	"level",
	"threshold",
	"mistake_count",
	"total_points",
	"window_type",
	"window_start",
	"window_end",
	"required_by",
	"status",
	"scheduled_on",
	"meeting_date",
	"employee_acknowledged",
	"verification_status",
]


def _decorate(rows, ctx):
	day = frappe.utils.getdate(today())
	for r in rows:
		r["overdue"] = r.status in Meeting.OPEN and frappe.utils.getdate(r.required_by) < day
		if ctx.is_management:
			r["can_update"] = escalation.can_handle(r) and not (
				ctx.employee and ctx.employee.name == r.employee
			)
	return rows


@frappe.whitelist(methods=["GET"])
def team(
	view: str | None = None,
	employee: str | None = None,
	escalation_level: str | None = None,
	responsible: str | None = None,
	limit=20,
	start=0,
) -> dict:
	"""Meetings for the employees the caller manages.

	``view``: "pending" (not held yet), "completed", "overdue", "unverified" (held, awaiting
	verification) or empty for all. ``responsible="me"`` keeps the levels the caller can handle.
	"""
	ctx = permissions.require_management()
	filters = []
	scope = permissions.managed_employees()
	if scope is not None:
		filters.append(["employee", "in", list(scope) or [""]])
	if employee:
		permissions.require_can_view(employee)
		filters.append(["employee", "=", employee])
	if escalation_level in (Meeting.MANAGER, Meeting.SENIOR, Meeting.MD):
		filters.append(["escalation_level", "=", escalation_level])
	if responsible == "me":
		filters.append(["level", "<=", permissions.management_level(ctx)])
		if ctx.employee:
			filters.append(["employee", "!=", ctx.employee.name])
	if view == "pending":
		filters.append(["status", "in", Meeting.OPEN])
	elif view == "completed":
		filters.append(["status", "=", Meeting.COMPLETED])
	elif view == "overdue":
		filters += [["status", "in", Meeting.OPEN], ["required_by", "<", today()]]
	elif view == "unverified":
		filters += [["status", "=", Meeting.COMPLETED], ["verification_status", "is", "not set"]]
	limit, start = min(max(cint(limit) or 20, 1), PAGE_MAX), max(cint(start), 0)
	rows = frappe.get_all(
		EMPLOYEE_MEETING,
		filters=filters,
		fields=LIST_FIELDS,
		order_by="required_by asc, creation asc",
		limit_start=start,
		limit_page_length=limit,
		ignore_permissions=True,
	)
	counts = {
		"pending": frappe.db.count(
			EMPLOYEE_MEETING, [*_scope_filters(scope), ["status", "in", Meeting.OPEN]]
		),
		"overdue": frappe.db.count(
			EMPLOYEE_MEETING,
			[*_scope_filters(scope), ["status", "in", Meeting.OPEN], ["required_by", "<", today()]],
		),
		"unverified": frappe.db.count(
			EMPLOYEE_MEETING,
			[
				*_scope_filters(scope),
				["status", "=", Meeting.COMPLETED],
				["verification_status", "is", "not set"],
			],
		),
	}
	return {
		"rows": _decorate(rows, ctx),
		"total": frappe.db.count(EMPLOYEE_MEETING, filters),
		"counts": counts,
	}


def _scope_filters(scope):
	return [["employee", "in", list(scope) or [""]]] if scope is not None else []


@frappe.whitelist(methods=["GET"])
def mine() -> dict:
	"""The caller's own meetings (to see what is planned and acknowledge held ones)."""
	ctx = permissions.require_login()
	emp = permissions.require_employee()
	rows = frappe.get_all(
		EMPLOYEE_MEETING,
		filters={"employee": emp.name, "status": ["!=", Meeting.NOT_REQUIRED]},
		fields=[*LIST_FIELDS, "remarks", "employee_commitment", "employee_acknowledged_on"],
		order_by="creation desc",
		limit_page_length=50,
		ignore_permissions=True,
	)
	for r in rows:
		r["needs_acknowledgement"] = r.status == Meeting.COMPLETED and not r.employee_acknowledged
	return {"rows": _decorate(rows, ctx)}


@frappe.whitelist(methods=["GET"])
def get(name: str) -> dict:
	doc = frappe.get_doc(EMPLOYEE_MEETING, name)
	ctx = permissions.require_can_view(doc.employee)
	own = bool(ctx.employee and ctx.employee.name == doc.employee)
	if own and doc.status == Meeting.NOT_REQUIRED:
		frappe.throw(_("This meeting is no longer required."), frappe.DoesNotExistError)
	out = escalation.serialize(doc)
	out["can_update"] = not own and escalation.can_handle(doc)
	out["can_acknowledge"] = own and doc.status == Meeting.COMPLETED and not doc.employee_acknowledged
	out["can_verify"] = (
		out["can_update"]
		and doc.status == Meeting.COMPLETED
		and not doc.verification_status
		and (doc.conducted_by != ctx.user or cint(doc.level) >= 3)
	)
	out["next_statuses"] = (
		[s for s in Meeting.SETTABLE if s in MEETING_TRANSITIONS.get(doc.status, ())]
		if out["can_update"] and doc.verification_status != "Verified"
		else []
	)
	# the mistakes behind the meeting, so it can be discussed point by point
	window_end = doc.window_end or "2999-12-31"
	out["mistakes"] = frappe.get_all(
		EMPLOYEE_MISTAKE,
		filters={
			"employee": doc.employee,
			"record_status": RecordStatus.ACTIVE,
			"mistake_date": ["between", [doc.window_start, window_end]],
		},
		fields=[
			"name",
			"mistake",
			"mistake_title",
			"category",
			"points",
			"mistake_date",
			"acknowledgement_status",
			"resolution_status",
		],
		order_by="mistake_date asc",
		limit_page_length=100,
		ignore_permissions=True,
	)
	return out


@frappe.whitelist(methods=["POST"])
def update(
	name: str,
	status: str,
	scheduled_on: str | None = None,
	meeting_date: str | None = None,
	remarks: str | None = None,
) -> dict:
	return escalation.serialize(escalation.update(name, status, scheduled_on, meeting_date, remarks))


@frappe.whitelist(methods=["POST"])
def acknowledge(name: str, commitment: str, comments: str | None = None) -> dict:
	return escalation.serialize(escalation.acknowledge(name, commitment, comments))


@frappe.whitelist(methods=["POST"])
def verify(name: str, verified=1, remarks: str | None = None) -> dict:
	return escalation.serialize(escalation.verify(name, verified, remarks))
