# Copyright (c) 2026, Maharajan and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from bb_performance_manager.constants import MISTAKE_CATEGORY, MISTAKE_MASTER, Source

NAME_LIMIT = 140  # the `name` column is varchar(140); mistake_name itself (Small Text) has no such limit


def _clean(text):
	# collapse newlines/repeated spaces so the name stays a single readable line
	return " ".join((text or "").split())


def short_name(text, current=None):
	"""The text cut to fit the name column, with " (2)", " (3)"... only if a cut name is already taken."""
	text = _clean(text)
	base = text[:NAME_LIMIT].rstrip()
	if len(text) <= NAME_LIMIT:
		return base
	name, n = base, 1
	while frappe.db.exists(MISTAKE_MASTER, name) and name != current:
		n += 1
		suffix = f" ({n})"
		name = f"{base[: NAME_LIMIT - len(suffix)].rstrip()}{suffix}"
	return name


class MistakeMaster(Document):
	def autoname(self):
		# Short names keep the old behaviour (name == mistake_name) so lookups by name keep working;
		# longer ones are cut to fit — the full text lives in mistake_name (title field).
		self.name = short_name(self.mistake_name)

	def validate(self):
		self.mistake_name = _clean(self.mistake_name)
		if frappe.db.exists(MISTAKE_MASTER, {"mistake_name": self.mistake_name, "name": ["!=", self.name]}):
			frappe.throw(_("A mistake named {0} already exists.").format(frappe.bold(self.mistake_name)))
		if self.source_type not in Source.ALL:
			self.source_type = Source.MANUAL
		self.is_auto_generated = 0 if self.source_type == Source.MANUAL else 1
		if flt(self.default_points) < 0:
			frappe.throw(_("Points cannot be negative."))
		if self.is_active and not frappe.db.get_value(MISTAKE_CATEGORY, self.category, "enabled"):
			frappe.throw(
				_("The category {0} is disabled. Enable it first or choose another.").format(self.category)
			)
