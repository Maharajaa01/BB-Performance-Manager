def execute():
	"""Imported questions used to land only in the bank. Give every test name that has questions but
	no question paper a paper holding them (hand-built papers are left as they are)."""
	from bb_performance_manager.services.question_import import papers_for_unassigned_questions

	papers_for_unassigned_questions()
