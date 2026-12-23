"""GK examinations: allocation, the timed attempt, grading, results, reminders.

Integrity rules
---------------
* Correct answers and explanations never leave the server before the attempt is submitted:
  the employee's state and question payloads omit them, and employees have no desk access.
* When an attempt starts, the paper's questions (text, options, answer, marks, time limit) are
  copied into the attempt. Editing the bank later cannot change a test in progress or its review.
* Time is the server's clock. The test deadline is min(start + duration, window close). A
  question's clock starts the first time it is opened; answers after its limit are refused.
  ``GRACE_SECONDS`` absorbs network delay only. The browser timer is a display.
* An attempt is submitted by the employee, by the first request after its deadline, or by the
  scheduler; a test never started is Missed when its window closes.

Time per question, first non-zero of: the allocation's "Time per question", the paper row's
limit, the question's own limit, Settings > "Default time per question" (0 everywhere: none).
Marks: the paper row's marks (which default to the question's). No negative marking.

Retest: a failed test is flagged "Retest due" and its allocator (else the employee's managers) is
told. Management then schedules the retest (``schedule_retest``), a new allocation linked back
through ``retest_of`` with the next ``attempt_no``. Cancelling or missing that retest makes it
due again; a failed retest is due its own retest.

Team Performance: each answer chosen wrong adds Settings > "Penalty points per wrong GK answer"
to the employee's penalty points, fixed on the test as ``penalty_points`` when it is submitted
and counted in the period of the submission date. Skipped questions add nothing. A retest adds
no wrong-answer points and is left out of the GK average, so only the first attempt counts.
A test that closes without being taken (Missed) adds Settings > "Penalty points for a missed GK
test", or "Penalty points for a missed retest" when it was a retest, fixed on the test when it is
marked Missed and counted in the period of the day its window closed.
"""

import datetime
import hashlib
import random
import re

import frappe
from frappe import _
from frappe.utils import (
	add_to_date,
	cint,
	flt,
	get_datetime,
	get_time,
	getdate,
	now_datetime,
)

from bb_performance_manager import permissions
from bb_performance_manager.constants import GK_ALLOCATION, GK_PAPER, GK_QUESTION, Exam
from bb_performance_manager.services import notify
from bb_performance_manager.utils import get_settings, users_for_employees

OPEN = (Exam.SCHEDULED, Exam.IN_PROGRESS)


# ---------------------------------------------------------------------------- pure helpers
def question_key(text: str) -> str:
	"""Duplicate key: case, spacing and trailing punctuation do not make a question new."""
	norm = re.sub(r"\s+", " ", (text or "").strip().lower())
	norm = re.sub(r"[\s?.!:;,]+$", "", norm)
	return hashlib.sha1(norm.encode()).hexdigest()[:20]


def resolve_limit(allocation_seconds, row_seconds, question_seconds, default_seconds) -> int:
	for value in (allocation_seconds, row_seconds, question_seconds, default_seconds):
		if cint(value) > 0:
			return cint(value)
	return 0


def _grace(dt) -> datetime.datetime:
	return get_datetime(dt) + datetime.timedelta(seconds=Exam.GRACE_SECONDS)


def question_expired(row, now=None) -> bool:
	if not cint(row.time_limit_seconds) or not row.shown_on:
		return False
	now = now or now_datetime()
	return now > _grace(get_datetime(row.shown_on) + datetime.timedelta(seconds=cint(row.time_limit_seconds)))


# ---------------------------------------------------------------------------- allocation
OPEN_24_HOURS_MINUTES = 24 * 60


def _active_paper(paper: str):
	p = frappe.db.get_value(
		GK_PAPER,
		paper,
		["name", "is_active", "total_marks", "total_questions", "default_duration_minutes"],
		as_dict=True,
	)
	if not p or not p.is_active:
		frappe.throw(_("Choose an active question paper."))
	if not cint(p.total_questions):
		frappe.throw(_("This question paper has no questions."))
	return p


def _window(test_date, start_time, end_time, duration: int):
	"""Validated (test_date, window_start, window_end) for a test of ``duration`` minutes."""
	test_date = getdate(test_date)
	window_start = datetime.datetime.combine(test_date, get_time(start_time))
	window_end = datetime.datetime.combine(test_date, get_time(end_time))
	if window_end <= window_start:
		frappe.throw(_("The end time must be after the start time."))
	if window_end <= now_datetime():
		frappe.throw(_("The test window has already closed. Choose a later date or time."))
	window_minutes = int((window_end - window_start).total_seconds() // 60)
	if duration > window_minutes:
		frappe.throw(
			_("The duration ({0} min) is longer than the test window ({1} min).").format(
				duration, window_minutes
			)
		)
	return test_date, window_start, window_end


def _window_24_hours(duration: int):
	"""(test_date, window_start, window_end) for a test open from now for 24 hours."""
	if duration > OPEN_24_HOURS_MINUTES:
		frappe.throw(
			_("The duration ({0} min) is longer than the 24-hour window.").format(duration)
		)
	window_start = now_datetime().replace(second=0, microsecond=0)
	return window_start.date(), window_start, window_start + datetime.timedelta(hours=24)


def _passing(passing_marks, p) -> float:
	passing = flt(passing_marks)
	if passing <= 0 or passing > flt(p.total_marks):
		frappe.throw(
			_("Passing marks must be between 0 and the paper's total of {0}.").format(flt(p.total_marks))
		)
	return passing


def _create(p, employee, batch, allocated_by, test_date, window_start, window_end, duration, **extra):
	doc = frappe.get_doc(
		{
			"doctype": GK_ALLOCATION,
			"paper": p.name,
			"employee": employee,
			"status": Exam.SCHEDULED,
			"batch": batch,
			"allocated_by": allocated_by,
			"test_date": test_date,
			"window_start": window_start,
			"window_end": window_end,
			"duration_minutes": duration,
			"total_questions": cint(p.total_questions),
			"total_marks": flt(p.total_marks),
			"allocation_key": f"{batch}:{employee}",
			**extra,
		}
	)
	doc.flags.epms_service = True
	doc.insert(ignore_permissions=True)
	return doc


def clock_12h(value) -> str:
	"""12-hour time, e.g. 3:05 pm."""
	dt = get_datetime(value)
	return f"{dt.hour % 12 or 12}:{dt.minute:02d} {'am' if dt.hour < 12 else 'pm'}"


def when_12h(value) -> str:
	"""Site-formatted date with a 12-hour time, e.g. 15-12-2026, 3:05 pm."""
	return f"{frappe.format_value(get_datetime(value).date(), {'fieldtype': 'Date'})}, {clock_12h(value)}"


def _schedule_text(doc) -> str:
	if cint(doc.open_24_hours):
		return _("{0}, open now for 24 hours until {1} ({2} min)").format(
			doc.paper,
			when_12h(doc.window_end),
			doc.duration_minutes,
		)
	return _("{0} on {1}, {2}-{3} ({4} min)").format(
		doc.paper,
		frappe.format_value(doc.test_date, {"fieldtype": "Date"}),
		clock_12h(doc.window_start),
		clock_12h(doc.window_end),
		doc.duration_minutes,
	)


def allocate(
	paper: str,
	employees,
	test_date,
	start_time,
	end_time,
	passing_marks,
	duration_minutes=None,
	question_seconds=0,
	randomize=0,
	open_24_hours=0,
) -> dict:
	"""Allocate ``paper`` to many employees at once. Returns created and skipped (with reasons).

	``open_24_hours``: the test opens on allocation and closes 24 hours later; the date and
	times are then ignored."""
	ctx = permissions.require_management()
	p = _active_paper(paper)
	if isinstance(employees, str):
		employees = frappe.parse_json(employees)
	employees = [e for e in dict.fromkeys(employees or []) if e]
	if not employees:
		frappe.throw(_("Choose at least one employee."))

	duration = (
		cint(duration_minutes)
		or cint(p.default_duration_minutes)
		or cint(get_settings().default_test_minutes)
		or 30
	)
	open_24_hours = 1 if cint(open_24_hours) else 0
	if open_24_hours:
		test_date, window_start, window_end = _window_24_hours(duration)
	else:
		test_date, window_start, window_end = _window(test_date, start_time, end_time, duration)
	passing = _passing(passing_marks, p)

	batch = frappe.generate_hash(length=10)
	created, skipped = [], []
	busy = set(
		frappe.get_all(
			GK_ALLOCATION,
			filters={"paper": paper, "employee": ["in", employees], "status": ["in", OPEN]},
			pluck="employee",
		)
	)
	names = dict(
		frappe.get_all(
			"Employee", filters={"name": ["in", employees]}, fields=["name", "employee_name"], as_list=True
		)
	)
	for emp in employees:
		if emp not in names:
			skipped.append({"employee": emp, "reason": _("No such employee.")})
		elif not permissions.can_manage_employee(emp):
			skipped.append({"employee": emp, "reason": _("Outside the team you manage (or yourself).")})
		elif emp in busy:
			skipped.append({"employee": emp, "reason": _("Already has this paper scheduled or in progress.")})
		elif frappe.db.get_value("Employee", emp, "status") != "Active":
			skipped.append({"employee": emp, "reason": _("Not an active employee.")})
		else:
			doc = _create(
				p,
				emp,
				batch,
				ctx.user,
				test_date,
				window_start,
				window_end,
				duration,
				question_seconds=max(cint(question_seconds), 0),
				passing_marks=passing,
				randomize=1 if cint(randomize) else 0,
				open_24_hours=open_24_hours,
				# Already open: the allocation notice is the reminder.
				reminded_on=window_start if open_24_hours else None,
			)
			created.append(doc.name)
			_tell_employee(doc, _("New GK test: {0}.").format(_schedule_text(doc)), "exam_allocated")
	return {
		"batch": batch,
		"created": created,
		"skipped": skipped,
		"names": names,
		# The actual window, so the manager can tell staff when the test opens and closes.
		"window_start": str(window_start),
		"window_end": str(window_end),
		"open_24_hours": open_24_hours,
	}


# ---------------------------------------------------------------------------- retest
def schedule_retest(
	name: str,
	test_date,
	start_time,
	end_time,
	duration_minutes=None,
	question_seconds=None,
	passing_marks=None,
	paper: str | None = None,
):
	"""Schedule the retest an employee owes for a failed test.

	Defaults come from the failed test (same paper, duration, time per question, pass mark);
	a different paper may be chosen so the retest is not the reviewed questions again. The
	question order is always shuffled. A failed retest is itself due a retest, and so on."""
	failed = frappe.get_doc(GK_ALLOCATION, name, for_update=True)
	ctx = permissions.require_can_manage(failed.employee)
	if failed.status != Exam.SUBMITTED or failed.result != "Fail":
		frappe.throw(_("Only a failed test needs a retest."))
	if failed.retest and frappe.db.get_value(GK_ALLOCATION, failed.retest, "status") != Exam.CANCELLED:
		frappe.throw(_("A retest is already scheduled for this test: {0}.").format(failed.retest))
	if frappe.db.get_value("Employee", failed.employee, "status") != "Active":
		frappe.throw(_("Not an active employee."))

	p = _active_paper(paper or failed.paper)
	if frappe.db.exists(
		GK_ALLOCATION, {"paper": p.name, "employee": failed.employee, "status": ["in", OPEN]}
	):
		frappe.throw(_("{0} already has this paper scheduled or in progress.").format(failed.employee_name))
	duration = cint(duration_minutes) or cint(failed.duration_minutes) or cint(p.default_duration_minutes) or 30
	test_date, window_start, window_end = _window(test_date, start_time, end_time, duration)
	passing = _passing(
		passing_marks if flt(passing_marks) else (failed.passing_marks if p.name == failed.paper else 0), p
	)
	seconds = failed.question_seconds if question_seconds in (None, "") else question_seconds

	doc = _create(
		p,
		failed.employee,
		frappe.generate_hash(length=10),
		ctx.user,
		test_date,
		window_start,
		window_end,
		duration,
		question_seconds=max(cint(seconds), 0),
		passing_marks=passing,
		randomize=1,
		attempt_no=cint(failed.attempt_no or 1) + 1,
		retest_of=failed.name,
	)
	failed.retest = doc.name
	failed.retest_due = 0
	failed.flags.epms_service = True
	failed.save(ignore_permissions=True)
	_tell_employee(
		doc, _("Retest scheduled for {0}: {1}.").format(failed.paper, _schedule_text(doc)), "exam_retest"
	)
	return doc


def _retest_cancelled(doc):
	"""A cancelled or missed retest leaves the failed test owing one again."""
	if not doc.retest_of:
		return
	failed = frappe.get_doc(GK_ALLOCATION, doc.retest_of, for_update=True)
	if failed.retest == doc.name:
		failed.retest = None
		failed.retest_due = 1
		failed.flags.epms_service = True
		failed.save(ignore_permissions=True)


def cancel(name: str, reason: str):
	doc = frappe.get_doc(GK_ALLOCATION, name)
	permissions.require_can_manage(doc.employee)
	if doc.status != Exam.SCHEDULED:
		frappe.throw(_("Only a test that has not started can be cancelled."))
	if not (reason or "").strip():
		frappe.throw(_("Say why the test is cancelled."))
	doc.status = Exam.CANCELLED
	doc.submit_reason = reason.strip()[:140]
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	_retest_cancelled(doc)
	return doc


def _tell_employee(doc, message, event, suffix=""):
	user = users_for_employees([doc.employee]).get(doc.employee)
	if user:
		notify.notify([user], message, GK_ALLOCATION, doc.name, event, f"exam:{doc.name}:{event}{suffix}")


# ---------------------------------------------------------------------------- attempt
def _own(name: str, lock: bool = False):
	emp = permissions.require_employee()
	doc = frappe.get_doc(GK_ALLOCATION, name, for_update=lock)
	if doc.employee != emp.name:
		frappe.throw(_("This test is not allocated to you."), frappe.PermissionError)
	return doc


def is_past_deadline(deadline, now=None) -> bool:
	"""True once an attempt's time, grace included, has run out."""
	return (now or now_datetime()) > _grace(deadline)


def finalize_if_due(doc, now=None) -> bool:
	"""Submit an attempt whose time is up. Returns True when it submitted."""
	now = now or now_datetime()
	if doc.status == Exam.IN_PROGRESS and now > _grace(doc.deadline):
		grade(doc, Exam.TIME_UP)
		return True
	return False


def start(name: str):
	doc = _own(name, lock=True)
	now = now_datetime()
	if doc.status == Exam.IN_PROGRESS:
		# resuming; past the deadline this submits instead (callers see status Submitted).
		# Never throw after grading: the request would roll the grading back.
		finalize_if_due(doc, now)
		return doc
	if doc.status != Exam.SCHEDULED:
		frappe.throw(_("This test is {0}.").format(_(doc.status).lower()))
	if now < get_datetime(doc.window_start):
		frappe.throw(
			_("This test opens at {0}.").format(
				when_12h(doc.window_start)
			)
		)
	if now >= get_datetime(doc.window_end):
		frappe.throw(_("The window for this test has closed."))

	paper = frappe.get_doc(GK_PAPER, doc.paper)
	items = list(paper.questions)
	if cint(doc.randomize):
		random.Random(doc.name).shuffle(items)
	questions = {
		q.name: q
		for q in frappe.get_all(
			GK_QUESTION,
			filters={"name": ["in", [i.question for i in items]]},
			fields=[
				"name",
				"question",
				"option_a",
				"option_b",
				"option_c",
				"option_d",
				"correct_answer",
				"explanation",
				"time_limit_seconds",
			],
		)
	}
	default_seconds = cint(get_settings().default_question_seconds)
	doc.answers = []
	for seq, item in enumerate(items, start=1):
		q = questions[item.question]
		doc.append(
			"answers",
			{
				"seq": seq,
				"question": q.name,
				"question_text": q.question,
				"option_a": q.option_a,
				"option_b": q.option_b,
				"option_c": q.option_c,
				"option_d": q.option_d,
				"correct_option": q.correct_answer,
				"explanation": q.explanation,
				"marks": flt(item.marks),
				"time_limit_seconds": resolve_limit(
					doc.question_seconds, item.time_limit_seconds, q.time_limit_seconds, default_seconds
				),
			},
		)
	doc.status = Exam.IN_PROGRESS
	doc.started_on = now
	doc.deadline = min(add_to_date(now, minutes=cint(doc.duration_minutes)), get_datetime(doc.window_end))
	doc.total_questions = len(items)
	doc.total_marks = sum(flt(i.marks) for i in items)
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	return doc


def _in_progress(name: str):
	"""The caller's running attempt, or None when its time just ran out (it is then submitted).

	Time-up is a normal answer, not an error: an error would roll the grading back."""
	doc = _own(name, lock=True)
	if finalize_if_due(doc):
		return doc, False
	if doc.status != Exam.IN_PROGRESS:
		frappe.throw(_("This test is not in progress."))
	return doc, True


def _row(doc, seq):
	row = next((r for r in doc.answers if r.seq == cint(seq)), None)
	if not row:
		frappe.throw(_("No question {0} in this test.").format(seq))
	return row


def open_question(name: str, seq):
	"""Show one question; its own clock starts the first time it is opened.
	Returns (doc, row), or (doc, None) when the test's time ran out and it was submitted."""
	doc, running = _in_progress(name)
	if not running:
		return doc, None
	row = _row(doc, seq)
	if not row.shown_on:
		row.shown_on = now_datetime()
		frappe.db.set_value("GK Test Answer", row.name, "shown_on", row.shown_on, update_modified=False)
	return doc, row


def answer(name: str, seq, option: str | None):
	"""Save (or clear, with an empty option) the answer to one question.
	Returns (doc, row), or (doc, None) when the test's time ran out and it was submitted."""
	doc, running = _in_progress(name)
	if not running:
		return doc, None
	row = _row(doc, seq)
	option = (option or "").strip().upper()
	if option and option not in Exam.OPTIONS:
		frappe.throw(_("Choose A, B, C or D."))
	now = now_datetime()
	if not row.shown_on:
		row.shown_on = now
	if question_expired(row, now):
		frappe.throw(
			_("The time for question {0} is over; its answer is locked.").format(row.seq),
			title=_("Question locked"),
		)
	row.selected_option = option or None
	row.answered_on = now if option else None
	frappe.db.set_value(
		"GK Test Answer",
		row.name,
		{"shown_on": row.shown_on, "selected_option": row.selected_option, "answered_on": row.answered_on},
		update_modified=False,
	)
	return doc, row


def submit(name: str):
	doc = _own(name, lock=True)
	if finalize_if_due(doc):
		return doc
	if doc.status != Exam.IN_PROGRESS:
		frappe.throw(_("This test is not in progress."))
	now = now_datetime()
	pending = [r.seq for r in doc.answers if not r.selected_option and not question_expired(r, now)]
	if pending:
		frappe.throw(
			_("Answer every question before submitting. Still open: {0}.").format(
				", ".join(str(x) for x in sorted(pending))
			),
			title=_("Test not complete"),
		)
	grade(doc, Exam.BY_EMPLOYEE)
	return doc


def grade(doc, reason: str):
	doc.reload()  # answers were saved row by row
	attempted = correct = 0
	obtained = 0.0
	for r in doc.answers:
		r.is_correct = 1 if r.selected_option and r.selected_option == r.correct_option else 0
		r.marks_awarded = flt(r.marks) if r.is_correct else 0
		attempted += 1 if r.selected_option else 0
		correct += r.is_correct
		obtained += r.marks_awarded
	total = sum(flt(r.marks) for r in doc.answers)
	doc.attempted = attempted
	doc.correct = correct
	doc.incorrect = attempted - correct
	doc.unanswered = len(doc.answers) - attempted
	doc.total_marks = total
	doc.marks_obtained = obtained
	doc.percentage = round(obtained / total * 100, 2) if total else 0
	doc.result = "Pass" if obtained >= flt(doc.passing_marks) else "Fail"
	doc.penalty_points = penalty_points(doc)
	doc.retest_due = 1 if doc.result == "Fail" else 0
	doc.status = Exam.SUBMITTED
	doc.submitted_on = now_datetime()
	doc.submit_reason = reason
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	if result_visible(doc, for_employee=True):
		_tell_employee(doc, _("Your result for {0} is ready.").format(doc.paper), "exam_result")
	if doc.retest_due:
		_tell_retest_due(doc)


def _tell_retest_due(doc):
	"""The manager who allocated the test (else every manager of the employee) schedules the retest."""
	allocator = doc.allocated_by if frappe.db.get_value("User", doc.allocated_by, "enabled") else None
	recipients = (
		[allocator]
		if allocator and permissions.can_manage_employee(doc.employee, allocator)
		else notify.managers_of(doc.employee)
	)
	notify.notify(
		recipients,
		_("{0} failed {1} ({2}/{3}). Schedule a retest.").format(
			doc.employee_name, doc.paper, flt(doc.marks_obtained), flt(doc.total_marks)
		),
		GK_ALLOCATION,
		doc.name,
		"exam_retest_due",
		f"exam:{doc.name}:exam_retest_due",
	)


def is_retest(doc) -> bool:
	return bool(doc.retest_of) or cint(doc.attempt_no) > 1


def penalty_points(doc) -> float:
	"""Team Performance points for a graded test: wrong answers x the setting; none for a retest."""
	if is_retest(doc):
		return 0.0
	return cint(doc.incorrect) * max(flt(get_settings().gk_wrong_answer_points), 0)


def missed_points(doc) -> float:
	"""Team Performance points for a test that closed without being taken."""
	s = get_settings()
	return max(flt(s.gk_missed_retest_points if is_retest(doc) else s.gk_missed_test_points), 0)


def mark_missed(doc):
	doc.status = Exam.MISSED
	doc.penalty_points = missed_points(doc)
	doc.flags.epms_service = True
	doc.save(ignore_permissions=True)
	_retest_cancelled(doc)


# ---------------------------------------------------------------------------- results
def result_visible(doc, for_employee: bool) -> bool:
	if doc.status != Exam.SUBMITTED:
		return False
	if not for_employee:
		return True
	rule = get_settings().result_visibility
	if rule == Exam.RESULT_HIDDEN:
		return False
	if rule == Exam.RESULT_AFTER_WINDOW:
		return now_datetime() >= get_datetime(doc.window_end)
	return True


def state(doc) -> dict:
	"""What the exam screen needs. Never contains answers' correctness or explanations."""
	now = now_datetime()
	questions = []
	for r in sorted(doc.answers, key=lambda r: r.seq):
		limit = cint(r.time_limit_seconds)
		left = None
		if limit and r.shown_on:
			left = max(
				0, int((get_datetime(r.shown_on) + datetime.timedelta(seconds=limit) - now).total_seconds())
			)
		questions.append(
			{
				"seq": r.seq,
				"marks": flt(r.marks),
				"time_limit_seconds": limit,
				"opened": bool(r.shown_on),
				"seconds_left": left,
				"locked": question_expired(r, now),
				"selected_option": r.selected_option,
			}
		)
	return {
		"name": doc.name,
		"paper": doc.paper,
		"status": doc.status,
		"started_on": doc.started_on,
		"deadline": doc.deadline,
		"server_now": now,
		"seconds_left": max(0, int((get_datetime(doc.deadline) - now).total_seconds()))
		if doc.deadline
		else None,
		"total_questions": doc.total_questions,
		"total_marks": doc.total_marks,
		"questions": questions,
	}


def question_payload(row) -> dict:
	now = now_datetime()
	limit = cint(row.time_limit_seconds)
	return {
		"seq": row.seq,
		"question": row.question_text,
		"options": {x: row.get(f"option_{x.lower()}") for x in Exam.OPTIONS},
		"marks": flt(row.marks),
		"time_limit_seconds": limit,
		"seconds_left": (
			max(
				0, int((get_datetime(row.shown_on) + datetime.timedelta(seconds=limit) - now).total_seconds())
			)
			if limit and row.shown_on
			else None
		),
		"locked": question_expired(row, now),
		"selected_option": row.selected_option,
	}


def result(doc, for_employee: bool) -> dict:
	out = {
		"name": doc.name,
		"paper": doc.paper,
		"employee": doc.employee,
		"employee_name": doc.employee_name,
		"status": doc.status,
		"submitted_on": doc.submitted_on,
		"submit_reason": doc.submit_reason,
		"visible": result_visible(doc, for_employee),
		"attempt_no": cint(doc.attempt_no) or 1,
		"counts_in_ranking": not is_retest(doc),
		"retest_of": doc.retest_of,
	}
	if not out["visible"]:
		rule = get_settings().result_visibility
		out["message"] = (
			_("Your result will be shown after the test window closes at {0}.").format(
				when_12h(doc.window_end)
			)
			if rule == Exam.RESULT_AFTER_WINDOW and doc.status == Exam.SUBMITTED
			else _("Results for this test are shared by management.")
			if doc.status == Exam.SUBMITTED
			else _("This test closed at {0} without being taken.").format(when_12h(doc.window_end))
			if doc.status == Exam.MISSED
			else _("This test has not been submitted.")
		)
		if doc.status == Exam.MISSED:
			out["penalty_points"] = flt(doc.penalty_points)
			if out["penalty_points"]:
				out["message"] += " " + _("{0} Team Performance penalty points added.").format(
					f"{out['penalty_points']:g}"
				)
		return out
	out.update(
		{
			f: doc.get(f)
			for f in (
				"total_questions",
				"attempted",
				"correct",
				"incorrect",
				"unanswered",
				"total_marks",
				"marks_obtained",
				"percentage",
				"passing_marks",
				"result",
				"penalty_points",
			)
		}
	)
	out["retest_due"] = bool(doc.retest_due)
	out["can_schedule_retest"] = bool(
		doc.retest_due and not for_employee and permissions.can_manage_employee(doc.employee)
	)
	if doc.retest:
		out["retest"] = frappe.db.get_value(
			GK_ALLOCATION, doc.retest, ["name", "status", "window_start", "window_end"], as_dict=True
		)
	if not for_employee or cint(get_settings().show_answer_review):
		out["review"] = [
			{
				"seq": r.seq,
				"question": r.question_text,
				"options": {x: r.get(f"option_{x.lower()}") for x in Exam.OPTIONS},
				"selected_option": r.selected_option,
				"correct_option": r.correct_option,
				"is_correct": bool(r.is_correct),
				"marks": flt(r.marks),
				"marks_awarded": flt(r.marks_awarded),
				"explanation": r.explanation,
			}
			for r in sorted(doc.answers, key=lambda r: r.seq)
		]
	return out


# ---------------------------------------------------------------------------- scheduler
REMIND_BEFORE_HOURS = 24


def run_due() -> dict:
	"""Submit timed-out attempts, mark unstarted closed tests Missed, remind about upcoming ones."""
	now = now_datetime()
	out = {"auto_submitted": 0, "missed": 0, "reminded": 0}
	for name in frappe.get_all(
		GK_ALLOCATION,
		filters={
			"status": Exam.IN_PROGRESS,
			"deadline": ["<", add_to_date(now, seconds=-Exam.GRACE_SECONDS)],
		},
		pluck="name",
	):
		doc = frappe.get_doc(GK_ALLOCATION, name, for_update=True)
		if finalize_if_due(doc, now):
			out["auto_submitted"] += 1
	for name in frappe.get_all(
		GK_ALLOCATION, filters={"status": Exam.SCHEDULED, "window_end": ["<=", now]}, pluck="name"
	):
		doc = frappe.get_doc(GK_ALLOCATION, name, for_update=True)
		if doc.status == Exam.SCHEDULED:
			mark_missed(doc)
			out["missed"] += 1
	for r in frappe.get_all(
		GK_ALLOCATION,
		filters={
			"status": Exam.SCHEDULED,
			"reminded_on": ["is", "not set"],
			"window_start": ["between", [now, add_to_date(now, hours=REMIND_BEFORE_HOURS)]],
		},
		fields=["name", "employee", "paper", "window_start", "window_end"],
	):
		_tell_employee(
			frappe._dict(r),
			_("Reminder: GK test {0} opens {1} and closes {2}.").format(
				r.paper,
				when_12h(r.window_start),
				clock_12h(r.window_end),
			),
			"exam_reminder",
		)
		frappe.db.set_value(GK_ALLOCATION, r.name, "reminded_on", now, update_modified=False)
		out["reminded"] += 1
	return out


# ---------------------------------------------------------------------------- ranking
FIRST_ATTEMPT = "ifnull(retest_of, '') = '' and ifnull(attempt_no, 1) <= 1"


def penalty_totals(period, employees) -> dict[str, float]:
	"""{employee: GK penalty points} in ``period``: wrong answers of first-attempt tests submitted
	in it, plus missed tests and retests whose window closed in it."""
	employees = list(employees or [])
	if not employees:
		return {}
	data = frappe.db.sql(
		f"""select employee, sum(penalty_points) from `tab{GK_ALLOCATION}`
		where employee in %(e)s and (
			(status = %(s)s and {FIRST_ATTEMPT} and date(submitted_on) between %(start)s and %(end)s)
			or (status = %(m)s and date(window_end) between %(start)s and %(end)s)
		)
		group by employee""",
		{
			"e": tuple(employees),
			"s": Exam.SUBMITTED,
			"m": Exam.MISSED,
			"start": period.start,
			"end": period.end,
		},
	)
	return {emp: flt(points) for emp, points in data if flt(points)}


def average_percentages(period, rows) -> dict[str, float]:
	"""Tie-breaker "Higher GK exam average": minus the average percentage of first-attempt tests
	submitted in the period (lower ranks higher). Retests do not count. Employees without a
	submitted test count as 0."""
	employees = [r.employee for r in rows]
	if not employees:
		return {}
	data = frappe.db.sql(
		f"""select employee, avg(percentage) from `tab{GK_ALLOCATION}`
		where employee in %(e)s and status = %(s)s and {FIRST_ATTEMPT}
			and date(submitted_on) between %(start)s and %(end)s
		group by employee""",
		{"e": tuple(employees), "s": Exam.SUBMITTED, "start": period.start, "end": period.end},
	)
	return {emp: -flt(avg) for emp, avg in data}
