import frappe


def execute():
	"""Copy the full Mistake Master name onto existing Employee Mistakes (new ones get it via fetch_from)."""
	frappe.db.sql(
		"""update `tabEmployee Mistake` em
		join `tabMistake Master` mm on mm.name = em.mistake
		set em.mistake_title = mm.mistake_name
		where ifnull(em.mistake_title, '') = ''"""
	)
