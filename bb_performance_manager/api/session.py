"""Boot data for the /performance app: who the user is and what they may do."""

import frappe

from bb_performance_manager import permissions
from bb_performance_manager.services import notify, referrals
from bb_performance_manager.utils import get_settings


@frappe.whitelist(methods=["GET"])
def get_boot() -> dict:
	ctx = permissions.require_login()
	emp = ctx.employee
	settings = get_settings()
	return {
		"user": ctx.user,
		"full_name": frappe.utils.get_fullname(ctx.user),
		"has_access": bool(emp) or ctx.is_management,
		"employee": (
			{
				"name": emp.name,
				"employee_name": emp.employee_name,
				"image": emp.image,
				"department": emp.department,
				"designation": emp.designation,
			}
			if emp
			else None
		),
		"roles": {
			"employee": bool(emp),
			"manager": ctx.is_manager,
			"senior_manager": ctx.is_senior,
			"md": ctx.is_md,
			"management": ctx.is_management,
			"level": permissions.management_level(ctx),
			"referral_reviewer": referrals.is_reviewer(),
		},
		"features": {
			"monthly_kpi": bool(settings.enable_monthly_kpi),
			"star_performer": bool(settings.enable_star_performer),
			"allow_points_override": bool(settings.allow_points_override),
		},
		"unread_notifications": notify.unread_count(),
	}
