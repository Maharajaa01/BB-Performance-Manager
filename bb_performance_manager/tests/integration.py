"""EPMS integration checks against a real site. Nothing is ever committed.

    bench --site <site> execute bb_performance_manager.tests.integration.run

Everything runs inside one transaction that is rolled back at the end. ``frappe.db.commit`` is
patched to raise, so a stray commit fails the run instead of leaving test data behind. Settings
are read straight from the database during the run (never through the Redis document cache), and
that cache entry is cleared afterwards, so the live site never sees a test value.

Throwaway users are ``*@epms.test``; throwaway employees are created under the site's company.
"""

import time
import traceback
from contextlib import contextmanager
from unittest import mock

import frappe
from frappe.utils import add_days, add_to_date, get_datetime, getdate, now_datetime, today

from bb_performance_manager import permissions
from bb_performance_manager.constants import (
	EMPLOYEE_MISTAKE,
	MISTAKE_CATEGORY,
	MISTAKE_MASTER,
	ROLE_MANAGER,
	ROLE_MD,
	ROLE_SENIOR_MANAGER,
	SETTINGS,
	Ack,
	RecordStatus,
	Resolution,
)

DOMAIN = "epms.test"


class Fail(AssertionError):
	pass


def check(condition, message):
	if not condition:
		raise Fail(message)


def expect_error(fn, *args, exc=frappe.ValidationError, contains: str | None = None, **kwargs):
	try:
		fn(*args, **kwargs)
	except exc as e:
		if contains and contains.lower() not in str(e).lower():
			raise Fail(f"{fn.__name__}: expected error containing {contains!r}, got {e!r}") from e
		frappe.clear_messages()
		return e
	raise Fail(f"{fn.__name__}: expected {exc.__name__}, nothing was raised")


# ---------------------------------------------------------------------------- fixtures
class World(frappe._dict):
	pass


def _reset_caches():
	permissions.clear_context_cache()
	frappe.local.epms_subordinates = {}
	frappe.db.value_cache.pop(SETTINGS, None)


def set_setting(field, value):
	frappe.db.set_single_value(SETTINGS, field, value)
	_reset_caches()


def make_user(email, *roles):
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": email.split("@")[0].title(),
			"send_welcome_email": 0,
			"user_type": "System User",
		}
	)
	user.flags.no_welcome_mail = True
	user.insert(ignore_permissions=True)
	if roles:
		user.add_roles(*roles)
	return email


def make_employee(w, key, *roles, reports_to=None, joined=None, department=None):
	email = make_user(f"{key}@{DOMAIN}", *roles)
	emp = frappe.get_doc(
		{
			"doctype": "Employee",
			"naming_series": "HR-EMP-",
			"first_name": f"EPMS {key.title()}",
			"gender": frappe.db.get_value("Gender", {}, "name") or "Male",
			"date_of_birth": "1995-01-01",
			"date_of_joining": joined or add_days(today(), -400),
			"department": department,
			"company": w.company,
			"status": "Active",
			"user_id": email,
			"company_email": email,
			"reports_to": reports_to,
			"create_user_permission": 0,
		}
	)
	emp.insert(ignore_permissions=True)
	w[key] = frappe._dict(user=email, employee=emp.name)
	return w[key]


def build_world():
	w = World()
	w.company = frappe.db.get_value("Company", {}, "name")
	check(w.company, "the site needs a Company")
	make_employee(w, "md", ROLE_MD)
	make_employee(w, "senior", ROLE_SENIOR_MANAGER, reports_to=w.md.employee)
	make_employee(w, "mgr", ROLE_MANAGER, reports_to=w.senior.employee)
	make_employee(w, "staff1", reports_to=w.mgr.employee)
	make_employee(w, "staff2", reports_to=w.mgr.employee)
	make_employee(w, "outsider", reports_to=w.md.employee)  # not under the manager
	w.nobody = make_user(f"nobody@{DOMAIN}")  # a user with no employee record and no role
	# who spotted a mistake: required on every manual recording
	make_employee(w, "spotter", reports_to=w.md.employee)
	spotter_designation = "EPMS Test Spotter"
	if not frappe.db.exists("Designation", spotter_designation):
		frappe.get_doc({"doctype": "Designation", "designation_name": spotter_designation}).insert(
			ignore_permissions=True
		)
	frappe.db.set_value("Employee", w.spotter.employee, "designation", spotter_designation)
	settings = frappe.get_doc(SETTINGS)
	settings.append("identifier_designations", {"designation": spotter_designation})
	settings.save(ignore_permissions=True)
	global DEFAULT_SPOTTER
	DEFAULT_SPOTTER = w.spotter.employee

	w.category = "EPMS Test Category"
	frappe.get_doc(
		{"doctype": MISTAKE_CATEGORY, "category_name": w.category, "enabled": 1, "default_points": 1}
	).insert(ignore_permissions=True)
	w.late = "EPMS Test: Late to class"
	w.heavy = "EPMS Test: Unsafe lab practice"
	frappe.get_doc({"doctype": MISTAKE_MASTER, "mistake_name": w.late, "category": w.category}).insert(
		ignore_permissions=True
	)
	frappe.get_doc(
		{"doctype": MISTAKE_MASTER, "mistake_name": w.heavy, "category": w.category, "default_points": 3}
	).insert(ignore_permissions=True)
	set_setting("managers_see_all", 1)
	set_setting("allow_points_override", 1)
	# off here; test_duplicates turns it on (every check records within seconds)
	set_setting("duplicate_window_minutes", 0)
	set_setting("acknowledgement_period_hours", 24)
	set_setting("enable_auto_acknowledgement", 1)
	return w


@contextmanager
def as_user(user):
	previous = frappe.session.user
	frappe.set_user(user)
	_reset_caches()
	try:
		yield
	finally:
		frappe.set_user(previous)
		_reset_caches()


DEFAULT_SPOTTER = None


def record_as(user, employee, mistake, awaiting_response=True, **kw):
	"""Record a manual mistake. A manual mistake starts Agreed (the acknowledgement audio stands in for the
	employee's agreement); with ``awaiting_response`` (the default) it is put back to Pending, as
	an automatic mistake starts, so the respond / dispute / auto-acknowledge checks can use it."""
	from bb_performance_manager.services import mistakes
	from bb_performance_manager.services.mistakes import acknowledgement_deadline

	kw.setdefault("identified_by", DEFAULT_SPOTTER)
	kw.setdefault("photo", ("proof.png", PNG))
	kw.setdefault("ack_audio", ("ack.webm", AUDIO))
	kw.setdefault("explanation_audio", ("explain.webm", AUDIO))
	with as_user(user):
		doc = mistakes.record(employee, mistake, **kw)
	if awaiting_response and doc.acknowledgement_status == Ack.AGREED:
		frappe.db.set_value(
			EMPLOYEE_MISTAKE,
			doc.name,
			{
				"acknowledgement_status": Ack.PENDING,
				"acknowledged_on": None,
				"acknowledgement_deadline": acknowledgement_deadline(doc.recorded_on, 24),
			},
			update_modified=False,
		)
		doc.reload()
	return doc


# ---------------------------------------------------------------------------- checks
def test_install_defaults(w):
	from bb_performance_manager.constants import DEFAULT_CATEGORIES

	for name, _desc in DEFAULT_CATEGORIES:
		check(frappe.db.exists(MISTAKE_CATEGORY, name), f"default category {name} missing")
	check(frappe.db.get_single_value(SETTINGS, "md_threshold") == 10, "MD threshold default")
	check(
		str(frappe.db.get_single_value(SETTINGS, "daily_deadline_time")) == "23:59:00",
		"daily deadline default",
	)
	idx = frappe.db.sql("show index from `tabEmployee Mistake` where Key_name='epms_employee_date'")
	check(idx, "composite index epms_employee_date missing")


def test_deadline_rule(w):
	from bb_performance_manager.services.mistakes import acknowledgement_deadline

	check(
		acknowledgement_deadline(get_datetime("2026-11-16 15:00:00"), 24)
		== get_datetime("2026-11-18 00:00:00"),
		"Mon 15:00 + 24h must give Wed 00:00",
	)
	check(
		acknowledgement_deadline(get_datetime("2026-11-30 23:30:00"), 24)
		== get_datetime("2026-12-02 00:00:00"),
		"month boundary",
	)
	check(
		acknowledgement_deadline(get_datetime("2026-12-31 09:00:00"), 12)
		== get_datetime("2027-01-01 00:00:00"),
		"year boundary with a 12h period",
	)
	from bb_performance_manager.services.mistakes import deadline_text

	text = deadline_text("2026-11-16 00:00:00")
	check(
		text.startswith("the end of") and "15" in text and "16" not in text,
		f"midnight reads as end of the day before: {text}",
	)
	check(
		not deadline_text("2026-11-16 18:30:00").startswith("the end"), "other times print as a date and time"
	)


def test_default_points_and_snapshot(w):
	doc = record_as(w.mgr.user, w.staff1.employee, w.late, awaiting_response=False, description="Late by 20 minutes")
	check(doc.points == 1 and doc.default_points == 1 and not doc.points_overridden, "default points 1")
	check(doc.acknowledgement_status == Ack.AGREED, "a manual mistake starts Agreed (audio)")
	check(doc.acknowledged_on and not doc.acknowledgement_deadline, "agreed at recording, no deadline")
	from bb_performance_manager.services import mistakes

	with as_user(w.staff1.user):
		expect_error(mistakes.dispute, doc.name, "Not me", contains="in person")
	check(doc.recorded_by == w.mgr.user, "recorded_by is the caller")
	check(doc.category == w.category, "category fetched from master")
	heavy = record_as(w.mgr.user, w.staff1.employee, w.heavy)
	check(heavy.points == 3, "master points used (3)")
	# changing the master later must not touch recorded mistakes
	frappe.db.set_value(MISTAKE_MASTER, w.late, "default_points", 5)
	check(frappe.db.get_value(EMPLOYEE_MISTAKE, doc.name, "points") == 1, "recorded points are a snapshot")
	later = record_as(w.mgr.user, w.staff2.employee, w.late)
	check(later.points == 5, "new mistakes use the new master points")
	frappe.db.set_value(MISTAKE_MASTER, w.late, "default_points", 1)


def test_points_override(w):
	expect_error(record_as, w.mgr.user, w.staff2.employee, w.heavy, points=2, contains="say why")
	doc = record_as(w.mgr.user, w.staff2.employee, w.heavy, points=2, override_reason="First time, minor")
	check(
		doc.points == 2 and doc.points_overridden and doc.default_points == 3, "override stored with reason"
	)
	set_setting("allow_points_override", 0)
	expect_error(record_as, w.senior.user, w.staff1.employee, w.late, points=4, override_reason="x")
	set_setting("allow_points_override", 1)


def test_duplicates(w):
	set_setting("duplicate_window_minutes", 2)
	rid = "epmstest-" + frappe.generate_hash(length=12)
	first = record_as(w.mgr.user, w.outsider.employee, w.late, request_id=rid)
	again = record_as(w.mgr.user, w.outsider.employee, w.late, request_id=rid)
	check(first.name == again.name, "same request id returns the original record")
	expect_error(
		record_as,
		w.mgr.user,
		w.outsider.employee,
		w.late,
		request_id="epmstest-" + frappe.generate_hash(length=12),
		contains="minutes ago",
	)
	# another recorder, or another mistake type, is not a duplicate
	record_as(w.senior.user, w.outsider.employee, w.late)
	record_as(w.mgr.user, w.outsider.employee, w.heavy)
	expect_error(
		record_as, w.senior.user, w.outsider.employee, w.late, request_id=rid, contains="invalid request"
	)
	set_setting("duplicate_window_minutes", 0)


def test_record_requires_identifier_and_audio(w):
	before = frappe.db.count(EMPLOYEE_MISTAKE, {"employee": w.staff1.employee})
	expect_error(record_as, w.mgr.user, w.staff1.employee, w.late, identified_by=None, contains="identified")
	expect_error(
		record_as, w.mgr.user, w.staff1.employee, w.late, identified_by=w.staff2.employee, contains="from the list"
	)
	expect_error(record_as, w.mgr.user, w.staff1.employee, w.late, explanation_audio=None, contains="explanation")
	expect_error(
		record_as, w.mgr.user, w.staff1.employee, w.late, explanation_audio=("e.png", PNG), contains="audio recording"
	)
	expect_error(record_as, w.mgr.user, w.staff1.employee, w.late, photo=("proof.gif", PNG), contains="JPG")
	expect_error(record_as, w.mgr.user, w.staff1.employee, w.late, ack_audio=None, contains="audio")
	expect_error(
		record_as, w.mgr.user, w.staff1.employee, w.late, ack_audio=("ack.png", PNG), contains="audio recording"
	)
	check(frappe.db.count(EMPLOYEE_MISTAKE, {"employee": w.staff1.employee}) == before, "a rejected recording was saved")

	doc = record_as(w.mgr.user, w.staff1.employee, w.late)
	check(doc.identified_by == w.spotter.employee, "identified_by not saved")
	check(doc.proof_photo and doc.proof_photo.startswith("/private/files/"), "photo proof not attached")
	check(
		doc.explanation_audio and doc.explanation_audio.startswith("/private/files/"),
		"explanation audio not attached",
	)
	no_photo = record_as(w.mgr.user, w.staff1.employee, w.late, photo=None)
	check(not no_photo.proof_photo and no_photo.explanation_audio, "photo proof is optional")
	check(
		doc.acknowledgement_audio and doc.acknowledgement_audio.startswith("/private/files/"),
		"acknowledgement audio not attached",
	)

	# the desk cannot bypass the app (no photo, no identifier)
	desk = frappe.get_doc(
		{"doctype": EMPLOYEE_MISTAKE, "employee": w.staff2.employee, "mistake": w.late, "identified_by": w.spotter.employee}
	)
	expect_error(desk.insert, contains="Performance app")


def _image(color) -> bytes:
	"""A small real JPEG of one colour (different colours give different files)."""
	from io import BytesIO

	from PIL import Image

	buf = BytesIO()
	Image.new("RGB", (64, 48), color).save(buf, "JPEG")
	return buf.getvalue()


def http_call(user, http_method, cmd, fields=None, files=None):
	"""Run ``bb_performance_manager.api.<cmd>`` through Frappe's request handler (whitelist,
	HTTP-method check, multipart parsing), as the frontend does, as ``user``."""
	from io import BytesIO

	from frappe.handler import execute_cmd
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	data = {k: v for k, v in (fields or {}).items() if v is not None}
	if http_method == "GET":
		env = EnvironBuilder(method="GET", query_string=data).get_environ()
	else:
		for key, (filename, content) in (files or {}).items():
			data[key] = (BytesIO(content), filename)
		env = EnvironBuilder(method="POST", data=data).get_environ()
	request = Request(env)
	saved = getattr(frappe.local, "request", None)
	with as_user(user):  # set_user clears form_dict, so the request is set up after it
		frappe.local.request = request
		frappe.local.form_dict = frappe._dict(request.args if http_method == "GET" else request.form)
		try:
			return frappe._dict(execute_cmd(f"bb_performance_manager.api.{cmd}"))
		finally:
			frappe.local.request = saved
			frappe.local.form_dict = frappe._dict()


def test_record_flow_end_to_end(w):
	"""The whole manual-mistake flow as the app drives it over HTTP."""
	from bb_performance_manager.services import periods, ranking

	staff, proof, ack = w.staff2, _image("red"), AUDIO
	period = periods.period_for(periods.MONTHLY, today())
	points_before = ranking.mistake_totals(period, [staff.employee]).get(staff.employee, (0.0, 0))[0]
	pending_before = frappe.db.count(
		EMPLOYEE_MISTAKE, {"employee": staff.employee, "acknowledgement_status": Ack.PENDING}
	)
	count_before = frappe.db.count(EMPLOYEE_MISTAKE, {"employee": staff.employee})

	# 1. the form loads its options; the spotter is offered as "Identified by"
	opts = http_call(w.mgr.user, "GET", "mistakes.options")
	check(w.spotter.employee in [e.name for e in opts.identifiers], "spotter offered as identifier")
	check(staff.employee in [e.name for e in opts.employees], "staff member offered")

	fields = {
		"employee": staff.employee,
		"mistake": w.heavy,
		"mistake_date": today(),
		"mistake_time": "10:15",
		"identified_by": w.spotter.employee,
	}
	# 2. anything missing is refused over HTTP and nothing is saved
	for missing, files, words in (
		("identified_by", {"file": ("p.jpg", proof), "explanation_audio": ("e.webm", ack), "ack_audio": ("a.webm", ack)}, "identified"),
		(None, {"file": ("p.jpg", proof), "ack_audio": ("a.webm", ack)}, "explanation"),
		(None, {"file": ("p.jpg", proof), "explanation_audio": ("e.webm", ack)}, "acknowledgement audio"),
	):
		args = {k: v for k, v in fields.items() if k != missing}
		expect_error(http_call, w.mgr.user, "POST", "mistakes.record", args, files, contains=words)
	expect_error(http_call, w.mgr.user, "GET", "mistakes.record", fields, exc=frappe.PermissionError)
	check(frappe.db.count(EMPLOYEE_MISTAKE, {"employee": staff.employee}) == count_before, "refusals saved nothing")
	expect_error(  # staff cannot record
		http_call, w.staff1.user, "POST", "mistakes.record", fields,
		{"file": ("p.jpg", proof), "explanation_audio": ("e.webm", ack), "ack_audio": ("a.webm", ack)}, exc=frappe.PermissionError,
	)

	# 3. the manager records it with the photo and the audio in one request
	m = http_call(
		w.mgr.user, "POST", "mistakes.record", {**fields, "request_id": "e2e-flow-0001"},
		{"file": ("proof.jpg", proof), "explanation_audio": ("explain.webm", ack + b"e"), "ack_audio": ("ack.webm", ack)},
	)
	check(m.acknowledgement_status == Ack.AGREED, "recorded as Agreed")
	check(m.acknowledged_on and not m.acknowledgement_deadline, "acknowledged at recording, no deadline")
	check(str(m.mistake_time).startswith("10:15"), "time saved")
	check(m.identified_by == w.spotter.employee, "identified by saved")
	check(m.proof_photo and m.explanation_audio and m.acknowledgement_audio, "photo and both audios saved")
	check(len({m.proof_photo, m.explanation_audio, m.acknowledgement_audio}) == 3, "three separate files")
	for url in (m.proof_photo, m.explanation_audio, m.acknowledgement_audio):
		check(url.startswith("/private/files/"), "files are private")
		f = frappe.get_doc("File", {"file_url": url, "attached_to_name": m.name})
		check(f.attached_to_doctype == EMPLOYEE_MISTAKE, "file attached to the mistake")
		check(frappe.has_permission("File", "read", doc=f, user=staff.user), "employee can open the file")
		check(frappe.has_permission("File", "read", doc=f, user=w.mgr.user), "manager can open the file")
		check(not frappe.has_permission("File", "read", doc=f, user=w.staff1.user), "colleague cannot")
	again = http_call(
		w.mgr.user, "POST", "mistakes.record", {**fields, "request_id": "e2e-flow-0001"},
		{"file": ("proof.jpg", proof), "explanation_audio": ("explain.webm", ack + b"e"), "ack_audio": ("ack.webm", ack)},
	)
	check(again.name == m.name, "a retried submission returns the same mistake")

	# 4. the employee is told, without being asked to respond
	log = frappe.get_all(
		"Notification Log",
		filters={"for_user": staff.user, "document_name": m.name},
		fields=["subject"],
	)
	check(len(log) == 1, "employee notified once")
	check("agree" not in (log[0].subject or "").lower(), f"no request to respond: {log[0].subject}")

	# 5. the employee sees it (with the photo and the audio) but cannot agree or dispute
	view = http_call(staff.user, "GET", "mistakes.get", {"name": m.name})
	check(not view.can_respond and not view.can_add_proof, "employee cannot respond or change the files")
	check(view.acknowledgement_audio == m.acknowledgement_audio and view.proof_photo, "employee sees photo and audio")
	expect_error(http_call, staff.user, "POST", "mistakes.dispute", {"name": m.name, "reason": "No"}, contains="in person")
	expect_error(http_call, staff.user, "POST", "mistakes.acknowledge", {"name": m.name}, contains="in person")
	mine = http_call(staff.user, "GET", "mistakes.mine")
	check(m.name in [r.name for r in mine.rows], "listed in my mistakes")
	check(mine.pending == pending_before, "not counted as awaiting a response")
	dash = http_call(staff.user, "GET", "dashboard.employee")
	check(dash.pending_acknowledgements["count"] == pending_before, "dashboard: nothing new to respond to")
	check(dash.month["points"] == points_before + 3, "the points count towards the month")
	expect_error(
		http_call, staff.user, "POST", "mistakes.upload_proof", {"name": m.name, "kind": "acknowledgement"},
		{"file": ("x.jpg", proof)}, exc=frappe.PermissionError,
	)

	# 6. the manager can retake the photo or re-record the audio from the detail page
	mview = http_call(w.mgr.user, "GET", "mistakes.get", {"name": m.name})
	check(mview.can_add_proof and not mview.can_resolve, "manager may retake, nothing to resolve")
	retaken = http_call(
		w.mgr.user, "POST", "mistakes.upload_proof", {"name": m.name, "kind": "acknowledgement"},
		{"file": ("ack2.m4a", AUDIO + b"2")},
	)
	check(retaken.acknowledgement_audio != m.acknowledgement_audio, "audio replaced")
	check(retaken.proof_photo == m.proof_photo, "proof untouched by an audio re-record")
	retaken = http_call(
		w.mgr.user, "POST", "mistakes.upload_proof", {"name": m.name, "kind": "explanation"},
		{"file": ("explain2.m4a", AUDIO + b"3")},
	)
	check(retaken.explanation_audio != m.explanation_audio, "explanation audio replaced")
	retaken = http_call(
		w.mgr.user, "POST", "mistakes.upload_proof", {"name": m.name}, {"file": ("proof2.jpg", _image("yellow"))}
	)
	check(retaken.proof_photo != m.proof_photo, "proof replaced")
	expect_error(
		http_call, w.mgr.user, "POST", "mistakes.upload_proof", {"name": m.name, "kind": "acknowledgement"},
		{"file": ("x.jpg", proof)}, contains="audio recording",
	)
	expect_error(
		http_call, w.mgr.user, "POST", "mistakes.upload_proof", {"name": m.name}, {"file": ("x.gif", proof)},
		contains="JPG",
	)

	# 7. cancelling still works and takes the points back out
	http_call(w.mgr.user, "POST", "mistakes.cancel", {"name": m.name, "reason": "Recorded in error"})
	after = ranking.mistake_totals(period, [staff.employee]).get(staff.employee, (0.0, 0))[0]
	check(after == points_before, "cancelled mistake no longer counts")


def test_record_permissions(w):
	expect_error(record_as, w.staff1.user, w.staff2.employee, w.late, exc=frappe.PermissionError)
	expect_error(record_as, w.nobody, w.staff2.employee, w.late, exc=frappe.PermissionError)
	expect_error(
		record_as, w.mgr.user, w.mgr.employee, w.late, exc=frappe.PermissionError, contains="own record"
	)
	expect_error(
		record_as, w.mgr.user, w.staff1.employee, w.late, mistake_date=add_days(today(), 1), contains="future"
	)
	# manager scope: with "managers see all" off, only the Reports To subtree
	set_setting("managers_see_all", 0)
	expect_error(
		record_as, w.mgr.user, w.outsider.employee, w.heavy, exc=frappe.PermissionError, contains="outside"
	)
	record_as(w.mgr.user, w.staff2.employee, w.heavy, points=1, override_reason="scope check")
	record_as(w.senior.user, w.outsider.employee, w.heavy, points=1, override_reason="senior sees all")
	set_setting("managers_see_all", 1)


def test_acknowledge_and_dispute(w):
	from bb_performance_manager.services import mistakes

	a = record_as(w.senior.user, w.staff1.employee, w.late, description="ack test")
	b = record_as(w.senior.user, w.staff1.employee, w.heavy, description="dispute test")
	with as_user(w.staff2.user):
		expect_error(mistakes.acknowledge, a.name, exc=frappe.PermissionError, contains="your own")
	with as_user(w.mgr.user):
		expect_error(mistakes.acknowledge, a.name, exc=frappe.PermissionError)
	with as_user(w.staff1.user):
		doc = mistakes.acknowledge(a.name, "Sorry, traffic")
		check(doc.acknowledgement_status == Ack.AGREED and doc.acknowledged_on, "agreed with timestamp")
		check(doc.employee_comments == "Sorry, traffic", "comment stored")
		expect_error(mistakes.dispute, a.name, "changed my mind", contains="already responded")
		expect_error(mistakes.dispute, b.name, "   ", contains="required")
		d = mistakes.dispute(b.name, "I was supervising another class")
		check(d.acknowledgement_status == Ack.DISPUTED and d.disputed_on, "disputed")
	notified = frappe.get_all(
		"EPMS Notification",
		filters={"reference_name": b.name, "event": "mistake_disputed"},
		pluck="recipient",
	)
	check(w.mgr.user in notified and w.md.user in notified, f"managers notified of dispute: {notified}")
	check(w.staff1.user not in notified, "the disputing employee is not notified")
	recorded = frappe.get_all(
		"EPMS Notification",
		filters={"reference_name": a.name, "event": "mistake_recorded"},
		pluck="recipient",
	)
	check(recorded == [w.staff1.user], "employee notified once when the mistake was recorded")
	check(
		frappe.db.exists("Notification Log", {"for_user": w.staff1.user, "document_name": a.name}),
		"Notification Log entry for the employee",
	)


def test_resolution(w):
	from bb_performance_manager.services import mistakes

	docs = []
	for reason in ("one", "two", "three"):
		m = record_as(w.senior.user, w.staff2.employee, w.heavy, description=f"res {reason}")
		with as_user(w.staff2.user):
			mistakes.dispute(m.name, f"reason {reason}")
		docs.append(m)
	with as_user(w.staff2.user):
		expect_error(mistakes.resolve, docs[0].name, Resolution.WITHDRAWN, "self", exc=frappe.PermissionError)
	with as_user(w.mgr.user):
		expect_error(mistakes.resolve, docs[0].name, Resolution.REDUCED, "x", points=3, contains="between 0")
		expect_error(mistakes.resolve, docs[0].name, Resolution.UPHELD, "", contains="required")
		up = mistakes.resolve(docs[0].name, Resolution.UPHELD, "Timetable confirms the class")
		check(up.resolution_status == Resolution.UPHELD and up.points == 3, "upheld keeps points")
		red = mistakes.resolve(docs[1].name, Resolution.REDUCED, "Partly justified", points=1)
		check(red.points == 1 and red.points_before_resolution == 3, "reduced points kept with original")
		wd = mistakes.resolve(docs[2].name, Resolution.WITHDRAWN, "Recorded in error")
		check(wd.resolution_status == Resolution.WITHDRAWN, "withdrawn")
		expect_error(mistakes.resolve, docs[2].name, Resolution.UPHELD, "again", contains="already resolved")
	check(
		frappe.db.exists(
			"EPMS Notification",
			{"reference_name": docs[1].name, "event": "dispute_resolved", "recipient": w.staff2.user},
		),
		"employee told about the resolution",
	)
	versions = frappe.db.count("Version", {"ref_doctype": EMPLOYEE_MISTAKE, "docname": docs[1].name})
	check(versions >= 2, f"audit trail versions recorded ({versions})")


def test_desk_cannot_bypass_workflow(w):
	m = record_as(w.mgr.user, w.staff1.employee, w.late, description="desk bypass")
	doc = frappe.get_doc(EMPLOYEE_MISTAKE, m.name)
	doc.acknowledgement_status = Ack.AGREED
	expect_error(doc.save, exc=frappe.PermissionError, contains="performance app")
	doc.reload()
	doc.points = 0
	expect_error(doc.save, exc=frappe.PermissionError)


def test_cancel(w):
	from bb_performance_manager.services import mistakes

	m = record_as(w.mgr.user, w.staff1.employee, w.late, description="cancel me")
	with as_user(w.staff1.user):
		expect_error(mistakes.cancel, m.name, "nope", exc=frappe.PermissionError)
	with as_user(w.mgr.user):
		expect_error(mistakes.cancel, m.name, " ", contains="required")
		c = mistakes.cancel(m.name, "Wrong employee")
		check(c.record_status == RecordStatus.CANCELLED and c.cancelled_by == w.mgr.user, "cancelled")
	with as_user(w.staff1.user):
		expect_error(mistakes.acknowledge, m.name, contains="cancelled")


def test_auto_acknowledge(w):
	from bb_performance_manager.services import mistakes

	pending = record_as(w.mgr.user, w.staff2.employee, w.late, description="auto ack")
	disputed = record_as(w.senior.user, w.staff2.employee, w.late, description="auto ack dispute")
	future = record_as(w.md.user, w.staff2.employee, w.late, description="not yet due")
	with as_user(w.staff2.user):
		mistakes.dispute(disputed.name, "not me")
	past = add_to_date(now_datetime(), hours=-1)
	for name in (pending.name, disputed.name):
		frappe.db.set_value(EMPLOYEE_MISTAKE, name, "acknowledgement_deadline", past, update_modified=False)
	with as_user(w.staff2.user):
		expect_error(mistakes.acknowledge, pending.name, contains="deadline")
	mistakes.auto_acknowledge_due()
	check(
		frappe.db.get_value(EMPLOYEE_MISTAKE, pending.name, "acknowledgement_status") == Ack.AUTO,
		"auto-acknowledged",
	)
	check(
		frappe.db.get_value(EMPLOYEE_MISTAKE, disputed.name, "acknowledgement_status") == Ack.DISPUTED,
		"dispute untouched",
	)
	check(
		frappe.db.get_value(EMPLOYEE_MISTAKE, future.name, "acknowledgement_status") == Ack.PENDING,
		"not due yet",
	)
	check(mistakes.auto_acknowledge_due() == 0, "second run changes nothing (idempotent)")
	set_setting("enable_auto_acknowledgement", 0)
	frappe.db.set_value(
		EMPLOYEE_MISTAKE, future.name, "acknowledgement_deadline", past, update_modified=False
	)
	check(mistakes.auto_acknowledge_due() == 0, "disabled setting stops auto-acknowledgement")
	set_setting("enable_auto_acknowledgement", 1)


def test_permission_mirrors(w):
	"""SQL conditions and Python checks must agree for every role."""
	record_as(w.senior.user, w.mgr.employee, w.late, description="manager's own mistake")
	names = frappe.get_all(
		EMPLOYEE_MISTAKE,
		filters={"employee": ["in", [w[k].employee for k in ("staff1", "staff2", "outsider", "mgr")]]},
		pluck="name",
	)
	for see_all in (1, 0):
		set_setting("managers_see_all", see_all)
		for key in ("staff1", "mgr", "senior", "md"):
			user = w[key].user
			with as_user(user):
				cond = permissions.get_employee_mistake_conditions(user)
				where = f" and {cond}" if cond else ""
				sql_visible = set(
					frappe.db.sql_list(
						f"select name from `tabEmployee Mistake` where name in %(n)s{where}",
						{"n": tuple(names)},
					)
				)
				py_visible = {
					n
					for n in names
					if permissions.has_employee_mistake_permission(
						frappe.get_doc(EMPLOYEE_MISTAKE, n), "read", user
					)
				}
				check(
					sql_visible == py_visible,
					f"{key} (see_all={see_all}): SQL {len(sql_visible)} != Python {len(py_visible)}",
				)
				if key == "staff1":
					own = set(
						frappe.get_all(
							EMPLOYEE_MISTAKE,
							filters={"employee": w.staff1.employee, "name": ["in", names]},
							pluck="name",
						)
					)
					check(sql_visible == own, "an employee sees only their own mistakes")
				if key == "mgr" and not see_all:
					check(
						not any(
							frappe.db.get_value(EMPLOYEE_MISTAKE, n, "employee") == w.outsider.employee
							for n in sql_visible
						),
						"scoped manager cannot see outside their team",
					)
	set_setting("managers_see_all", 1)


def test_api_views(w):
	from bb_performance_manager.api import mistakes as api

	m = record_as(w.mgr.user, w.staff1.employee, w.heavy, points=1, override_reason="api view")
	with as_user(w.staff1.user):
		view = api.get(m.name)
		check(view["can_respond"] and not view["can_resolve"], "employee can respond, not resolve")
		check("override_reason" not in view, "employee view hides management-only fields")
		mine = api.mine()
		check(all(r.employee == w.staff1.employee for r in mine["rows"]), "mine returns only own rows")
		expect_error(api.options, exc=frappe.PermissionError)
		expect_error(api.team, exc=frappe.PermissionError)
	with as_user(w.staff2.user):
		expect_error(api.get, m.name, exc=frappe.PermissionError)
	with as_user(w.mgr.user):
		opts = api.options()
		check(w.mgr.employee not in [e.name for e in opts["employees"]], "manager is not offered themselves")
		check(w.late in [x.name for x in opts["mistakes"]], "options list active manual mistakes")
		team = api.team(employee=w.staff1.employee)
		check(
			team["total"] >= 1 and all(r.employee == w.staff1.employee for r in team["rows"]), "team filter"
		)
		check("override_reason" in api.get(m.name), "management view includes override reason")


# ---------------------------------------------------------------------------- phase 4: rankings
def test_periods(w):
	import datetime as dt

	from bb_performance_manager.services import periods as P

	d = dt.date
	check(P.month_of("2028-02-10") == P.Period(P.MONTHLY, d(2028, 2, 1), d(2028, 2, 29)), "leap February")
	check(P.month(2026, 12).end == d(2026, 12, 31), "December end")
	mon_sat = ("Monday", "Saturday")
	check(
		P.week_of("2026-11-18", *mon_sat) == P.Period(P.WEEKLY, d(2026, 11, 16), d(2026, 11, 21)),
		"Mon-Sat week",
	)
	check(P.week_of("2026-11-22", *mon_sat).start == d(2026, 11, 16), "Sunday shows the week just ended")
	check(P.week_of("2026-11-23", *mon_sat).start == d(2026, 11, 23), "Monday starts a new week")
	check(
		P.week_of("2027-01-01", *mon_sat) == P.Period(P.WEEKLY, d(2026, 12, 28), d(2027, 1, 2)),
		"week across the year boundary",
	)
	check(
		P.week_of("2026-11-18", "Sunday", "Saturday") == P.Period(P.WEEKLY, d(2026, 11, 15), d(2026, 11, 21)),
		"configurable Sunday-Saturday week",
	)
	check(
		P.week_of("2026-11-18", "Thursday", "Tuesday").start == d(2026, 11, 12), "week wrapping past Sunday"
	)
	check(P.previous(P.month(2027, 1)) == P.month(2026, 12), "previous month across years")
	check(P.previous(P.week_of("2026-11-18", *mon_sat), *mon_sat).start == d(2026, 11, 9), "previous week")
	m = P.month(2026, 11)
	check(
		P.overlap_days(m, "2026-11-28") == 3 and P.overlap_days(m, None, "2026-11-02") == 2, "days employed"
	)
	check(P.overlap_days(m, "2026-12-01") == 0, "joined after the month")


def _rank_world(w):
	if "r1" not in w:
		for key in ("r1", "r2", "r3", "r4", "r5"):
			make_employee(w, key)
	return [w[k].employee for k in ("r1", "r2", "r3", "r4", "r5")]


def _by_emp(rows):
	return {r.employee: r for r in rows}


def test_ranking_order(w):
	from bb_performance_manager.services import mistakes, periods, ranking

	only = _rank_world(w)
	record_as(w.mgr.user, w.r1.employee, w.heavy)  # 3 points, 1 mistake
	for _i in range(3):
		record_as(w.mgr.user, w.r2.employee, w.late)  # 3 points, 3 mistakes
	cancelled = record_as(w.mgr.user, w.r5.employee, w.late)
	with as_user(w.mgr.user):
		mistakes.cancel(cancelled.name, "recorded by mistake")
	period = periods.period_for(periods.MONTHLY, today())

	rows = ranking.compute(period, only)
	r = _by_emp(rows)
	check(len(rows) == 5, "every eligible employee is listed, including zero-mistake ones")
	for key in ("r3", "r4", "r5"):
		check(r[w[key].employee].rank == 1 and r[w[key].employee].is_winner, f"{key}: 0 points shares rank 1")
	check(r[w.r5.employee].points == 0, "cancelled mistakes do not count")
	check(
		r[w.r1.employee].rank == 4 and r[w.r2.employee].rank == 5, "equal points: fewer mistakes ranks higher"
	)
	check(not r[w.r1.employee].is_winner, "the highest points never wins")
	check(
		[x.employee for x in rows][:3]
		== sorted([w.r3.employee, w.r4.employee, w.r5.employee], key=lambda e: r[e].employee_name.lower()),
		"winners first",
	)

	set_setting("tie_breaker_1", "")
	r = _by_emp(ranking.compute(period, only))
	check(
		r[w.r1.employee].rank == 4 and r[w.r2.employee].rank == 4,
		"no tie-breaker: equal points share the rank",
	)
	check("share the rank" in ranking.rule_text(), "rule text explains sharing")
	set_setting("tie_breaker_1", "Fewer mistakes")
	check("fewer mistakes" in ranking.rule_text(), "rule text names the tie-breaker")

	# disputes: counted while open by default, excluded when the setting is off; reductions count
	with as_user(w.r2.user):
		open_dispute = frappe.get_all(
			EMPLOYEE_MISTAKE,
			filters={"employee": w.r2.employee, "record_status": "Active"},
			pluck="name",
			limit=2,
		)
		mistakes.dispute(open_dispute[0], "I was on leave")
		mistakes.dispute(open_dispute[1], "Not my class")
	check(_by_emp(ranking.compute(period, only))[w.r2.employee].points == 3, "open disputes count by default")
	set_setting("count_disputed_mistakes", 0)
	r2 = _by_emp(ranking.compute(period, only))[w.r2.employee]
	check(r2.points == 1 and r2.mistakes == 1, "open disputes excluded when the setting is off")
	set_setting("count_disputed_mistakes", 1)
	with as_user(w.mgr.user):
		mistakes.resolve(open_dispute[0], Resolution.WITHDRAWN, "Leave confirmed")
		mistakes.resolve(open_dispute[1], Resolution.REDUCED, "Shared class", points=0.5)
	r2 = _by_emp(ranking.compute(period, only))[w.r2.employee]
	check(
		r2.points == 1.5 and r2.mistakes == 2,
		f"withdrawn excluded, reduced counted ({r2.points}, {r2.mistakes})",
	)


def test_eligibility(w):
	from bb_performance_manager.services import periods, ranking

	prev = periods.previous_period(periods.period_for(periods.MONTHLY, today()))
	make_employee(w, "newbie", joined=today())
	make_employee(w, "lateish", joined=add_days(prev.end, -2))
	make_employee(w, "leaver")
	frappe.db.set_value(
		"Employee", w.leaver.employee, {"status": "Left", "relieving_date": add_days(prev.start, -1)}
	)
	make_employee(w, "midleaver")
	frappe.db.set_value(
		"Employee", w.midleaver.employee, {"status": "Left", "relieving_date": add_days(prev.start, 3)}
	)
	dept = frappe.get_doc(
		{"doctype": "Department", "department_name": "EPMS Test Interns", "company": w.company}
	).insert(ignore_permissions=True)
	make_employee(w, "intern", department=dept.name)
	keys = ("newbie", "lateish", "leaver", "midleaver", "intern")
	only = [w[k].employee for k in keys]

	r = _by_emp(ranking.compute(prev, only))
	check(w.newbie.employee not in r, "joined after the period: not listed")
	check(w.leaver.employee not in r, "left before the period: not listed")
	check(
		w.midleaver.employee in r and r[w.midleaver.employee].ranked, "left during the period: still ranked"
	)
	check(r[w.lateish.employee].days == 3, "days employed counted")

	settings = frappe.get_doc(SETTINGS)
	settings.append("excluded_departments", {"department": dept.name})
	settings.minimum_days_in_period = 10
	settings.save(ignore_permissions=True)
	_reset_caches()
	r = _by_emp(ranking.compute(prev, only))
	check(w.intern.employee not in r, "excluded department is left out")
	check(
		not r[w.lateish.employee].ranked and r[w.lateish.employee].rank is None,
		"too few days: listed, not ranked",
	)
	check(not r[w.lateish.employee].is_winner, "an unranked employee never wins")
	settings.excluded_departments = []
	settings.minimum_days_in_period = 0
	settings.save(ignore_permissions=True)
	_reset_caches()


def test_snapshot_and_history(w):
	from bb_performance_manager.services import periods, ranking

	only = _rank_world(w)
	set_setting("rankings_start_date", add_days(today(), -365))
	month = periods.previous_period(periods.period_for(periods.MONTHLY, today()))
	week = periods.previous_period(periods.period_for(periods.WEEKLY, today()))
	m = record_as(w.mgr.user, w.r4.employee, w.heavy, mistake_date=month.start)
	check(ranking.status_of(month) == ranking.PROVISIONAL, "a finished month starts provisional")
	check(getdate(ranking.final_after(month)) == getdate(add_days(month.end, 4)), "final after 3 settle days")

	written = ranking.finalize(month, force=True)
	check(written >= 5, "every listed employee saved")
	check(ranking.finalize(month, force=True) == 0, "finalizing twice writes nothing")
	check(ranking.status_of(month) == ranking.FINAL, "final after saving")
	saved = _by_emp([x for x in ranking.standings(month)[1] if x.employee in only])
	check(saved[w.r4.employee].points == 3 and not saved[w.r4.employee].is_winner, "saved points and rank")
	check(saved[w.r3.employee].is_winner, "zero-mistake employee saved as a winner")

	# history never changes afterwards
	frappe.db.set_value(EMPLOYEE_MISTAKE, m.name, "points", 0)
	set_setting("tie_breaker_1", "")
	again = _by_emp(ranking.standings(month)[1])
	check(again[w.r4.employee].points == 3, "saved history ignores later changes")
	set_setting("tie_breaker_1", "Fewer mistakes")

	ranking.finalize(week, force=True)
	check(
		frappe.db.count("Performance Ranking", {"employee": w.r3.employee}) == 2,
		"monthly and weekly results are kept separately",
	)
	hist = ranking.employee_history(w.r3.employee, periods.MONTHLY)
	check(hist["wins"] == 1 and hist["periods_won"][0]["start"] == str(month.start), "monthly win counted")
	check(ranking.win_counts(periods.WEEKLY, [w.r3.employee]).get(w.r3.employee) == 1, "weekly win counted")
	board = ranking.winners(periods.MONTHLY)
	check(any(w.r3.employee in [x.employee for x in b["winners"]] for b in board), "winner history lists r3")

	two_back = periods.previous_period(month)
	set_setting("rankings_start_date", today())
	check(ranking.status_of(two_back) == ranking.NOT_RANKED, "periods before the start date are not ranked")
	check(ranking.finalize(two_back, force=True) == 0, "and never saved")
	check(ranking.status_of(month) == ranking.FINAL, "saved history stays visible")


def test_leaderboard_api(w):
	from bb_performance_manager.api import ranking as api

	_rank_world(w)
	set_setting("rankings_start_date", add_days(today(), -365))
	set_setting("leaderboard_visibility", "Top three and their own rank")
	with as_user(w.r3.user):
		b = api.leaderboard("Monthly")
		check(
			not b["full_access"] and b["rows"] == [] and b["total"] == 0, "employee: no full table by default"
		)
		check(b["me"] and b["me"]["employee"] == w.r3.employee, "employee sees their own row")
		check(len(b["podium"]) <= 3 and all(p["ranked"] for p in b["podium"]), "podium is the top three")
		check(b["status"] == "Live" and "Fewest penalty points" in b["rule"], "status and rule shown")
		expect_error(api.employee_history, w.r1.employee, exc=frappe.PermissionError)
		own = api.employee_history()
		check(own["own"] and own["kpi"]["current"]["rank"] is not None, "own history with current rank")
		expect_error(api.leaderboard, "Daily")
	set_setting("leaderboard_visibility", "The full leaderboard")
	with as_user(w.r3.user):
		check(api.leaderboard("Weekly")["total"] > 0, "full leaderboard when the setting allows")
	with as_user(w.mgr.user):
		b = api.leaderboard("Monthly", search="EPMS R3")
		check(b["full_access"] and [r["employee"] for r in b["rows"]] == [w.r3.employee], "management search")
		check(
			api.employee_history(w.r1.employee)["employee"].name == w.r1.employee, "management views others"
		)
		prev = api.leaderboard("Monthly", year=b["previous"]["start"][:4], month=b["previous"]["start"][5:7])
		check(
			prev["next"] is not None and prev["period"]["start"] == b["previous"]["start"], "month navigation"
		)
	with as_user(w.nobody):
		expect_error(api.leaderboard, exc=frappe.PermissionError)
	set_setting("enable_star_performer", 0)
	with as_user(w.mgr.user):
		expect_error(api.leaderboard, "Weekly", contains="switched off")
	set_setting("enable_star_performer", 1)
	set_setting("leaderboard_visibility", "Top three and their own rank")


# ---------------------------------------------------------------------------- phase 5: meetings
def _meetings(employee, **filters):
	return frappe.get_all(
		"Employee Meeting",
		filters={"employee": employee, **filters},
		fields=[
			"name",
			"escalation_level",
			"level",
			"status",
			"mistake_count",
			"window_start",
			"required_by",
		],
		order_by="level asc",
	)


def _record_n(w, key, n, mistake=None, **kw):
	return [record_as(w.mgr.user, w[key].employee, mistake or w.late, **kw) for _i in range(n)]


def test_escalation_thresholds(w):
	from bb_performance_manager.services import escalation, periods

	for key in ("e1", "e2", "e3", "e4", "e5"):
		make_employee(w, key)
	_record_n(w, "e1", 2)
	check(not _meetings(w.e1.employee), "2 mistakes: no meeting")
	_record_n(w, "e1", 1)
	m = _meetings(w.e1.employee)
	check(
		len(m) == 1 and m[0].escalation_level == "Manager" and m[0].mistake_count == 3,
		"3 mistakes: Manager meeting",
	)
	check(
		m[0].status == "Pending" and str(m[0].required_by) == str(add_days(today(), 3)),
		"pending, due in 3 days",
	)
	month = periods.period_for(periods.MONTHLY, today())
	check(getdate(m[0].window_start) == month.start, "counted over the calendar month")
	told = set(frappe.get_all("EPMS Notification", filters={"reference_name": m[0].name}, pluck="recipient"))
	check({w.mgr.user, w.senior.user, w.md.user} <= told, f"management told about the meeting: {told}")
	escalation.sweep()
	escalation.sweep()
	escalation.check_employee(w.e1.employee)
	check(len(_meetings(w.e1.employee)) == 1, "recounting never duplicates")

	_record_n(w, "e1", 2)
	m = _meetings(w.e1.employee)
	check(
		[x.escalation_level for x in m] == ["Manager", "Senior Manager"], "5 mistakes: Senior Manager meeting"
	)
	told = set(frappe.get_all("EPMS Notification", filters={"reference_name": m[1].name}, pluck="recipient"))
	check(w.senior.user in told and w.mgr.user not in told, "senior meeting goes to Senior Manager and above")
	_record_n(w, "e1", 5)
	check(len(_meetings(w.e1.employee)) == 3, "10 mistakes: Managing Director meeting")

	# a jump straight to 10 (e.g. thresholds lowered) creates all three at once
	for field, value in (("manager_threshold", 50), ("senior_manager_threshold", 60), ("md_threshold", 70)):
		set_setting(field, value)
	_record_n(w, "e2", 10)
	check(not _meetings(w.e2.employee), "below raised thresholds: no meeting")
	for field, value in (("manager_threshold", 3), ("senior_manager_threshold", 5), ("md_threshold", 10)):
		set_setting(field, value)
	escalation.sweep()
	check(len(_meetings(w.e2.employee)) == 3, "sweep creates every level reached")

	# backdated mistakes count in their own (previous) window
	prev = periods.previous_period(month)
	_record_n(w, "e3", 3, mistake_date=prev.start)
	m = _meetings(w.e3.employee)
	check(len(m) == 1 and getdate(m[0].window_start) == prev.start, "previous month's window")
	check(escalation.counts(escalation.window_for(today()), [w.e3.employee]) == {}, "not counted this month")

	# categories switched off for escalation do not count
	cat = frappe.get_doc(
		{
			"doctype": MISTAKE_CATEGORY,
			"category_name": "EPMS Test Minor",
			"enabled": 1,
			"counts_for_escalation": 0,
		}
	).insert(ignore_permissions=True)
	minor = frappe.get_doc(
		{"doctype": MISTAKE_MASTER, "mistake_name": "EPMS Test: Untidy desk", "category": cat.name}
	).insert(ignore_permissions=True)
	_record_n(w, "e4", 4, mistake=minor.name)
	check(not _meetings(w.e4.employee), "non-escalating category ignored")

	# falling below the threshold closes a meeting that has not happened; reaching it again reopens it
	from bb_performance_manager.services import mistakes

	recorded = _record_n(w, "e5", 3)
	with as_user(w.mgr.user):
		mistakes.cancel(recorded[0].name, "duplicate entry")
	m = frappe.get_doc("Employee Meeting", _meetings(w.e5.employee)[0].name)
	check(m.status == "Not Required" and "below the threshold" in m.closed_reason, "closed when count drops")
	_record_n(w, "e5", 1)
	m.reload()
	check(
		m.status == "Pending" and not m.closed_reason and m.mistake_count == 3, "reopened when reached again"
	)
	check(len(_meetings(w.e5.employee)) == 1, "still one meeting")

	set_setting("escalation_window", "All time")
	escalation.sweep()
	allt = _meetings(w.e3.employee, window_type="All time")
	check(len(allt) == 1, "all-time window counts every month together")
	set_setting("escalation_window", "Calendar month")


def test_meeting_workflow(w):
	from bb_performance_manager.api import meetings as api
	from bb_performance_manager.services import escalation

	check("e1" in w, "needs test_escalation_thresholds")
	mgr_m, senior_m, md_m = (x.name for x in _meetings(w.e1.employee, window_type="Calendar month"))
	past = add_to_date(now_datetime(), hours=-2)

	with as_user(w.e1.user):
		expect_error(escalation.update, mgr_m, "Scheduled", exc=frappe.PermissionError)
		expect_error(escalation.acknowledge, mgr_m, "I will be on time", contains="after it has been held")
	with as_user(w.mgr.user):
		expect_error(
			escalation.update, senior_m, "Scheduled", exc=frappe.PermissionError, contains="Senior Manager"
		)
		expect_error(escalation.update, mgr_m, "Scheduled", contains="choose when")
		expect_error(escalation.update, mgr_m, "Not Required", contains="valid meeting status")
		escalation.update(mgr_m, "Scheduled", scheduled_on=add_to_date(now_datetime(), days=1))
		check(
			frappe.db.exists(
				"EPMS Notification",
				{"reference_name": mgr_m, "recipient": w.e1.user, "event": "meeting_scheduled"},
			),
			"employee told about the scheduled meeting",
		)
		expect_error(escalation.update, mgr_m, "Completed", meeting_date=past, contains="remarks")
		expect_error(
			escalation.update,
			mgr_m,
			"Completed",
			meeting_date=add_to_date(now_datetime(), days=1),
			remarks="x",
			contains="future",
		)
		done = escalation.update(mgr_m, "Completed", meeting_date=past, remarks="Discussed punctuality")
		check(done.conducted_by == w.mgr.user and done.status == "Completed", "held by the manager")
		expect_error(escalation.verify, mgr_m, 1, exc=frappe.PermissionError, contains="someone other")

	with as_user(w.e2.user):
		expect_error(escalation.acknowledge, mgr_m, "x", exc=frappe.PermissionError)
	with as_user(w.e1.user):
		expect_error(escalation.acknowledge, mgr_m, "  ", contains="required")
		ack = escalation.acknowledge(mgr_m, "I will reach class 10 minutes early", "Bus timings changed")
		check(ack.employee_acknowledged and ack.employee_acknowledged_on, "employee acknowledged")
		expect_error(escalation.acknowledge, mgr_m, "again", contains="already")
		mine = api.mine()
		check(any(r.name == mgr_m for r in mine["rows"]), "employee sees their meetings")
	with as_user(w.senior.user):
		v = escalation.verify(mgr_m, 1, "Confirmed with the class teacher")
		check(
			v.verification_status == "Verified" and v.verified_by == w.senior.user, "verified by someone else"
		)
		expect_error(escalation.update, mgr_m, "Follow-up Required", contains="verified")

		# "did not happen": back to follow-up, held again, verified again
		escalation.update(senior_m, "Completed", meeting_date=past, remarks="Discussed repeated delays")
	with as_user(w.md.user):
		expect_error(escalation.verify, senior_m, 0, contains="required")
		nv = escalation.verify(senior_m, 0, "Employee was on leave that day")
		check(
			nv.status == "Follow-up Required" and nv.verification_status == "Not Verified",
			"not verified -> follow-up",
		)
	with as_user(w.senior.user):
		again = escalation.update(senior_m, "Completed", meeting_date=past, remarks="Held again")
		check(not again.verification_status, "re-held meeting needs fresh verification")
	with as_user(w.md.user):
		check(
			escalation.verify(senior_m, 1, "ok").verification_status == "Verified",
			"verified after re-holding",
		)
		escalation.update(md_m, "Completed", meeting_date=past, remarks="MD meeting")
		check(
			escalation.verify(md_m, 1, "").verification_status == "Verified",
			"MD may verify their own meeting",
		)

	doc = frappe.get_doc("Employee Meeting", mgr_m)
	doc.remarks = "edited in desk"
	expect_error(doc.save, exc=frappe.PermissionError, contains="performance app")


def test_meeting_reminders_and_views(w):
	from bb_performance_manager.api import meetings as api
	from bb_performance_manager.services import escalation

	check("e2" in w, "needs test_escalation_thresholds")
	target = _meetings(w.e2.employee, window_type="Calendar month")[0].name
	frappe.db.set_value("Employee Meeting", target, "required_by", add_days(today(), -2))
	sent = escalation.remind_due()
	check(sent >= 1, "overdue meeting reminded")
	check(
		frappe.db.get_value("Employee Meeting", target, "last_reminder_on") is not None,
		"reminder date stored",
	)
	check(escalation.remind_due() == 0, "no second reminder on the same day")
	note = frappe.get_all(
		"EPMS Notification",
		filters={"reference_name": target, "event": "meeting_reminder"},
		pluck="recipient",
	)
	check(w.mgr.user in note and len(note) == len(set(note)), "one reminder per person")
	set_setting("meeting_reminder_days", 0)
	frappe.db.set_value("Employee Meeting", target, "last_reminder_on", None)
	check(escalation.remind_due() == 0, "reminders off when the interval is 0")
	set_setting("meeting_reminder_days", 1)

	with as_user(w.mgr.user):
		overdue = api.team(view="overdue", employee=w.e2.employee)
		check(
			[r.name for r in overdue["rows"]] == [target] and overdue["rows"][0]["overdue"], "overdue filter"
		)
		check(overdue["counts"]["overdue"] >= 1, "overdue count")
		mine_levels = api.team(responsible="me", employee=w.e2.employee)
		check({r.level for r in mine_levels["rows"]} == {1}, "manager's own work: level 1 only")
		view = api.get(target)
		check(view["can_update"] and view["mistakes"], "management detail with the mistakes behind it")
		check("Scheduled" in view["next_statuses"], "next statuses offered")
		senior_row = api.team(escalation_level="Senior Manager", employee=w.e2.employee)["rows"][0]
		check(senior_row["can_update"] is False, "manager cannot update a senior meeting")
	with as_user(w.e1.user):
		expect_error(api.get, target, exc=frappe.PermissionError)
		expect_error(api.team, exc=frappe.PermissionError)


# ---------------------------------------------------------------------------- phase 6: worklists
PNG = (
	b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
	b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x35\x81\x84\x00\x00\x00\x00IEND\xaeB`\x82"
)
# a stand-in acknowledgement recording (the server checks the extension and size, not the codec)
AUDIO = b"\x1aE\xdf\xa3" + b"\x00" * 64


def _designation(w, key):
	"""Give the test employee ``key`` a designation of its own, so worklists can target it alone."""
	name = f"EPMS Test {key}"
	if not frappe.db.exists("Designation", name):
		frappe.get_doc({"doctype": "Designation", "designation_name": name}).insert(ignore_permissions=True)
	frappe.db.set_value("Employee", w[key].employee, "designation", name)
	return name


def _worklist(name, frequency, keys, w, **extra):
	return frappe.get_doc(
		{
			"doctype": "Worklist Master",
			"worklist_name": name,
			"frequency": frequency,
			"start_date": add_days(today(), -60),
			"verification_required": 1,
			"designations": [{"designation": _designation(w, k)} for k in keys],
			**extra,
		}
	).insert(ignore_permissions=True)


def _entry(w, key, worklist):
	return frappe.get_doc(
		"Employee Worklist Entry",
		frappe.db.get_value(
			"Employee Worklist Entry",
			{"employee": w[key].employee, "worklist": worklist},
			"name",
			order_by="period_start desc",
		),
	)


def _worklist_world(w):
	if "wl1" in w:
		return
	for key in ("wl1", "wl2", "wl3", "wl4"):
		make_employee(w, key, reports_to=w.mgr.employee)
	year = getdate(today()).year
	hl = frappe.get_doc(
		{
			"doctype": "Holiday List",
			"holiday_list_name": "EPMS Test Holidays",
			"from_date": f"{year - 1}-01-01",
			"to_date": f"{year + 1}-12-31",
			"holidays": [{"holiday_date": add_days(today(), 1), "description": "EPMS test holiday"}],
		}
	).insert(ignore_permissions=True)
	for key in ("wl1", "wl2", "wl3", "wl4"):
		frappe.db.set_value("Employee", w[key].employee, "holiday_list", hl.name)
	w.daily = _worklist("EPMS Test: Take attendance", "Daily", ("wl1", "wl2", "mgr"), w).name
	w.weekly = _worklist("EPMS Test: Arrange notebooks", "Weekly", ("wl1",), w).name
	w.monthly = _worklist(
		"EPMS Test: Meet parents", "Monthly", ("wl2",), w, verification_required=0, evidence_required=1
	).name
	_worklist("EPMS Test: Retired task", "Daily", ("wl1",), w, is_active=0)
	_worklist("EPMS Test: Future task", "Daily", ("wl1",), w, start_date=add_days(today(), 10))


def test_worklist_periods(w):
	import datetime as dt

	from bb_performance_manager.services.worklists import due_datetime, period_for

	d = dt.date
	check(period_for("Daily", "2026-11-18") == (d(2026, 11, 18),) * 3, "daily")
	check(
		period_for("Weekly", "2026-11-18") == (d(2026, 11, 15), d(2026, 11, 21), d(2026, 11, 21)),
		"week to Saturday",
	)
	check(period_for("Weekly", "2026-11-21")[2] == d(2026, 11, 21), "Saturday belongs to its own week")
	check(period_for("Weekly", "2026-11-22")[2] == d(2026, 11, 28), "Sunday starts the next week")
	check(period_for("Weekly", "2026-11-18", "Friday")[2] == d(2026, 11, 20), "configurable weekly day")
	check(period_for("Monthly", "2027-02-10", monthly_day=31)[2] == d(2027, 2, 28), "day 31 clamps to Feb 28")
	check(period_for("Monthly", "2028-02-10", monthly_day=31)[2] == d(2028, 2, 29), "leap year Feb 29")
	check(period_for("Monthly", "2026-04-03", monthly_day=15)[2] == d(2026, 4, 15), "fixed day of month")
	check(period_for("Monthly", "2026-04-03", monthly_day=31)[1] == d(2026, 4, 30), "30-day month")
	check(str(due_datetime("2026-11-21", "23:59:00")) == "2026-11-21 23:59:00", "due at the daily time")


def test_worklist_generation(w):
	from bb_performance_manager.services import worklists

	_worklist_world(w)
	n = worklists.generate()
	check(n >= 5, f"entries generated ({n})")
	check(worklists.generate() == 0, "generating again creates nothing")
	mine = frappe.get_all("Employee Worklist Entry", filters={"employee": w.wl1.employee}, pluck="worklist")
	check(sorted(mine) == sorted([w.daily, w.weekly]), f"wl1 gets daily + weekly only: {mine}")
	check(
		frappe.db.count("Employee Worklist Entry", {"worklist": w.daily}) == 3, "one worklist, many employees"
	)
	e = _entry(w, "wl1", w.daily)
	check(str(e.due_on) == f"{today()} 23:59:00" and e.status == "Pending", "daily due tonight")
	check(e.verification_required == 1, "verification copied from the master")
	tomorrow = add_days(today(), 1)
	worklists.generate(tomorrow)
	on_holiday = {"worklist": w.daily, "period_start": tomorrow}
	check(
		not frappe.db.exists("Employee Worklist Entry", {**on_holiday, "employee": w.wl1.employee}),
		"no daily task on a holiday",
	)
	if not worklists._holidays_on(tomorrow, [w.mgr.employee]):
		check(
			frappe.db.exists("Employee Worklist Entry", {**on_holiday, "employee": w.mgr.employee}),
			"an employee with a different holiday list still gets it",
		)


def test_worklist_by_designation(w):
	from bb_performance_manager.services import worklists

	_worklist_world(w)
	for key in ("wl5", "wl6", "wl7"):
		make_employee(w, key, reports_to=w.mgr.employee)
	shared = _designation(w, "wl5")
	frappe.db.set_value("Employee", w.wl6.employee, "designation", shared)
	frappe.db.set_value("Employee", w.wl7.employee, {"designation": shared, "status": "Left"})
	wl = _worklist("EPMS Test: Designation task", "Monthly", ("wl5",), w).name
	worklists.generate()
	got = set(frappe.get_all("Employee Worklist Entry", filters={"worklist": wl}, pluck="employee"))
	check(got == {w.wl5.employee, w.wl6.employee}, f"every Active holder of the designation: {got}")
	frappe.db.set_value("Employee", w.wl6.employee, "designation", _designation(w, "wl6"))
	frappe.db.delete("Employee Worklist Entry", {"worklist": wl, "employee": w.wl6.employee})
	worklists.generate()
	check(
		not frappe.db.exists("Employee Worklist Entry", {"worklist": wl, "employee": w.wl6.employee}),
		"a changed designation stops new entries",
	)
	dup = frappe.get_doc(
		{
			"doctype": "Worklist Master",
			"worklist_name": "EPMS Test: Duplicate designation",
			"frequency": "Daily",
			"start_date": today(),
			"designations": [{"designation": shared}, {"designation": shared}],
		}
	)
	expect_error(dup.insert, ignore_permissions=True, contains="assigned twice")


def test_worklist_submit_and_verify(w):
	from bb_performance_manager.services import worklists

	_worklist_world(w)
	worklists.generate()
	e = _entry(w, "wl1", w.daily)
	with as_user(w.wl2.user):
		expect_error(worklists.submit, e.name, "done", exc=frappe.PermissionError)
	with as_user(w.wl1.user):
		s = worklists.submit(e.name, "Marked for all classes")
		check(
			s.status == "Submitted" and s.verification_status == "Pending Verification",
			"waiting for verification",
		)
		check(s.first_submitted_on and s.submit_count == 1, "submission recorded")
		expect_error(worklists.submit, e.name, "again", contains="cannot be submitted")
		expect_error(worklists.verify, e.name, "Verified", exc=frappe.PermissionError)
	with as_user(w.mgr.user):
		expect_error(worklists.verify, e.name, "Rework Required", "", contains="required")
		r = worklists.verify(e.name, "Rework Required", "Class 7B missing")
		check(
			r.status == "Pending" and get_datetime(r.resubmit_by) > now_datetime(),
			"sent back with a deadline",
		)
		mgr_entry = _entry(w, "mgr", w.daily)
	check(
		frappe.db.exists(
			"EPMS Notification",
			{"reference_name": e.name, "recipient": w.wl1.user, "event": "worklist_sent_back"},
		),
		"employee told to rework",
	)
	with as_user(w.wl1.user):
		again = worklists.submit(e.name, "7B added")
		check(again.status == "Submitted" and again.submit_count == 2, "resubmitted")
	with as_user(w.senior.user):
		v = worklists.verify(e.name, "Verified", "")
		check(v.status == "Completed" and v.verified_by == w.senior.user, "any one verifier completes it")
		expect_error(worklists.verify, e.name, "Verified", contains="waiting for verification")
	with as_user(w.mgr.user):
		worklists.submit(mgr_entry.name, "done")
		expect_error(
			worklists.verify, mgr_entry.name, "Verified", exc=frappe.PermissionError, contains="own record"
		)

	m = _entry(w, "wl2", w.monthly)
	with as_user(w.wl2.user):
		expect_error(worklists.submit, m.name, "met 4 parents", contains="needs evidence")
		expect_error(worklists.save_evidence, m.name, "notes.exe", b"MZ", contains="photo")
		f = worklists.save_evidence(m.name, "meeting.png", PNG)
		check(f["file_url"].startswith("/private/files/"), "evidence stored privately")
		other = _entry(w, "wl2", w.daily)
		expect_error(
			worklists.submit, other.name, "x", attachment=f["file_url"], contains="upload the evidence"
		)
		done = worklists.submit(m.name, "met 4 parents", attachment=f["file_url"])
		check(
			done.status == "Completed" and not done.verification_status, "no verification needed: completed"
		)
	fdoc = frappe.get_doc("File", {"file_url": f["file_url"]})
	check(
		frappe.has_permission("File", "read", doc=fdoc, user=w.wl2.user), "employee can open their evidence"
	)
	check(frappe.has_permission("File", "read", doc=fdoc, user=w.mgr.user), "management can open it")
	check(not frappe.has_permission("File", "read", doc=fdoc, user=w.wl1.user), "colleagues cannot")


def test_worklist_missed(w):
	from bb_performance_manager.services import worklists

	_worklist_world(w)
	past_day = add_days(today(), -3)
	worklists.generate(past_day)
	a = (
		_entry(w, "wl3", w.daily)
		if frappe.db.exists(
			"Worklist Master Designation", {"parent": w.daily, "designation": _designation(w, "wl3")}
		)
		else None
	)
	check(a is None, "wl3 is not on the daily list")
	missed = frappe.get_doc(
		"Employee Worklist Entry",
		frappe.db.get_value(
			"Employee Worklist Entry",
			{"employee": w.wl2.employee, "worklist": w.daily, "period_start": past_day},
		),
	)
	excused = frappe.get_doc(
		"Employee Worklist Entry",
		frappe.db.get_value(
			"Employee Worklist Entry",
			{"employee": w.wl1.employee, "worklist": w.daily, "period_start": past_day},
		),
	)
	leave = frappe.get_doc(
		{
			"doctype": "Attendance",
			"employee": w.wl1.employee,
			"attendance_date": past_day,
			"status": "On Leave",
			"company": w.company,
		}
	)
	leave.docstatus = 1
	leave.db_insert()

	# on time but unverified: never missed
	worklists.generate()
	weekly = _entry(w, "wl1", w.weekly)
	with as_user(w.wl1.user):
		worklists.submit(weekly.name, "arranged")
	frappe.db.set_value(
		"Employee Worklist Entry", weekly.name, "due_on", add_to_date(now_datetime(), hours=-1)
	)

	out = worklists.mark_missed()
	missed.reload()
	excused.reload()
	check(missed.status == "Missed" and missed.mistake, "missed with a mistake")
	mis = frappe.get_doc(EMPLOYEE_MISTAKE, missed.mistake)
	check(
		mis.source_type == "Worklist" and mis.source_name == missed.name and mis.points == 1,
		"mistake linked to the task",
	)
	check(
		mis.category == "Worklist Mistakes" and str(mis.mistake_date) == str(past_day), "dated on the due day"
	)
	check(mis.auto_key == f"worklist:{missed.name}", "one automation key per entry")
	check(
		frappe.db.exists("EPMS Notification", {"reference_name": mis.name, "recipient": w.wl2.user}),
		"employee told",
	)
	check(excused.status == "Excused" and not excused.mistake, "approved leave excuses a daily task")
	check(
		frappe.db.get_value("Employee Worklist Entry", weekly.name, "status") == "Submitted",
		"submitted on time is not missed",
	)
	check(out["mistakes"] >= 1, "summary counts mistakes")
	before = frappe.db.count(EMPLOYEE_MISTAKE, {"source_type": "Worklist"})
	worklists.mark_missed()
	check(
		frappe.db.count(EMPLOYEE_MISTAKE, {"source_type": "Worklist"}) == before,
		"re-running never duplicates",
	)

	# a sent-back task not resubmitted in time
	sb = _entry(w, "wl2", w.daily)
	with as_user(w.wl2.user):
		worklists.submit(sb.name, "done")
	with as_user(w.mgr.user):
		worklists.verify(sb.name, "Rejected", "Photo missing")
	frappe.db.set_value(
		"Employee Worklist Entry", sb.name, "resubmit_by", add_to_date(now_datetime(), minutes=-5)
	)
	worklists.mark_missed()
	sb.reload()
	check(sb.status == "Missed" and sb.mistake, "missed resubmission deadline counts as missed")
	check(
		"not resubmitted" in frappe.db.get_value(EMPLOYEE_MISTAKE, sb.mistake, "description"),
		"reason explains it",
	)

	# setting off -> missed, no mistake; inactive mistake type -> missed, no mistake
	worklists.generate(add_days(today(), -5))
	set_setting("auto_missed_worklist_mistake", 0)
	worklists.mark_missed()
	off = frappe.db.get_value(
		"Employee Worklist Entry",
		{"employee": w.wl2.employee, "worklist": w.daily, "period_start": add_days(today(), -5)},
		["status", "mistake"],
		as_dict=True,
	)
	check(off.status == "Missed" and not off.mistake, "no mistake when the setting is off")
	set_setting("auto_missed_worklist_mistake", 1)


def test_worklist_views_and_ranking(w):
	from bb_performance_manager.api import worklists as api
	from bb_performance_manager.services import periods, ranking, worklists

	_worklist_world(w)
	worklists.generate()
	with as_user(w.wl1.user):
		mine = api.mine("pending")
		check(all(r.employee == w.wl1.employee for r in mine["rows"]), "own tasks only")
		check(
			set(mine["counts"]) >= {"pending", "rejected", "submitted", "completed", "missed"}, "tab counts"
		)
		expect_error(api.verify_queue, exc=frappe.PermissionError)
		expect_error(api.team, exc=frappe.PermissionError)
		expect_error(api.get, _entry(w, "wl2", w.monthly).name, exc=frappe.PermissionError)
	with as_user(w.mgr.user):
		q = api.verify_queue()
		check(
			all(r.employee != w.mgr.employee for r in q["rows"]), "own work never in the verification queue"
		)
		t = api.team(employee=w.wl2.employee)
		check(
			t["counts"]["Pending"]
			+ t["counts"]["Submitted"]
			+ t["counts"]["Completed"]
			+ t["counts"]["Missed"]
			>= 1,
			"team counts",
		)

	soon = (
		_entry(w, "wl4", w.daily)
		if frappe.db.exists("Employee Worklist Entry", {"employee": w.wl4.employee})
		else None
	)
	check(soon is None, "wl4 has no tasks")
	due_soon = _entry(w, "wl2", w.daily)
	if due_soon.status == "Pending":
		frappe.db.set_value(
			"Employee Worklist Entry", due_soon.name, "due_on", add_to_date(now_datetime(), hours=1)
		)
		check(worklists.remind_deadlines() >= 1, "deadline reminder sent")
		check(worklists.remind_deadlines() == 0, "only once per deadline")

	# tie-breaker: equal points, more on-time work ranks higher
	_worklist("EPMS Test: Tie task", "Daily", ("wl3", "wl4"), w, verification_required=0)
	worklists.generate()
	with as_user(w.wl3.user):
		worklists.submit(_entry(w, "wl3", "EPMS Test: Tie task").name, "done")
	month = periods.period_for(periods.MONTHLY, today())
	set_setting("tie_breaker_1", "More worklists on time")
	r = {x.employee: x for x in ranking.compute(month, [w.wl3.employee, w.wl4.employee])}
	check(r[w.wl3.employee].rank == 1 and r[w.wl4.employee].rank == 2, "on-time work breaks the tie")
	set_setting("tie_breaker_1", "Fewer mistakes")


# ---------------------------------------------------------------------------- phase 7: attendance
def _att_world(w):
	if "at1" in w:
		return
	w.att_day = getdate(add_days(today(), -2))
	d = w.att_day
	shift = frappe.get_doc(
		{
			"doctype": "Shift Type",
			"__newname": "EPMS Test 09-17",
			"name": "EPMS Test 09-17",
			"start_time": "09:00:00",
			"end_time": "17:00:00",
			"late_entry_grace_period": 15,
			"early_exit_grace_period": 15,
		}
	)
	shift.flags.name_set = True
	shift.insert(ignore_permissions=True)
	w.shift = shift.name
	year = d.year
	hl = frappe.get_doc(
		{
			"doctype": "Holiday List",
			"holiday_list_name": "EPMS Test Attendance Holidays",
			"from_date": f"{year - 1}-01-01",
			"to_date": f"{year + 1}-12-31",
			"holidays": [{"holiday_date": d, "description": "EPMS attendance test holiday"}],
		}
	).insert(ignore_permissions=True)
	plain = frappe.get_doc(
		{
			"doctype": "Holiday List",
			"holiday_list_name": "EPMS Test No Holidays",
			"from_date": f"{year - 1}-01-01",
			"to_date": f"{year + 1}-12-31",
			"holidays": [{"holiday_date": f"{year + 1}-12-25", "description": "far away"}],
		}
	).insert(ignore_permissions=True)
	for key in ("at1", "at2", "at3", "at4", "at5", "at6", "at7", "at8"):
		make_employee(w, key)
		frappe.db.set_value(
			"Employee",
			w[key].employee,
			{"default_shift": w.shift, "holiday_list": hl.name if key == "at8" else plain.name},
		)
	w.att_emps = [w[k].employee for k in ("at1", "at2", "at3", "at4", "at5", "at6", "at7", "at8")]

	def attendance(key, status, in_time=None, out_time=None):
		a = frappe.get_doc(
			{
				"doctype": "Attendance",
				"employee": w[key].employee,
				"attendance_date": d,
				"status": status,
				"company": w.company,
				"in_time": in_time,
				"out_time": out_time,
				"naming_series": "HR-ATT-.YYYY.-",
			}
		)
		a.docstatus = 1
		a.set_new_name()
		a.db_insert()
		return a.name

	def punch(key, log_type, hhmm):
		c = frappe.get_doc(
			{
				"doctype": "Employee Checkin",
				"employee": w[key].employee,
				"log_type": log_type,
				"time": f"{d} {hhmm}:00",
			}
		)
		c.set_new_name()
		c.db_insert()

	w.att = {
		"at1": attendance("at1", "Present"),  # late
		"at2": attendance("at2", "Absent"),
		"at5": attendance("at5", "Present"),  # early
		"at6": attendance("at6", "Present"),  # on time
		"at7": attendance("at7", "Half Day"),
	}
	punch("at1", "IN", "09:40")
	punch("at1", "OUT", "17:05")
	punch("at5", "IN", "09:00")
	punch("at5", "OUT", "16:00")
	punch("at6", "IN", "09:10")
	punch("at6", "OUT", "17:05")
	leave = frappe.get_doc(
		{
			"doctype": "Leave Application",
			"employee": w.at4.employee,
			"leave_type": frappe.db.get_value("Leave Type", {}, "name"),
			"from_date": d,
			"to_date": d,
			"status": "Approved",
			"company": w.company,
			"posting_date": d,
		}
	)
	leave.docstatus = 1
	leave.set_new_name()
	leave.db_insert()
	w.attendance_fn = attendance
	# at3: nothing at all (missing); at8: nothing, but it is a holiday for them


def _enable_attendance_rules(w, applies_from=None, **grace):
	settings = frappe.get_doc(SETTINGS)
	for row in settings.attendance_rules:
		row.enabled = 1
		row.own_grace = 1 if row.condition in grace else 0
		row.grace_minutes = grace.get(row.condition) or 0
	settings.attendance_lookback_days = 1
	settings.save(ignore_permissions=True)
	if applies_from:
		frappe.db.sql(
			"update `tabAttendance Mistake Rule` set applies_from=%s where parent=%s",
			(applies_from, SETTINGS),
		)
	_reset_caches()


def _att_mistakes(w, status="Active"):
	rows = frappe.get_all(
		EMPLOYEE_MISTAKE,
		filters={"source_type": "Attendance", "employee": ["in", w.att_emps], "record_status": status},
		fields=[
			"name",
			"employee",
			"auto_key",
			"source_doctype",
			"source_name",
			"description",
			"points",
			"category",
			"cancel_reason",
		],
	)
	return {(r.employee, r.auto_key.rsplit(":", 1)[-1]): r for r in rows}


def test_attendance_rules_setup(w):
	from bb_performance_manager.constants import DEFAULT_ATTENDANCE_MISTAKES
	from bb_performance_manager.services import attendance

	settings = frappe.get_doc(SETTINGS)
	rules = {r.condition: r for r in settings.attendance_rules}
	check(set(rules) == set(DEFAULT_ATTENDANCE_MISTAKES), "one rule per condition installed")
	check(not any(r.enabled for r in rules.values()), "every rule starts disabled")
	check(attendance.active_rules() == {}, "nothing active by default")
	settings.append("attendance_rules", {"condition": "Absent", "mistake": "Absent without leave"})
	expect_error(settings.save, contains="already a rule")
	settings.reload()
	settings.attendance_rules[0].mistake = w.late  # a manual mistake type
	expect_error(settings.save, contains="not an attendance mistake type")


def test_attendance_mistakes(w):
	from bb_performance_manager.services import attendance

	_att_world(w)
	d = w.att_day
	as_of = add_days(d, 1)
	check(
		attendance.run(as_of, w.att_emps) == {"created": 0, "withdrawn": 0, "repointed": 0},
		"rules off: nothing",
	)

	_enable_attendance_rules(w)
	rules = attendance.active_rules()
	check(
		len(rules) == 5 and all(r.applies_from == getdate(today()) for r in rules.values()),
		"applies from today",
	)
	check(attendance.run(as_of, w.att_emps)["created"] == 0, "switching a rule on never judges earlier days")

	_enable_attendance_rules(w, applies_from=add_days(d, -10))
	out = attendance.run(as_of, w.att_emps)
	found = _att_mistakes(w)
	expected = {
		(w.at1.employee, "Late Arrival"),
		(w.at2.employee, "Absent"),
		(w.at3.employee, "Missing Attendance"),
		(w.at5.employee, "Early Departure"),
		(w.at7.employee, "Half Day"),
	}
	check(
		set(found) == expected,
		f"exactly the expected mistakes: {sorted((e, c, found[(e, c)].description) for e, c in found)}",
	)
	check(out["created"] == 5, "summary counts them")
	late = found[(w.at1.employee, "Late Arrival")]
	check(
		"40 minutes" in late.description and "09:00" in late.description, f"late detail: {late.description}"
	)
	check(
		late.source_doctype == "Attendance" and late.source_name == w.att["at1"], "linked to the attendance"
	)
	check(late.category == "Attendance Mistakes" and late.points == 1, "attendance category, 1 point")
	late_ack = frappe.db.get_value(
		EMPLOYEE_MISTAKE, late.name, ["acknowledgement_status", "acknowledgement_deadline"], as_dict=True
	)
	check(
		late_ack.acknowledgement_status == Ack.PENDING and late_ack.acknowledgement_deadline,
		"an automatic mistake still waits for the employee's response",
	)
	check("60 minutes" in found[(w.at5.employee, "Early Departure")].description, "early detail")
	missing = found[(w.at3.employee, "Missing Attendance")]
	check(
		missing.source_doctype == "Employee" and missing.source_name == w.at3.employee,
		"missing links the employee",
	)
	check(attendance.run(as_of, w.att_emps) == {"created": 0, "withdrawn": 0, "repointed": 0}, "idempotent")

	# rule grace overrides the shift grace (evaluation only)
	strict = attendance.active_rules()
	strict["Late Arrival"].grace = 5
	hits = attendance.evaluate_day(d, strict, [w.at6.employee])
	check((w.at6.employee, "Late Arrival") in hits, "10 minutes late fails a 5-minute rule grace")
	check(
		not attendance.evaluate_day(d, attendance.active_rules(), [w.at6.employee]),
		"but passes the shift's 15",
	)


def test_attendance_reconciliation(w):
	from bb_performance_manager.services import attendance

	check("at1" in w, "needs test_attendance_mistakes")
	d = w.att_day
	as_of = add_days(d, 1)
	_enable_attendance_rules(w, applies_from=add_days(d, -10))
	attendance.run(as_of, w.att_emps)

	# corrected: Absent -> Present
	frappe.db.set_value("Attendance", w.att["at2"], "status", "Present")
	# cancelled and amended, still a half day: the mistake follows the new record
	frappe.db.set_value("Attendance", w.att["at7"], "docstatus", 2)
	amended = w.attendance_fn("at7", "Half Day")
	# cancelled outright
	frappe.db.set_value("Attendance", w.att["at5"], "docstatus", 2)
	# missing attendance marked afterwards
	w.attendance_fn("at3", "Present")
	out = attendance.run(as_of, w.att_emps)

	active = _att_mistakes(w)
	gone = _att_mistakes(w, "Cancelled")
	check(
		(w.at2.employee, "Absent") in gone and "corrected" in gone[(w.at2.employee, "Absent")].cancel_reason,
		"corrected -> withdrawn",
	)
	check(
		"was cancelled" in gone[(w.at5.employee, "Early Departure")].cancel_reason, "cancelled -> withdrawn"
	)
	check(
		"since been marked" in gone[(w.at3.employee, "Missing Attendance")].cancel_reason,
		"marked later -> withdrawn",
	)
	half = active[(w.at7.employee, "Half Day")]
	check(half.source_name == amended, "amended record re-linked")
	check(out["withdrawn"] == 3 and out["repointed"] == 1, f"summary {out}")
	check((w.at1.employee, "Late Arrival") in active, "unchanged facts keep their mistake")

	# switching a rule off never withdraws what it already recorded
	settings = frappe.get_doc(SETTINGS)
	for row in settings.attendance_rules:
		if row.condition == "Late Arrival":
			row.enabled = 0
	settings.save(ignore_permissions=True)
	_reset_caches()
	frappe.db.sql("delete from `tabEmployee Checkin` where employee=%s", w.at1.employee)
	attendance.run(as_of, w.att_emps)
	check((w.at1.employee, "Late Arrival") in _att_mistakes(w), "disabled rule leaves existing mistakes")


# ---------------------------------------------------------------------------- phase 8: GK exams
def _gk_world(w):
	if "gk_paper" in w:
		return
	for key in ("ex1", "ex2", "ex3", "ex4"):
		make_employee(w, key, reports_to=w.mgr.employee)
	w.gk_cat = (
		frappe.get_doc({"doctype": "GK Question Category", "category_name": "EPMS Test GK"})
		.insert(ignore_permissions=True)
		.name
	)
	w.gk_q = []
	for i, (text, ans, marks) in enumerate(
		(
			("EPMS test: capital of Tamil Nadu?", "A", 1),
			("EPMS test: 7 x 8?", "C", 1),
			("EPMS test: largest ocean?", "B", 2),
			("EPMS test: national animal of India?", "D", 1),
		)
	):
		q = frappe.get_doc(
			{
				"doctype": "GK Question",
				"question": text,
				"category": w.gk_cat,
				"option_a": f"a{i}",
				"option_b": f"b{i}",
				"option_c": f"c{i}",
				"option_d": f"d{i}",
				"correct_answer": ans,
				"marks": marks,
				"explanation": f"because {i}",
			}
		).insert(ignore_permissions=True)
		w.gk_q.append(q.name)
	w.gk_paper = (
		frappe.get_doc(
			{
				"doctype": "GK Question Paper",
				"paper_name": "EPMS Test Paper",
				"category": w.gk_cat,
				"questions": [{"question": q} for q in w.gk_q],
			}
		)
		.insert(ignore_permissions=True)
		.name
	)
	set_setting("result_visibility", "Right after submitting")
	set_setting("show_answer_review", 1)
	set_setting("default_question_seconds", 60)


def _allocate(w, keys, start_offset=-10, end_offset=60, **kw):
	"""Allocate the test paper with a window around now, kept inside one calendar day."""
	import datetime as dt

	from bb_performance_manager.services import exams

	now = now_datetime()
	day_start = dt.datetime.combine(now.date(), dt.time.min)
	day_end = dt.datetime.combine(now.date(), dt.time(23, 59))
	ws = max(add_to_date(now, minutes=start_offset), day_start)
	we = min(add_to_date(now, minutes=end_offset), day_end)
	window_minutes = int((we - ws).total_seconds() // 60)
	with as_user(w.mgr.user):
		return exams.allocate(
			w.gk_paper,
			[w[k].employee for k in keys],
			ws.date(),
			ws.strftime("%H:%M:%S"),
			we.strftime("%H:%M:%S"),
			passing_marks=kw.pop("passing_marks", 3),
			duration_minutes=kw.pop("duration_minutes", max(1, min(30, window_minutes))),
			**kw,
		)


def _alloc_of(w, key, status=None):
	filters = {"employee": w[key].employee, "paper": w.gk_paper}
	if status:
		filters["status"] = status
	return frappe.db.get_value("GK Test Allocation", filters, "name", order_by="creation desc")


def test_gk_question_bank(w):
	_gk_world(w)
	base = {
		"doctype": "GK Question",
		"category": w.gk_cat,
		"option_a": "x",
		"option_b": "y",
		"option_c": "z",
		"option_d": "w",
		"correct_answer": "A",
	}
	expect_error(
		frappe.get_doc({**base, "question": "EPMS test: CAPITAL of tamil nadu ??"}).insert,
		contains="already in the bank",
	)
	expect_error(frappe.get_doc({**base, "question": "EPMS new q", "option_c": ""}).insert)
	expect_error(
		frappe.get_doc({**base, "question": "EPMS new q", "option_d": "X"}).insert, contains="same text"
	)
	paper = frappe.get_doc("GK Question Paper", w.gk_paper)
	check(paper.total_questions == 4 and paper.total_marks == 5, "paper totals computed")
	dup = frappe.get_doc(
		{
			"doctype": "GK Question Paper",
			"paper_name": "EPMS dup",
			"questions": [{"question": w.gk_q[0]}, {"question": w.gk_q[0]}],
		}
	)
	expect_error(dup.insert, contains="listed twice")


def _xlsx(rows):
	import io

	from openpyxl import Workbook

	from bb_performance_manager.services.question_import import HEADERS

	wb = Workbook()
	ws = wb.active
	ws.title = "Questions"
	ws.append(HEADERS)
	for r in rows:
		ws.append(r)
	buf = io.BytesIO()
	wb.save(buf)
	return buf.getvalue()


def test_gk_question_import(w):
	import io

	from openpyxl import load_workbook

	from bb_performance_manager.services import question_import as qi

	_gk_world(w)
	with as_user(w.mgr.user):
		tpl = load_workbook(io.BytesIO(qi.template()))
		check([c.value for c in tpl["Questions"][1]] == qi.HEADERS, "template headers")
	cat = w.gk_cat

	def row(q, ans="A", category=cat, a="1", b="2", c="3", d="4", marks=1):
		return [q, "Single Choice", category, "Easy", a, b, c, d, ans, marks, 0]

	bad = _xlsx(
		[
			row("EPMS import: good one"),
			row("EPMS import: no option C", c=None),
			row("EPMS import: bad answer", ans="E"),
			row("EPMS import: bad category", category="Nope"),
			row("EPMS import: GOOD one"),  # duplicate in file (row 2)
			row("EPMS test: 7 x 8?"),  # duplicate of the bank
			row("EPMS import: negative marks", marks=-1),
		]
	)
	before = frappe.db.count("GK Question")
	with as_user(w.mgr.user):
		pv = qi.preview("questions.xlsx", bad)
		where = {(e["row"], e["column"]) for e in pv["errors"]}
		for expected in (
			(3, "Option C"),
			(4, "Correct Option"),
			(5, "Test Name"),
			(6, "Question"),
			(7, "Question"),
			(8, "Marks"),
		):
			check(expected in where, f"error reported at row {expected[0]} / {expected[1]}: {sorted(where)}")
		check(
			not pv["can_import"] and pv["invalid"] == 6 and pv["valid"] == 1,
			f"summary {pv['invalid']}/{pv['valid']}",
		)
		out = qi.commit(pv["token"])
		check(out["imported"] == 0 and "Nothing was imported" in out["message"], "all or nothing")
		check(frappe.db.count("GK Question") == before, "no partial questions created")
		check(qi.error_report(pv["errors"])[:2] == b"PK", "error report is an xlsx")
		expect_error(qi.preview, "questions.csv", b"a,b", contains=".xlsx")
		good = qi.preview(
			"q.xlsx", _xlsx([row("EPMS import: alpha", ans="b"), row("EPMS import: beta", ans="Option D")])
		)
		check(good["can_import"] and good["total"] == 2, "clean file can import")
	with as_user(w.senior.user):
		expect_error(qi.commit, good["token"], exc=frappe.PermissionError)
	with as_user(w.mgr.user):
		done = qi.commit(good["token"])
		check(done["imported"] == 2 and frappe.db.count("GK Question") == before + 2, "imported")
		answers = sorted(
			frappe.get_all("GK Question", filters={"name": ["in", done["questions"]]}, pluck="correct_answer")
		)
		check(answers == ["B", "D"], "answer letters normalised")
		expect_error(qi.commit, good["token"], exc=frappe.PermissionError, contains="no longer available")
	with as_user(w.ex1.user):
		expect_error(qi.preview, "q.xlsx", bad, exc=frappe.PermissionError)
		expect_error(qi.create_test_name, "EPMS Import New Test", exc=frappe.PermissionError)

	# The test name chosen on the page: create it there, then every row goes into it.
	unknown = _xlsx([row("EPMS import: gamma", category="EPMS Import New Test"), row("EPMS import: delta", category="")])
	with as_user(w.mgr.user):
		pv = qi.preview("q.xlsx", unknown)
		check(pv["missing_test_names"] == ["EPMS Import New Test"], f"missing test names {pv['missing_test_names']}")
		where = {(e["row"], e["column"]) for e in pv["errors"]}
		check(where == {(2, "Test Name"), (3, "Test Name")}, f"test name errors {sorted(where)}")
		expect_error(qi.preview, "q.xlsx", unknown, "Does Not Exist", contains="does not exist")
		made = qi.create_test_name("  EPMS Import   New Test ")
		check(made == {"name": "EPMS Import New Test", "created": True}, f"created {made}")
		check(qi.create_test_name("epms import new test")["created"] is False, "same name in other case reused")
		check(
			any(t["name"] == "EPMS Import New Test" and t["questions"] == 0 for t in qi.test_names()),
			"listed with zero questions",
		)
		again = qi.revalidate(pv["token"], "EPMS Import New Test")
		check(again["can_import"] and again["category"] == "EPMS Import New Test", f"revalidate {again['errors']}")
		done = qi.commit(pv["token"], "EPMS Import New Test")
		cats = set(frappe.get_all("GK Question", filters={"name": ["in", done["questions"]]}, pluck="category"))
		check(done["imported"] == 2 and cats == {"EPMS Import New Test"}, f"imported into chosen test {cats}")
		# Imported questions land in the test's paper, ready to allocate.
		paper = frappe.get_doc("GK Question Paper", "EPMS Import New Test")
		check(
			done["papers"] == [{"name": paper.name, "created": True, "added": 2}]
			and paper.category == "EPMS Import New Test"
			and paper.is_active
			and sorted(r.question for r in paper.questions) == sorted(done["questions"]),
			f"paper created from the import {done['papers']}",
		)
		more = qi.preview("q.xlsx", _xlsx([row("EPMS import: epsilon", category="")]), "EPMS Import New Test")
		more = qi.commit(more["token"], "EPMS Import New Test")
		check(
			more["papers"] == [{"name": paper.name, "created": False, "added": 1}]
			and frappe.db.get_value("GK Question Paper", paper.name, "total_questions") == 3,
			f"next import appended to the same paper {more['papers']}",
		)
		ex = qi.preview("q.xlsx", _xlsx([row(qi.TEMPLATE_EXAMPLE)]))
		check(
			{(e["row"], e["column"]) for e in ex["errors"]} == {(2, "Question")} and not ex["can_import"],
			"template example row rejected",
		)
		# Repair: a test with loose questions and no paper gets one; tests with papers are only reported.
		frappe.get_doc(
			{"doctype": "GK Question Category", "category_name": "EPMS Loose Test"}
		).insert(ignore_permissions=True)
		loose = frappe.get_doc(
			{
				"doctype": "GK Question", "question": "EPMS import: loose one", "category": "EPMS Loose Test",
				"option_a": "1", "option_b": "2", "option_c": "3", "option_d": "4", "correct_answer": "A",
			}
		).insert(ignore_permissions=True)
		dry = {r["category"]: r for r in qi.papers_for_unassigned_questions(dry_run=True)}
		check(dry["EPMS Loose Test"]["would_add"] == [loose.name], f"dry run {dry.get('EPMS Loose Test')}")
		check(not frappe.db.exists("GK Question Paper", "EPMS Loose Test"), "dry run creates nothing")
		qi.papers_for_unassigned_questions()
		check(
			frappe.get_all("GK Question Paper Item", {"parent": "EPMS Loose Test"}, pluck="question") == [loose.name],
			"repair built the missing paper",
		)


def test_gk_allocation(w):
	from bb_performance_manager.services import exams

	_gk_world(w)
	out = _allocate(w, ("ex1", "ex2", "mgr"))
	check(len(out["created"]) == 2, "two allocated")
	check([x["employee"] for x in out["skipped"]] == [w.mgr.employee], "cannot allocate to yourself")
	again = _allocate(w, ("ex1",))
	check(
		not again["created"] and "already" in again["skipped"][0]["reason"].lower(), "no duplicate open test"
	)
	check(
		frappe.db.exists("EPMS Notification", {"recipient": w.ex1.user, "event": "exam_allocated"}),
		"employee told about the test",
	)
	with as_user(w.ex1.user):
		expect_error(
			exams.allocate,
			w.gk_paper,
			[w.ex2.employee],
			today(),
			"10:00",
			"11:00",
			3,
			exc=frappe.PermissionError,
		)
	with as_user(w.mgr.user):
		day = add_days(today(), 1)
		expect_error(
			exams.allocate, w.gk_paper, [w.ex3.employee], day, "10:00", "10:20", 3, 30, contains="longer than"
		)
		expect_error(
			exams.allocate, w.gk_paper, [w.ex3.employee], day, "10:00", "11:00", 9, contains="passing"
		)
		expect_error(
			exams.allocate,
			w.gk_paper,
			[w.ex3.employee],
			add_days(today(), -1),
			"10:00",
			"11:00",
			3,
			contains="closed",
		)
		expect_error(
			exams.allocate, w.gk_paper, [w.ex3.employee], day, "11:00", "10:00", 3, contains="after the start"
		)
		expect_error(
			exams.allocate,
			w.gk_paper,
			[w.ex3.employee],
			None,
			None,
			None,
			3,
			1500,
			open_24_hours=1,
			contains="24-hour",
		)
		# 24 hours: date and times are ignored (even a past date); opens now, closes a day later
		before = now_datetime().replace(second=0, microsecond=0)
		out = exams.allocate(
			w.gk_paper, [w.ex3.employee], add_days(today(), -1), "10:00", "11:00", 3, 30, open_24_hours=1
		)
		check(len(out["created"]) == 1, "24-hour test allocated")
		doc = frappe.get_doc("GK Test Allocation", out["created"][0])
		ws, we = get_datetime(doc.window_start), get_datetime(doc.window_end)
		check(doc.open_24_hours == 1 and ws >= before and ws <= now_datetime(), "24-hour test opens now")
		check(we == add_to_date(ws, hours=24), "24-hour test closes 24 hours later")
		check(doc.reminded_on, "no separate reminder for a test that is already open")
		exams.cancel(doc.name, "test cleanup")  # later tests allocate to ex3 again


def test_gk_attempt(w):
	import json

	from bb_performance_manager.api import exams as api
	from bb_performance_manager.services import exams

	_gk_world(w)
	if not _alloc_of(w, "ex1", "Scheduled"):
		_allocate(w, ("ex1",))
	name = _alloc_of(w, "ex1", "Scheduled")
	with as_user(w.ex2.user):
		expect_error(exams.start, name, exc=frappe.PermissionError)
	with as_user(w.ex1.user):
		st = api.start(name)
		blob = json.dumps(st, default=str)
		check("correct" not in blob and "explanation" not in blob, "no answers in the exam state")
		check(len(st["questions"]) == 4 and st["seconds_left"] > 0, "state with questions and time")
		check(api.start(name)["name"] == name, "starting again resumes")
		q1 = api.open_question(name, 1)
		check("correct" not in json.dumps(q1, default=str), "no answer in a question")
		check(
			q1["question"]["time_limit_seconds"] == 60 and q1["question"]["seconds_left"] > 50,
			"question clock started",
		)
	doc = frappe.get_doc("GK Test Allocation", name)
	key = {r.seq: r.correct_option for r in doc.answers}
	wrong = {r.seq: next(x for x in "ABCD" if x != r.correct_option) for r in doc.answers}
	with as_user(w.ex1.user):
		api.answer(name, 1, key[1])
		api.answer(name, 2, wrong[2])
		expect_error(api.answer, name, 3, "E", contains="A, B, C or D")
	# question 3 opened long ago: its time is over
	r3 = next(r for r in doc.answers if r.seq == 3)
	frappe.db.set_value("GK Test Answer", r3.name, "shown_on", add_to_date(now_datetime(), seconds=-120))
	with as_user(w.ex1.user):
		expect_error(api.answer, name, 3, key[3], contains="locked")
		check(api.state(name)["questions"][2]["locked"], "locked question shown as locked")
		# question 4 is neither answered nor timed out: the test can't be submitted yet
		expect_error(api.submit, name, contains="Still open: 4")
	r4 = next(r for r in doc.answers if r.seq == 4)
	frappe.db.set_value("GK Test Answer", r4.name, "shown_on", add_to_date(now_datetime(), seconds=-120))
	with as_user(w.ex1.user):
		res = api.submit(name)
	marks = {r.seq: r.marks for r in doc.answers}
	check(res["correct"] == 1 and res["incorrect"] == 1 and res["unanswered"] == 2, f"counts {res}")
	check(res["marks_obtained"] == marks[1] and res["total_marks"] == 5, "marks")
	check(
		res["result"] == ("Pass" if marks[1] >= 3 else "Fail")
		and res["percentage"] == round(marks[1] / 5 * 100, 2),
		"result",
	)
	check(len(res["review"]) == 4 and res["review"][0]["correct_option"] == key[1], "review after submission")
	with as_user(w.ex1.user):
		expect_error(api.answer, name, 4, "A", contains="not in progress")

	set_setting("result_visibility", "Not shown")
	with as_user(w.ex1.user):
		hidden = api.result(name)
		check(
			not hidden["visible"] and "marks_obtained" not in hidden and "review" not in hidden,
			"hidden result",
		)
	with as_user(w.mgr.user):
		check(api.result(name)["visible"], "management always sees results")
	set_setting("result_visibility", "After the test window closes")
	with as_user(w.ex1.user):
		check(not api.result(name)["visible"], "hidden until the window closes")
	frappe.db.set_value("GK Test Allocation", name, "window_end", add_to_date(now_datetime(), minutes=-1))
	with as_user(w.ex1.user):
		check(api.result(name)["visible"], "visible once the window closed")
	set_setting("result_visibility", "Right after submitting")
	set_setting("show_answer_review", 0)
	with as_user(w.ex1.user):
		check("review" not in api.result(name), "review off")
	set_setting("show_answer_review", 1)


def _fail_test(w, key):
	"""Allocate, start and submit a test with every answer wrong. Returns its name."""
	from bb_performance_manager.api import exams as api

	name = _allocate(w, (key,))["created"][0]
	with as_user(w[key].user):
		api.start(name)
	doc = frappe.get_doc("GK Test Allocation", name)
	with as_user(w[key].user):
		for r in doc.answers:
			api.answer(name, r.seq, next(x for x in "ABCD" if x != r.correct_option))
		api.submit(name)
	return name


def test_gk_retest(w):
	import datetime as dt

	from bb_performance_manager.api import exams as api
	from bb_performance_manager.services import exams

	from bb_performance_manager.services import ranking
	from bb_performance_manager.services.periods import MONTHLY, period_for

	_gk_world(w)
	set_setting("gk_wrong_answer_points", 0.5)
	month = period_for(MONTHLY, today())
	before = next(r for r in ranking.compute(month, [w.ex3.employee]))
	failed = _fail_test(w, "ex3")
	saved = frappe.db.get_value(
		"GK Test Allocation", failed, ["result", "retest_due", "attempt_no", "incorrect", "penalty_points"], as_dict=True
	)
	check(saved.result == "Fail" and saved.retest_due == 1 and saved.attempt_no == 1, f"failed -> due {saved}")
	check(saved.incorrect == 4 and saved.penalty_points == 2, f"4 wrong x 0.5 = 2 penalty points {saved}")
	after = next(r for r in ranking.compute(month, [w.ex3.employee]))
	check(
		after.exam_points == before.exam_points + 2 and after.points == before.points + 2,
		f"wrong answers added to Team Performance points {before.points} -> {after.points}",
	)
	check(
		frappe.db.exists(
			"EPMS Notification", {"recipient": w.mgr.user, "event": "exam_retest_due", "reference_name": failed}
		),
		"allocator told a retest is due",
	)
	with as_user(w.mgr.user):
		due = api.allocations(retest_due=1)["rows"]
		check(failed in [r.name for r in due], "retest-due filter lists it")
		res = api.result(failed)
		check(res["retest_due"] and res["can_schedule_retest"], "manager may schedule")
	with as_user(w.ex3.user):
		check(not api.result(failed)["can_schedule_retest"], "employee may not schedule")
		expect_error(api.retest, failed, now_datetime().date(), "10:00", "11:00", exc=frappe.PermissionError)

	now = now_datetime()
	day = (now + dt.timedelta(days=1)).date()
	with as_user(w.mgr.user):
		expect_error(api.retest, failed, day, "11:00", "10:00", contains="after the start")
		first = api.retest(failed, day, "10:00", "11:00")
	re1 = frappe.get_doc("GK Test Allocation", first["name"])
	orig = frappe.get_doc("GK Test Allocation", failed)
	check(
		re1.attempt_no == 2 and re1.retest_of == failed and re1.paper == orig.paper and re1.randomize == 1,
		"retest linked, next attempt, same paper",
	)
	check(
		re1.passing_marks == orig.passing_marks and re1.duration_minutes == orig.duration_minutes,
		"retest keeps the pass mark and duration",
	)
	check(orig.retest == re1.name and not orig.retest_due, "no longer due once scheduled")
	check(
		frappe.db.exists("EPMS Notification", {"recipient": w.ex3.user, "event": "exam_retest", "reference_name": re1.name}),
		"employee told about the retest",
	)
	with as_user(w.mgr.user):
		expect_error(api.retest, failed, day, "12:00", "13:00", contains="already scheduled")
		exams.cancel(re1.name, "Clash with class")
	orig.reload()
	check(orig.retest_due and not orig.retest, "cancelled retest is due again")

	# a retest closing untaken adds the missed-retest points and is due again
	set_setting("gk_missed_retest_points", 20)
	with as_user(w.mgr.user):
		skipped = api.retest(failed, day, "10:00", "11:00")["name"]
	frappe.db.set_value("GK Test Allocation", skipped, "window_end", add_to_date(now_datetime(), minutes=-1))
	exams.run_due()
	missed = frappe.db.get_value("GK Test Allocation", skipped, ["status", "penalty_points"], as_dict=True)
	check(missed.status == "Missed" and missed.penalty_points == 20, f"missed retest: 20 points {missed}")
	orig.reload()
	check(orig.retest_due and not orig.retest, "missed retest is due again")
	after_missed = next(r for r in ranking.compute(month, [w.ex3.employee]))
	check(after_missed.points == after.points + 20, "missed retest counted in Team Performance")
	with as_user(w.mgr.user):
		res = api.result(skipped)
		check(res["penalty_points"] == 20 and "20" in res["message"], f"missed retest result {res}")
	after = after_missed

	# a passed test needs no retest; a failed retest is due its own
	with as_user(w.mgr.user):
		second = api.retest(failed, now.date(), (now - dt.timedelta(minutes=5)).strftime("%H:%M:%S"), "23:59:00", duration_minutes=1)
	re2 = second["name"]
	with as_user(w.ex3.user):
		api.start(re2)
		doc = frappe.get_doc("GK Test Allocation", re2)
		# one 1-mark question wrong, the rest right: still a pass
		wrong_seq = next(r.seq for r in doc.answers if r.marks == 1)
		for r in doc.answers:
			bad = next(x for x in "ABCD" if x != r.correct_option)
			api.answer(re2, r.seq, bad if r.seq == wrong_seq else r.correct_option)
		res = api.submit(re2)
		check(res["result"] == "Pass" and res["incorrect"] == 1, f"retest passed {res}")
		check(not res["counts_in_ranking"] and res["penalty_points"] == 0, "retest wrong answers add no points")
	check(not frappe.db.get_value("GK Test Allocation", re2, "retest_due"), "a pass is not due a retest")
	final = next(r for r in ranking.compute(month, [w.ex3.employee]))
	check(final.points == after.points, "retest marks not counted in Team Performance")
	check(
		exams.average_percentages(month, [final]).get(w.ex3.employee) == 0,
		"GK average from the first attempt only (0%), not the retest",
	)
	with as_user(w.mgr.user):
		expect_error(api.retest, re2, day, "10:00", "11:00", contains="Only a failed test")


def test_gk_timing_and_scheduler(w):
	from bb_performance_manager.api import exams as api
	from bb_performance_manager.services import exams, ranking
	from bb_performance_manager.services.periods import MONTHLY, period_for

	_gk_world(w)
	_allocate(w, ("ex2", "ex3", "ex4"), randomize=1)
	n2, n3, n4 = (_alloc_of(w, k, "Scheduled") for k in ("ex2", "ex3", "ex4"))

	# time up mid-test: the next request submits it and still answers normally
	with as_user(w.ex2.user):
		api.start(n2)
		api.answer(n2, 1, "A")
	frappe.db.set_value("GK Test Allocation", n2, "deadline", add_to_date(now_datetime(), seconds=-30))
	with as_user(w.ex2.user):
		late = api.answer(n2, 2, "B")
	check(late["time_up"] and late["status"] == "Submitted", "time-up answered as submitted, not an error")
	saved = frappe.db.get_value(
		"GK Test Allocation", n2, ["status", "submit_reason", "attempted"], as_dict=True
	)
	check(
		saved.status == "Submitted" and saved.submit_reason == "Time ran out" and saved.attempted == 1,
		"grading kept",
	)

	# random order is a permutation, fixed per attempt
	with as_user(w.ex3.user):
		api.start(n3)
	order = [
		r.question for r in sorted(frappe.get_doc("GK Test Allocation", n3).answers, key=lambda r: r.seq)
	]
	check(sorted(order) == sorted(w.gk_q), "randomised order uses every question once")

	# scheduler: expired attempt submitted, unstarted closed test missed, upcoming reminded
	frappe.db.set_value("GK Test Allocation", n3, "deadline", add_to_date(now_datetime(), minutes=-5))
	set_setting("gk_missed_test_points", 10)
	frappe.db.set_value("GK Test Allocation", n4, "window_end", add_to_date(now_datetime(), minutes=-1))
	out = exams.run_due()
	check(
		frappe.db.get_value("GK Test Allocation", n3, "status") == "Submitted",
		"expired attempt auto-submitted",
	)
	check(frappe.db.get_value("GK Test Allocation", n4, "status") == "Missed", "never started -> Missed")
	check(
		frappe.db.get_value("GK Test Allocation", n4, "penalty_points") == 10,
		"missed first attempt: Settings > missed GK test points",
	)
	check(out["auto_submitted"] >= 1 and out["missed"] >= 1, f"summary {out}")
	with as_user(w.ex4.user):
		expect_error(exams.start, n4, contains="missed")

	future = _allocate(w, ("ex4",), start_offset=60, end_offset=120)["created"][0]
	with as_user(w.ex4.user):
		expect_error(exams.start, future, contains="opens at")
		tests = api.my_tests()
		check(future in [r.name for r in tests["upcoming"]], "upcoming list")
		check(any(r.name == n4 for r in tests["history"]), "history list")
	exams.run_due()
	check(frappe.db.get_value("GK Test Allocation", future, "reminded_on"), "upcoming test reminded")
	before = frappe.db.count("EPMS Notification", {"reference_name": future, "event": "exam_reminder"})
	exams.run_due()
	check(
		frappe.db.count("EPMS Notification", {"reference_name": future, "event": "exam_reminder"})
		== before
		== 1,
		"reminded once",
	)
	with as_user(w.mgr.user):
		check(
			exams.cancel(future, "Rescheduled").status == "Cancelled", "management cancels a scheduled test"
		)
		expect_error(exams.cancel, n3, "x", contains="not started")
		listing = api.allocations(paper=w.gk_paper)
		check(listing["total"] >= 4, "management list")
	with as_user(w.ex1.user):
		expect_error(api.allocations, exc=frappe.PermissionError)
	check(
		not frappe.has_permission(
			"GK Test Allocation", "read", doc=frappe.get_doc("GK Test Allocation", n2), user=w.ex2.user
		),
		"no desk access to own attempt",
	)

	# tie-breaker: higher GK average ranks higher among equal points
	month = period_for(MONTHLY, today())
	avg = exams.average_percentages(
		month, [frappe._dict(employee=w.ex2.employee), frappe._dict(employee=w.ex4.employee)]
	)
	check(w.ex2.employee in avg and w.ex4.employee not in avg, "average only from submitted tests")
	check("Higher GK exam average" in ranking.TIE_BREAKERS, "GK tie-breaker registered")


# ---------------------------------------------------------------------------- phase 9: referrals
def _pdf() -> bytes:
	import io

	from pypdf import PdfWriter

	writer = PdfWriter()
	writer.add_blank_page(width=200, height=200)
	buf = io.BytesIO()
	writer.write(buf)
	return buf.getvalue()


PDF = _pdf()
BROKEN_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _refer(w, key, mobile, **kw):
	from bb_performance_manager.services import referrals

	with as_user(w[key].user):
		return referrals.submit(
			kw.pop("candidate_name", "EPMS Candidate"), mobile, kw.pop("position", "Maths Teacher"), **kw
		)


def test_referral_submit(w):
	from bb_performance_manager.services import referrals

	check(
		{r.role for r in frappe.get_doc(SETTINGS).referral_reviewer_roles}
		== {"Helpdesk Senior Manager", "Helpdesk MD", "HR Manager", "HR User"},
		"default reviewer roles",
	)
	expect_error(_refer, w, "staff1", "12345", contains="valid mobile")
	expect_error(_refer, w, "staff1", "9876500001", email="not-an-email", contains="valid email")
	expect_error(_refer, w, "staff1", "9876500001", candidate_name=" ", contains="required")
	with as_user(w.nobody):
		expect_error(referrals.submit, "X", "9876500001", "Y", exc=frappe.PermissionError)
	r = _refer(
		w, "staff1", "+91 98765 00001", email="cand@example.com", qualification="B.Sc", experience="2 years"
	)
	check(
		r.status == "Submitted" and r.referred_by == w.staff1.employee and r.mobile_key == "9876500001",
		"submitted",
	)
	check(
		frappe.db.exists(
			"EPMS Notification",
			{"reference_name": r.name, "recipient": w.md.user, "event": "referral_submitted"},
		),
		"reviewers told",
	)
	check(
		not frappe.db.exists("EPMS Notification", {"reference_name": r.name, "recipient": w.mgr.user}),
		"a manager who is not a reviewer is not told",
	)
	err = expect_error(_refer, w, "staff2", "9876500001", contains="already been referred")
	check("staff1" not in str(err).lower() and "Epms Staff1" not in str(err), "does not reveal who referred")
	set_setting("referral_daily_limit", 2)
	_refer(w, "staff2", "9876500002")
	_refer(w, "staff2", "9876500003")
	expect_error(_refer, w, "staff2", "9876500004", contains="up to 2")
	set_setting("referral_daily_limit", 10)
	w.referral = r.name


def test_referral_resume_and_privacy(w):
	from bb_performance_manager.api import referrals as api
	from bb_performance_manager.services import referrals

	check("referral" in w, "needs test_referral_submit")
	name = w.referral
	with as_user(w.staff2.user):
		expect_error(referrals.save_resume, name, "cv.pdf", PDF, exc=frappe.PermissionError)
		expect_error(api.get, name, exc=frappe.PermissionError)
	with as_user(w.staff1.user):
		expect_error(referrals.save_resume, name, "cv.exe", b"MZ", contains="pdf")
		expect_error(referrals.save_resume, name, "cv.pdf", BROKEN_PDF, contains="could not be read")
		f = referrals.save_resume(name, "cv.pdf", PDF)
		check(f["file_url"].startswith("/private/files/"), "resume stored privately")
		mine = api.mine()
		check(
			[x.name for x in mine["rows"]] == [name] and mine["counts"]["Submitted"] == 1,
			"own referrals listed",
		)
		own_view = api.get(name)
		check("internal_notes" not in own_view and own_view["can_attach_resume"], "referrer view")
	fdoc = frappe.get_doc("File", {"file_url": f["file_url"]})
	check(frappe.has_permission("File", "read", doc=fdoc, user=w.staff1.user), "referrer opens the resume")
	check(frappe.has_permission("File", "read", doc=fdoc, user=w.senior.user), "reviewer opens the resume")
	check(not frappe.has_permission("File", "read", doc=fdoc, user=w.staff2.user), "other staff cannot")
	check(not frappe.has_permission("File", "read", doc=fdoc, user=w.mgr.user), "non-reviewer manager cannot")
	with as_user(w.mgr.user):
		expect_error(api.review_list, exc=frappe.PermissionError)
		expect_error(api.get, name, exc=frappe.PermissionError)

	# SQL condition and Python check agree
	names = frappe.get_all("Staff Referral", pluck="name")
	for key in ("staff1", "staff2", "mgr", "senior"):
		user = w[key].user
		with as_user(user):
			cond = permissions.get_staff_referral_conditions(user)
			where = f" where {cond}" if cond else ""
			sql = set(frappe.db.sql_list(f"select name from `tabStaff Referral`{where}"))
			py = {n for n in names if referrals.can_read(frappe.get_doc("Staff Referral", n), user)}
			check(sql == py, f"{key}: SQL and Python agree")


def test_referral_review(w):
	from bb_performance_manager.api import referrals as api
	from bb_performance_manager.services import referrals

	check("referral" in w, "needs test_referral_submit")
	name = w.referral
	with as_user(w.senior.user):
		listing = api.review_list(search="EPMS Candidate")
		check(
			name in [r.name for r in listing["rows"]] and "internal_notes" in listing["rows"][0],
			"reviewer list",
		)
		expect_error(referrals.update_status, name, "Submitted", contains="choose")
		r = referrals.update_status(
			name, "Under Review", "Thanks, we will call them", "Strong maths background"
		)
		check(r.status == "Under Review" and r.status_updated_by == w.senior.user, "status updated")
	check(
		frappe.db.exists(
			"EPMS Notification",
			{"reference_name": name, "recipient": w.staff1.user, "event": "referral_status"},
		),
		"referrer told",
	)
	with as_user(w.staff1.user):
		view = api.get(name)
		check(
			view["status_note"] == "Thanks, we will call them" and "internal_notes" not in view,
			"note shared, internal kept",
		)
		expect_error(referrals.save_resume, name, "cv2.pdf", PDF, contains="being reviewed")
		expect_error(referrals.update_status, name, "Hired", exc=frappe.PermissionError)
	with as_user(w.md.user):
		referrals.update_status(name, "Rejected", "Position filled")
	again = _refer(w, "staff2", "9876500001", candidate_name="EPMS Candidate again")
	check(again.status == "Submitted", "a rejected candidate can be referred again")
	with as_user(w.md.user):
		referrals.update_status(name, "Under Review")
		referrals.update_status(name, "Hired", "Joined on Monday")
		expect_error(referrals.update_status, name, "Rejected", contains="hired")
	own = _refer(w, "senior", "9876500099", candidate_name="EPMS Senior's friend")
	with as_user(w.senior.user):
		expect_error(
			referrals.update_status, own.name, "Hired", exc=frappe.PermissionError, contains="you referred"
		)
	with as_user(w.md.user):
		check(referrals.update_status(own.name, "Contacted").status == "Contacted", "another reviewer may")


# ---------------------------------------------------------------------------- phase 10: dashboards
def test_dashboards(w):
	from bb_performance_manager.api import dashboard, session
	from bb_performance_manager.services import periods, ranking

	record_as(w.mgr.user, w.staff2.employee, w.heavy, description="dashboard check")
	with as_user(w.staff2.user):
		d = dashboard.employee()
		month = periods.period_for(periods.MONTHLY, today())
		pts, cnt = ranking.mistake_totals(month, [w.staff2.employee]).get(w.staff2.employee, (0.0, 0))
		check(
			d["month"]["points"] == pts and d["month"]["mistakes"] == cnt,
			"employee totals match the ranking engine",
		)
		check(d["pending_acknowledgements"]["count"] >= 1, "pending acknowledgement counted")
		check(d["kpi"]["rank"] is not None and d["kpi"]["of"] >= 1, "own KPI standing")
		check(not session.get_boot()["roles"]["management"], "staff boot has no management role")
		expect_error(dashboard.management, exc=frappe.PermissionError)
	with as_user(w.mgr.user):
		m = dashboard.management()
		check(m["totals"]["employees"] >= 1 and m["totals"]["mistakes"] >= 1, "management totals")
		check(len(m["trend"]) == getdate(today()).day, "one trend point per day so far")
		check(any(r["category"] == w.category for r in m["categories"]), "category breakdown")
		boot = session.get_boot()
		check(boot["roles"]["management"] and not boot["roles"]["referral_reviewer"], "manager boot flags")
	with as_user(w.nobody):
		expect_error(dashboard.employee, exc=frappe.PermissionError)


TESTS = [
	test_install_defaults,
	test_deadline_rule,
	test_default_points_and_snapshot,
	test_points_override,
	test_record_requires_identifier_and_audio,
	test_record_flow_end_to_end,
	test_duplicates,
	test_record_permissions,
	test_acknowledge_and_dispute,
	test_resolution,
	test_desk_cannot_bypass_workflow,
	test_cancel,
	test_auto_acknowledge,
	test_permission_mirrors,
	test_api_views,
	test_periods,
	test_ranking_order,
	test_eligibility,
	test_snapshot_and_history,
	test_leaderboard_api,
	test_escalation_thresholds,
	test_meeting_workflow,
	test_meeting_reminders_and_views,
	test_worklist_periods,
	test_worklist_generation,
	test_worklist_by_designation,
	test_worklist_submit_and_verify,
	test_worklist_missed,
	test_worklist_views_and_ranking,
	test_attendance_rules_setup,
	test_attendance_mistakes,
	test_attendance_reconciliation,
	test_gk_question_bank,
	test_gk_question_import,
	test_gk_allocation,
	test_gk_attempt,
	test_gk_retest,
	test_gk_timing_and_scheduler,
	test_referral_submit,
	test_referral_resume_and_privacy,
	test_referral_review,
	test_dashboards,
]


def run(only: str | None = None):
	from bb_performance_manager import utils

	def no_commit(*args, **kwargs):
		raise Fail("a commit was attempted during the integration run")

	from bb_performance_manager.services import referrals, worklists

	# File content is written to disk, which a rollback does not undo: remember and delete it
	written = []

	def tracked(real):
		def insert(f):
			real(f)
			written.append(f.get_full_path())

		return insert

	results, started = [], time.time()
	original_user = frappe.session.user
	with (
		mock.patch.object(frappe.db, "commit", no_commit),
		mock.patch.object(worklists, "_insert_file", tracked(worklists._insert_file)),
		mock.patch.object(referrals, "_insert_file", tracked(referrals._insert_file)),
		mock.patch.object(utils, "get_settings", lambda: frappe.get_doc(SETTINGS)),
	):
		try:
			frappe.db.begin()
			w = build_world()
			for test in TESTS:
				if only and only not in test.__name__:
					continue
				frappe.db.savepoint("epms_test")
				try:
					test(w)
					results.append((test.__name__, "ok", ""))
				except Exception as e:
					frappe.db.rollback(save_point="epms_test")
					results.append((test.__name__, "FAIL", f"{e}\n{traceback.format_exc(limit=4)}"))
				finally:
					frappe.set_user("Administrator")
					_reset_caches()
		finally:
			frappe.db.rollback()
			frappe.set_user(original_user)
			frappe.clear_document_cache(SETTINGS)
			_reset_caches()
			import os

			for path in written:
				if path and os.path.isfile(path):
					os.remove(path)

	failed = [r for r in results if r[1] != "ok"]
	for name, status, detail in results:
		print(f"{status:4}  {name}")
		if detail:
			print("      " + detail.replace("\n", "\n      "))
	print(
		f"\n{len(results) - len(failed)}/{len(results)} passed in {time.time() - started:.1f}s (rolled back)"
	)
	if failed:
		raise SystemExit(1)
