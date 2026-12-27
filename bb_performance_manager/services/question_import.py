"""Excel import of GK questions: template, validation with row numbers, preview, all-or-nothing commit.

Flow
----
0. The user picks the test name (GK Question Category) on the import page, or creates a new one
   there with ``create_test_name()``. Every row of the file is then imported into that test and the
   spreadsheet's Test Name column may be left empty. Without a chosen test, each row's Test Name
   column is used and must name an existing test.
1. ``template()`` builds the .xlsx to fill in (headers + one example row + an instructions sheet).
2. ``preview(file)`` stores the upload privately, validates every row and returns the parsed
   rows and every error with its Excel row number. Nothing is created.
3. ``commit(token)`` validates the stored file again and imports **only if there are no errors**,
   in one transaction, so a bad file never leaves half its questions behind. The stored file is
   deleted afterwards. Only the person who uploaded it may import it.
4. The imported questions are added to the test's question paper (a GK Question Paper named after
   the test name, created if missing), so they can be allocated straight away. Papers built by hand
   are left untouched.
"""

import io

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from bb_performance_manager import permissions
from bb_performance_manager.constants import GK_PAPER, GK_QUESTION, Exam

COLUMNS = (
	("question", "Question", True),
	("question_type", "Question Type", False),
	("category", "Test Name", False),  # required only when no test is chosen on the page
	("difficulty", "Difficulty", False),
	("option_a", "Option A", True),
	("option_b", "Option B", True),
	("option_c", "Option C", True),
	("option_d", "Option D", True),
	("correct_answer", "Correct Option", True),
	("marks", "Marks", False),
	("time_limit_seconds", "Time Limit (seconds)", False),
)
HEADERS = [label for _f, label, _r in COLUMNS]
MAX_ROWS = 2000
MAX_BYTES = 5 * 1024 * 1024
FOLDER_TAG = "epms-question-import"
TEMPLATE_EXAMPLE = "Which is the largest planet in our solar system?"


# ---------------------------------------------------------------------------- template
def template() -> bytes:
	from openpyxl import Workbook
	from openpyxl.styles import Font

	wb = Workbook()
	ws = wb.active
	ws.title = "Questions"
	ws.append(HEADERS)
	for cell in ws[1]:
		cell.font = Font(bold=True)
	example_category = frappe.db.get_value("GK Question Category", {}, "name") or "General Knowledge"
	ws.append(
		[
			TEMPLATE_EXAMPLE,
			"Single Choice",
			example_category,
			"Easy",
			"Earth",
			"Jupiter",
			"Saturn",
			"Mars",
			"B",
			1,
			60,
		]
	)
	for i, width in enumerate((60, 14, 22, 11, 24, 24, 24, 24, 15, 8, 18), start=1):
		ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = width
	help_ws = wb.create_sheet("How to fill")
	for line in (
		("Column", "Rules"),
		("Question", "Required. The same question cannot appear twice (in the file or the bank)."),
		("Question Type", "Single Choice (leave empty for Single Choice)."),
		(
			"Test Name",
			"Optional when you choose the test name on the import page (every row then goes into it). "
			"Otherwise required, and it must match an existing test name exactly.",
		),
		("Difficulty", "Easy, Medium or Hard (empty = Medium)."),
		("Option A-D", "All four required, each different."),
		("Correct Option", "A, B, C or D."),
		("Marks", "Number above 0 (empty = 1)."),
		("Time Limit (seconds)", "0 or empty uses the paper's or the default time per question."),
		("", "Delete the example row before importing."),
	):
		help_ws.append(list(line))
	help_ws.column_dimensions["A"].width = 22
	help_ws.column_dimensions["B"].width = 90
	buf = io.BytesIO()
	wb.save(buf)
	return buf.getvalue()


# ---------------------------------------------------------------------------- parsing & validation
def _read(content: bytes) -> list[tuple[int, dict]]:
	from openpyxl import load_workbook

	try:
		wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
	except Exception:
		frappe.throw(_("This is not a valid .xlsx file. Download the template and fill it in."))
	ws = wb["Questions"] if "Questions" in wb.sheetnames else wb.worksheets[0]
	rows = list(ws.iter_rows(values_only=True))
	if not rows:
		frappe.throw(_("The file is empty."))
	header = [cstr(h).strip().lower() for h in rows[0]]
	index = {}
	missing = []
	for field, label, required in COLUMNS:
		if label.lower() in header:
			index[field] = header.index(label.lower())
		elif required:
			missing.append(label)
	if missing:
		frappe.throw(_("These columns are missing: {0}. Use the template.").format(", ".join(missing)))
	out = []
	for excel_row, values in enumerate(rows[1:], start=2):
		record = {f: (values[i] if i < len(values) else None) for f, i in index.items()}
		if all(cstr(v).strip() == "" for v in record.values()):
			continue  # blank line
		out.append((excel_row, record))
	if len(out) > MAX_ROWS:
		frappe.throw(_("Import at most {0} questions per file.").format(MAX_ROWS))
	return out


# ---------------------------------------------------------------------------- test names
def test_names() -> list[dict]:
	"""Every test name (GK Question Category) with how many questions it already holds."""
	permissions.require_management()
	counts = {
		r.category: r.n
		for r in frappe.get_all(
			GK_QUESTION, fields=["category", {"COUNT": "name", "as": "n"}], group_by="category", order_by="category asc"
		)
	}
	return [
		{"name": n, "questions": counts.get(n, 0)}
		for n in frappe.get_all("GK Question Category", pluck="name", order_by="name asc")
	]


def create_test_name(name: str, description: str | None = None) -> dict:
	"""Create a test name from the import page. An existing name (any letter case) is returned as is."""
	permissions.require_management()
	name = " ".join(cstr(name).split())
	if not name:
		frappe.throw(_("Enter the test name."))
	if len(name) > 140:
		frappe.throw(_("Keep the test name under 140 characters."))
	existing = _match_test_name(name)
	if existing:
		return {"name": existing, "created": False}
	doc = frappe.get_doc(
		{"doctype": "GK Question Category", "category_name": name, "description": cstr(description).strip()}
	)
	doc.flags.ignore_permissions = True  # management is checked above
	doc.insert()
	return {"name": doc.name, "created": True}


def _match_test_name(name: str) -> str | None:
	wanted = " ".join(cstr(name).split()).lower()
	for n in frappe.get_all("GK Question Category", pluck="name"):
		if " ".join(n.split()).lower() == wanted:
			return n
	return None


def _chosen_test(category: str | None) -> str | None:
	if not cstr(category).strip():
		return None
	name = _match_test_name(category)
	if not name:
		frappe.throw(_("The test name '{0}' does not exist. Create it first.").format(category))
	return name


def _validate(parsed, category: str | None = None) -> tuple[list[dict], list[dict]]:
	from bb_performance_manager.services.exams import question_key

	categories = {" ".join(n.split()).lower(): n for n in frappe.get_all("GK Question Category", pluck="name")}
	clean, errors = [], []
	seen = {}
	for excel_row, rec in parsed:
		row_errors = []

		def err(column, message, excel_row=excel_row, row_errors=row_errors):
			row_errors.append({"row": excel_row, "column": column, "message": message})

		q = {f: cstr(rec.get(f)).strip() for f, _l, _r in COLUMNS}
		if category:
			q["category"] = category  # the test chosen on the page wins over the column
		for field, label, required in COLUMNS:
			if (required or field == "category") and not q[field]:
				err(label, _("Required (or choose the test name on the import page)."))
		q["question_type"] = q["question_type"] or "Single Choice"
		if q["question_type"] not in Exam.QUESTION_TYPES:
			err("Question Type", _("Only Single Choice is supported."))
		if q["category"] and not category:
			match = categories.get(" ".join(q["category"].split()).lower())
			if match:
				q["category"] = match
			else:
				err(
					"Test Name",
					_("No test name '{0}'. Create it first or choose the test name on the import page.").format(
						q["category"]
					),
				)
		q["difficulty"] = (q["difficulty"] or "Medium").title()
		if q["difficulty"] not in Exam.DIFFICULTIES:
			err("Difficulty", _("Use Easy, Medium or Hard."))
		answer = q["correct_answer"].upper().replace("OPTION", "").strip()
		if q["correct_answer"] and answer not in Exam.OPTIONS:
			err("Correct Option", _("Use A, B, C or D."))
		q["correct_answer"] = answer
		options = [q[f"option_{x.lower()}"].lower() for x in Exam.OPTIONS if q[f"option_{x.lower()}"]]
		if len(options) == 4 and len(set(options)) < 4:
			err("Options", _("Two options have the same text."))
		raw_marks = rec.get("marks")
		marks = flt(raw_marks) if cstr(raw_marks).strip() else 1.0
		if marks <= 0:
			err("Marks", _("Must be a number above 0."))
		q["marks"] = marks
		raw_time = rec.get("time_limit_seconds")
		q["time_limit_seconds"] = cint(raw_time) if cstr(raw_time).strip() else 0
		if q["time_limit_seconds"] < 0:
			err("Time Limit (seconds)", _("Cannot be negative."))
		q["is_active"] = 1  # imported questions are always active

		if q["question"]:
			key = question_key(q["question"])
			if key == question_key(TEMPLATE_EXAMPLE):
				err("Question", _("This is the template's example row. Delete it before importing."))
			elif key in seen:
				err("Question", _("Same question as row {0}.").format(seen[key]))
			else:
				seen[key] = excel_row
				existing = frappe.db.get_value(GK_QUESTION, {"question_key": key})
				if existing:
					err("Question", _("Already in the question bank ({0}).").format(existing))
		q["row"] = excel_row
		clean.append(q)
		errors.extend(row_errors)
	return clean, errors


def _summary(clean, errors, category: str | None = None) -> dict:
	bad_rows = {e["row"] for e in errors}
	missing_tests = sorted(
		{q["category"] for q in clean if q["category"]}
		- set(frappe.get_all("GK Question Category", pluck="name"))
	)
	return {
		"category": category,
		"missing_test_names": missing_tests,
		"rows": clean,
		"errors": errors,
		"total": len(clean),
		"valid": len([q for q in clean if q["row"] not in bad_rows]),
		"invalid": len(bad_rows),
		"can_import": bool(clean) and not errors,
	}


# ---------------------------------------------------------------------------- preview / commit
def preview(filename: str, content: bytes, category: str | None = None) -> dict:
	permissions.require_management()
	category = _chosen_test(category)
	if not (filename or "").lower().endswith(".xlsx"):
		frappe.throw(_("Upload the .xlsx template."))
	if len(content or b"") > MAX_BYTES:
		frappe.throw(_("The file is larger than 5 MB."))
	clean, errors = _validate(_read(content), category)
	f = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{FOLDER_TAG}-{frappe.generate_hash(length=8)}.xlsx",
			"is_private": 1,
			"content": content,
		}
	)
	f.flags.ignore_permissions = True
	f.insert()
	out = _summary(clean, errors, category)
	out["token"] = f.name
	return out


def revalidate(token: str, category: str | None = None) -> dict:
	"""Check the uploaded file again, e.g. after choosing or creating a test name. Creates nothing."""
	f = _stored(token)
	category = _chosen_test(category)
	clean, errors = _validate(_read(f.get_content()), category)
	out = _summary(clean, errors, category)
	out["token"] = f.name
	return out


def _stored(token: str):
	ctx = permissions.require_management()
	f = frappe.db.get_value("File", token, ["name", "owner", "file_name"], as_dict=True) if token else None
	if not f or not (f.file_name or "").startswith(FOLDER_TAG) or f.owner != ctx.user:
		frappe.throw(_("Upload the file again: this import is no longer available."), frappe.PermissionError)
	return frappe.get_doc("File", f.name)


def commit(token: str, category: str | None = None) -> dict:
	f = _stored(token)
	category = _chosen_test(category)
	clean, errors = _validate(_read(f.get_content()), category)
	if errors or not clean:
		out = _summary(clean, errors, category)
		out["imported"] = 0
		out["message"] = _("Nothing was imported. Fix the {0} rows with errors and upload again.").format(
			out["invalid"]
		)
		return out
	created = []
	by_test: dict[str, list[str]] = {}
	for q in clean:
		doc = frappe.get_doc({"doctype": GK_QUESTION, **{k: v for k, v in q.items() if k != "row"}})
		doc.insert()
		created.append(doc.name)
		by_test.setdefault(doc.category, []).append(doc.name)
	papers = [add_to_test_paper(test, names) for test, names in by_test.items()]
	frappe.delete_doc("File", f.name, ignore_permissions=True)
	return {
		"imported": len(created),
		"questions": created,
		"category": category,
		"papers": papers,
		"errors": [],
		"can_import": False,
	}


# ---------------------------------------------------------------------------- question papers
def _test_paper_name(category: str) -> str:
	"""The paper that holds a test's imported questions: named after the test, unless that name is
	taken by a paper of another test."""
	other = frappe.db.get_value(GK_PAPER, category, "category")
	if other is None or other == category:
		return category
	return f"{category} (Imported)"


def add_to_test_paper(category: str, questions: list[str]) -> dict:
	"""Append ``questions`` to the test's paper (see ``_test_paper_name``), creating it if needed.
	Questions already in that paper are skipped. Returns {name, created, added}."""
	name = _test_paper_name(category)
	exists = frappe.db.exists(GK_PAPER, name)
	paper = (
		frappe.get_doc(GK_PAPER, name)
		if exists
		else frappe.get_doc({"doctype": GK_PAPER, "paper_name": name, "category": category, "is_active": 1})
	)
	have = {r.question for r in paper.questions}
	added = [q for q in questions if q not in have]
	for q in added:
		paper.append("questions", {"question": q})
	if added:
		paper.flags.ignore_permissions = True  # management is checked by the caller
		paper.save() if exists else paper.insert()
	return {"name": paper.name, "created": not exists and bool(added), "added": len(added)}


def papers_for_unassigned_questions(dry_run: bool = False) -> list[dict]:
	"""Repair: for every test name that has active questions but no question paper at all, create its
	paper from those questions. Tests that already have papers (built by hand) are only reported.
	The template's example question is never added."""
	from bb_performance_manager.services.exams import question_key

	example = question_key(TEMPLATE_EXAMPLE)
	in_a_paper = set(frappe.get_all("GK Question Paper Item", pluck="question", distinct=True))
	with_papers = set(frappe.get_all(GK_PAPER, pluck="category", distinct=True))
	loose: dict[str, list[str]] = {}
	for q in frappe.get_all(
		GK_QUESTION,
		filters={"is_active": 1},
		fields=["name", "category", "question_key"],
		order_by="creation asc",
	):
		if q.name not in in_a_paper and q.category and q.question_key != example:
			loose.setdefault(q.category, []).append(q.name)
	out = []
	for category, names in loose.items():
		if category in with_papers:
			out.append({"category": category, "skipped": names, "reason": "test already has papers"})
		elif dry_run:
			out.append({"category": category, "would_add": names})
		else:
			out.append({"category": category, **add_to_test_paper(category, names)})
	return out


def error_report(errors) -> bytes:
	from openpyxl import Workbook

	wb = Workbook()
	ws = wb.active
	ws.title = "Errors"
	ws.append(["Row", "Column", "Problem"])
	for e in errors:
		ws.append([e.get("row"), e.get("column"), e.get("message")])
	buf = io.BytesIO()
	wb.save(buf)
	return buf.getvalue()
