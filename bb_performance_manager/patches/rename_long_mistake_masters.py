import frappe

from bb_performance_manager.bb_performance_manager.doctype.mistake_master.mistake_master import short_name
from bb_performance_manager.constants import MISTAKE_MASTER


def execute():
	"""Drop the random hash suffix from long Mistake Master names (links are updated by rename_doc)."""
	for row in frappe.get_all(MISTAKE_MASTER, fields=["name", "mistake_name"]):
		new = short_name(row.mistake_name, current=row.name)
		if new != row.name:
			frappe.rename_doc(MISTAKE_MASTER, row.name, new, force=True, show_alert=False)
