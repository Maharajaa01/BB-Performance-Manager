// Copyright (c) 2026, Maharajan and contributors
// For license information, please see license.txt

frappe.ui.form.on("Worklist Master", {
	onload(frm) {
		// new worklists take "Needs verification" from Performance Management Settings
		if (frm.is_new()) {
			frappe.db
				.get_single_value("Performance Management Settings", "worklist_verification_default")
				.then((value) => frm.set_value("verification_required", value ? 1 : 0));
		}
		frm.set_query("mistake", () => ({ filters: { source_type: "Worklist", is_active: 1 } }));
	},
});
