"""Excel import of GK questions: template, validation with row numbers, preview, all-or-nothing commit.

Flow
----
1. ``template()`` builds the .xlsx to fill in (headers + one example row + an instructions sheet).
2. ``preview(file)`` stores the upload privately, validates every row and returns the parsed
   rows and every error with its Excel row number. Nothing is created.
3. ``commit(token)`` validates the stored file again and imports **only if there are no errors**,
   in one transaction, so a bad file never leaves half its questions behind. The stored file is
   deleted afterwards. Only the person who uploaded it may import it.
"""

import io

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from bb_performance_manager import permissions
from bb_performance_manager.constants import GK_QUESTION, Exam

COLUMNS = (
	("question", "Question", True),
	("question_type", "Question Type", False),
	("category", "Category", True),
	("difficulty", "Difficulty", False),
	("option_a", "Option A", True),
	("option_b", "Option B", True),
	("option_c", "Option C", True),
	("option_d", "Option D", True),
	("correct_answer", "Correct Answer", True),
	("explanation", "Explanation", False),
	("marks", "Marks", False),
	("time_limit_seconds", "Time Limit (seconds)", False),
	("is_active", "Active", False),
)
HEADERS = [label for _f, label, _r in COLUMNS]
MAX_ROWS = 2000
MAX_BYTES = 5 * 1024 * 1024
FOLDER_TAG = "epms-question-import"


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
			"Which is the largest planet in our solar system?",
			"Single Choice",
			example_category,
			"Easy",
			"Earth",
			"Jupiter",
			"Saturn",
			"Mars",
			"B",
			"Jupiter is more than twice as massive as all other planets combined.",
			1,
			60,
			"Yes",
		]
	)
	for i, width in enumerate((60, 14, 22, 11, 24, 24, 24, 24, 15, 50, 8, 18, 8), start=1):
		ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = width
	help_ws = wb.create_sheet("How to fill")
	for line in (
		("Column", "Rules"),
		("Question", "Required. The same question cannot appear twice (in the file or the bank)."),
		("Question Type", "Single Choice (leave empty for Single Choice)."),
		("Category", "Required. Must match an existing GK Question Category exactly."),
		("Difficulty", "Easy, Medium or Hard (empty = Medium)."),
		("Option A-D", "All four required, each different."),
		("Correct Answer", "A, B, C or D."),
		("Explanation", "Optional. Shown with results when answer review is on."),
		("Marks", "Number above 0 (empty = 1)."),
		("Time Limit (seconds)", "0 or empty uses the paper's or the default time per question."),
		("Active", "Yes or No (empty = Yes)."),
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
	for field, label, _required in COLUMNS:
		if label.lower() in header:
			index[field] = header.index(label.lower())
		else:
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


def _validate(parsed) -> tuple[list[dict], list[dict]]:
	from bb_performance_manager.services.exams import question_key

	categories = set(frappe.get_all("GK Question Category", pluck="name"))
	clean, errors = [], []
	seen = {}
	for excel_row, rec in parsed:
		row_errors = []

		def err(column, message, excel_row=excel_row, row_errors=row_errors):
			row_errors.append({"row": excel_row, "column": column, "message": message})

		q = {f: cstr(rec.get(f)).strip() for f, _l, _r in COLUMNS}
		for field, label, required in COLUMNS:
			if required and not q[field]:
				err(label, _("Required."))
		q["question_type"] = q["question_type"] or "Single Choice"
		if q["question_type"] not in Exam.QUESTION_TYPES:
			err("Question Type", _("Only Single Choice is supported."))
		if q["category"] and q["category"] not in categories:
			err(
				"Category",
				_("No category named '{0}'. Create it first or fix the spelling.").format(q["category"]),
			)
		q["difficulty"] = (q["difficulty"] or "Medium").title()
		if q["difficulty"] not in Exam.DIFFICULTIES:
			err("Difficulty", _("Use Easy, Medium or Hard."))
		answer = q["correct_answer"].upper().replace("OPTION", "").strip()
		if q["correct_answer"] and answer not in Exam.OPTIONS:
			err("Correct Answer", _("Use A, B, C or D."))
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
		active = q["is_active"].lower()
		if active not in ("", "yes", "no", "1", "0", "true", "false"):
			err("Active", _("Use Yes or No."))
		q["is_active"] = 0 if active in ("no", "0", "false") else 1

		if q["question"]:
			key = question_key(q["question"])
			if key in seen:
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


def _summary(clean, errors) -> dict:
	bad_rows = {e["row"] for e in errors}
	return {
		"rows": clean,
		"errors": errors,
		"total": len(clean),
		"valid": len([q for q in clean if q["row"] not in bad_rows]),
		"invalid": len(bad_rows),
		"can_import": bool(clean) and not errors,
	}


# ---------------------------------------------------------------------------- preview / commit
def preview(filename: str, content: bytes) -> dict:
	permissions.require_management()
	if not (filename or "").lower().endswith(".xlsx"):
		frappe.throw(_("Upload the .xlsx template."))
	if len(content or b"") > MAX_BYTES:
		frappe.throw(_("The file is larger than 5 MB."))
	clean, errors = _validate(_read(content))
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
	out = _summary(clean, errors)
	out["token"] = f.name
	return out


def _stored(token: str):
	ctx = permissions.require_management()
	f = frappe.db.get_value("File", token, ["name", "owner", "file_name"], as_dict=True) if token else None
	if not f or not (f.file_name or "").startswith(FOLDER_TAG) or f.owner != ctx.user:
		frappe.throw(_("Upload the file again: this import is no longer available."), frappe.PermissionError)
	return frappe.get_doc("File", f.name)


def commit(token: str) -> dict:
	f = _stored(token)
	clean, errors = _validate(_read(f.get_content()))
	if errors or not clean:
		out = _summary(clean, errors)
		out["imported"] = 0
		out["message"] = _("Nothing was imported. Fix the {0} rows with errors and upload again.").format(
			out["invalid"]
		)
		return out
	created = []
	for q in clean:
		doc = frappe.get_doc({"doctype": GK_QUESTION, **{k: v for k, v in q.items() if k != "row"}})
		doc.insert()
		created.append(doc.name)
	frappe.delete_doc("File", f.name, ignore_permissions=True)
	return {"imported": len(created), "questions": created, "errors": [], "can_import": False}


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
