import frappe


def execute():
	"""Worklists are assigned by designation now; drop the old per-employee child table."""
	frappe.delete_doc_if_exists("DocType", "Worklist Master Employee", force=True)
	frappe.db.sql_ddl("drop table if exists `tabWorklist Master Employee`")
