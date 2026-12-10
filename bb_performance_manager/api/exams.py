"""GK examination endpoints for the /performance app. Every call checks scope server-side.

Employee: my_tests, start, state, open_question, answer, submit, result.
Management: papers, allocate, allocations, allocation_result, cancel, retest, and the question import
(test_names, create_test_name, template, import_preview, import_revalidate, import_commit,
import_error_report).
"""

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, now_datetime

from bb_performance_manager import permissions
from bb_performance_manager.constants import GK_ALLOCATION, GK_PAPER, Exam
from bb_performance_manager.services import exams, question_import

PAGE_MAX = 100
LIST_FIELDS = [
	"name",
	"paper",
	"employee",
	"employee_name",
	"employee_image",
	"department",
	"status",
	"test_date",
	"window_start",
	"window_end",
	"duration_minutes",
	"total_questions",
	"total_marks",
	"passing_marks",
	"started_on",
	"deadline",
	"submitted_on",
	"submit_reason",
	"attempt_no",
	"retest_of",
]
RESULT_FIELDS = [
	"marks_obtained",
	"percentage",
	"result",
	"correct",
	"incorrect",
	"unanswered",
	"attempted",
	"retest_due",
	"retest",
]


def _download(filename: str, content: bytes):
	frappe.response["filename"] = filename
	frappe.response["filecontent"] = content
	frappe.response["type"] = "binary"


def _time_up(doc) -> dict:
	return {"time_up": True, "status": doc.status, "result": exams.result(doc, for_employee=True)}


# ---------------------------------------------------------------------------- employee
@frappe.whitelist(methods=["GET"])
def my_tests() -> dict:
	emp = permissions.require_employee()
	rows = frappe.get_all(
		GK_ALLOCATION,
		filters={"employee": emp.name, "status": ["!=", Exam.CANCELLED]},
		fields=LIST_FIELDS + RESULT_FIELDS,
		order_by="window_start desc",
		limit_page_length=100,
	)
	now = now_datetime()
	upcoming, available, done = [], [], []
	for r in rows:
		visible = r.status == Exam.SUBMITTED and exams.result_visible(r, for_employee=True)
		if not visible:
			for f in RESULT_FIELDS:
				r.pop(f, None)
		r["result_visible"] = visible
		if r.status == Exam.IN_PROGRESS or (
			r.status == Exam.SCHEDULED and r.window_start <= now < r.window_end
		):
			r["can_start"] = True
			available.append(r)
		elif r.status == Exam.SCHEDULED:
			upcoming.append(r)
		else:
			done.append(r)
	upcoming.sort(key=lambda r: r.window_start)
	return {"available": available, "upcoming": upcoming, "history": done, "server_now": now}


@frappe.whitelist(methods=["POST"])
def start(name: str) -> dict:
	doc = exams.start(name)
	return _time_up(doc) if doc.status == Exam.SUBMITTED else exams.state(doc)


@frappe.whitelist(methods=["GET"])
def state(name: str) -> dict:
	doc = exams._own(name)
	if doc.status == Exam.IN_PROGRESS and exams.finalize_if_due(doc):
		return _time_up(doc)
	if doc.status != Exam.IN_PROGRESS:
		frappe.throw(_("This test is not in progress."))
	return exams.state(doc)


@frappe.whitelist(methods=["POST"])
def open_question(name: str, seq) -> dict:
	doc, row = exams.open_question(name, seq)
	if row is None:
		return _time_up(doc)
	return {"question": exams.question_payload(row), "state": exams.state(doc)}


@frappe.whitelist(methods=["POST"])
def answer(name: str, seq, option: str | None = None) -> dict:
	doc, row = exams.answer(name, seq, option)
	if row is None:
		return _time_up(doc)
	return {
		"saved": True,
		"seq": row.seq,
		"selected_option": row.selected_option,
		"server_now": now_datetime(),
	}


@frappe.whitelist(methods=["POST"])
def submit(name: str) -> dict:
	doc = exams.submit(name)
	return exams.result(doc, for_employee=True)


@frappe.whitelist(methods=["GET"])
def result(name: str) -> dict:
	doc = frappe.get_doc(GK_ALLOCATION, name)
	ctx = permissions.require_can_view(doc.employee)
	own = bool(ctx.employee and ctx.employee.name == doc.employee)
	now = now_datetime()
	# an attempt whose time ran out is submitted now, as ``state`` does, even if the job is off
	exams.finalize_if_due(doc, now)
	out = exams.result(doc, for_employee=own)
	if doc.status in (Exam.SCHEDULED, Exam.IN_PROGRESS):
		# a notification link lands here before the test is taken: tell the page where to go
		closed = doc.status == Exam.SCHEDULED and now >= get_datetime(doc.window_end)
		out["window_start"] = doc.window_start
		out["window_end"] = doc.window_end
		out["window_closed"] = closed
		out["can_start"] = own and not closed and (
			doc.status == Exam.IN_PROGRESS or get_datetime(doc.window_start) <= now
		)
		if closed:
			out["message"] = _("This test closed at {0} without being taken.").format(
				frappe.format_value(doc.window_end, {"fieldtype": "Datetime"})
			)
	return out


# ---------------------------------------------------------------------------- management
@frappe.whitelist(methods=["GET"])
def papers() -> list:
	permissions.require_management()
	return frappe.get_all(
		GK_PAPER,
		filters={"is_active": 1},
		fields=[
			"name",
			"category",
			"total_questions",
			"total_marks",
			"default_duration_minutes",
			"description",
		],
		order_by="name asc",
	)


@frappe.whitelist(methods=["POST"])
def allocate(
	paper: str,
	employees,
	test_date: str,
	start_time: str,
	end_time: str,
	passing_marks,
	duration_minutes=None,
	question_seconds=0,
	randomize=0,
	open_24_hours=0,
) -> dict:
	return exams.allocate(
		paper,
		employees,
		test_date,
		start_time,
		end_time,
		passing_marks,
		duration_minutes,
		question_seconds,
		randomize,
		open_24_hours,
	)


@frappe.whitelist(methods=["GET"])
def allocations(
	status: str | None = None,
	paper: str | None = None,
	employee: str | None = None,
	batch: str | None = None,
	retest_due=None,
	result: str | None = None,
	retest_scheduled=None,
	limit=20,
	start=0,
) -> dict:
	"""``retest_due=1``: failed tests whose retest is not scheduled yet.
	``result``: Pass / Fail. ``retest_scheduled=1``: tests that already have a retest.
	Rows with a retest carry ``retest_status`` and ``retest_window_start``."""
	permissions.require_management()
	filters = []
	scope = permissions.managed_employees()
	if scope is not None:
		filters.append(["employee", "in", list(scope) or [""]])
	if employee:
		permissions.require_can_view(employee)
		filters.append(["employee", "=", employee])
	if status:
		filters.append(["status", "=", status])
	if paper:
		filters.append(["paper", "=", paper])
	if batch:
		filters.append(["batch", "=", batch])
	if cint(retest_due):
		filters.append(["retest_due", "=", 1])
	if result in ("Pass", "Fail"):
		filters.append(["result", "=", result])
	if cint(retest_scheduled):
		filters.append(["retest", "is", "set"])
	limit, start = min(max(cint(limit) or 20, 1), PAGE_MAX), max(cint(start), 0)
	rows = frappe.get_all(
		GK_ALLOCATION,
		filters=filters,
		fields=LIST_FIELDS + RESULT_FIELDS + ["batch"],
		order_by="window_start desc",
		limit_start=start,
		limit_page_length=limit,
		ignore_permissions=True,
	)
	retests = [r.retest for r in rows if r.get("retest")]
	if retests:
		info = {
			r.name: r
			for r in frappe.get_all(
				GK_ALLOCATION,
				filters={"name": ["in", retests]},
				fields=["name", "status", "result", "window_start"],
				ignore_permissions=True,
			)
		}
		for r in rows:
			if r.get("retest") in info:
				t = info[r.retest]
				r["retest_status"] = t.result if t.status == Exam.SUBMITTED and t.result else t.status
				r["retest_window_start"] = t.window_start
	return {"rows": rows, "total": frappe.db.count(GK_ALLOCATION, filters)}


@frappe.whitelist(methods=["POST"])
def cancel(name: str, reason: str) -> dict:
	doc = exams.cancel(name, reason)
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist(methods=["POST"])
def retest(
	name: str,
	test_date: str,
	start_time: str,
	end_time: str,
	duration_minutes=None,
	question_seconds=None,
	passing_marks=None,
	paper: str | None = None,
) -> dict:
	"""Schedule the retest for a failed test. Unset values repeat the failed test's settings."""
	doc = exams.schedule_retest(
		name, test_date, start_time, end_time, duration_minutes, question_seconds, passing_marks, paper
	)
	return {"name": doc.name, "status": doc.status, "attempt_no": doc.attempt_no, "retest_of": doc.retest_of}


@frappe.whitelist(methods=["GET"])
def template():
	permissions.require_management()
	_download("gk-questions-template.xlsx", question_import.template())


@frappe.whitelist(methods=["POST"])
def import_preview() -> dict:
	"""Multipart upload (field "file"). Validates every row; creates nothing."""
	upload = frappe.request.files.get("file") if frappe.request and frappe.request.files else None
	if not upload:
		frappe.throw(_("Choose the filled-in template to upload."))
	content = upload.stream.read(question_import.MAX_BYTES + 1)
	return question_import.preview(upload.filename, content, frappe.form_dict.get("category"))


@frappe.whitelist(methods=["POST"])
def import_revalidate(token: str, category: str | None = None) -> dict:
	"""Check the uploaded file again (after choosing or creating a test name). Creates nothing."""
	return question_import.revalidate(token, category)


@frappe.whitelist(methods=["POST"])
def import_commit(token: str, category: str | None = None) -> dict:
	return question_import.commit(token, category)


@frappe.whitelist(methods=["GET"])
def test_names() -> list:
	return question_import.test_names()


@frappe.whitelist(methods=["POST"])
def create_test_name(name: str, description: str | None = None) -> dict:
	return question_import.create_test_name(name, description)


@frappe.whitelist(methods=["POST"])
def import_error_report(errors):
	permissions.require_management()
	if isinstance(errors, str):
		errors = frappe.parse_json(errors)
	_download("gk-import-errors.xlsx", question_import.error_report(errors or []))
