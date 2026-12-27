"""Boot data for the /performance app: who the user is and what they may do."""

import hashlib
import io

import frappe
from frappe import _
from werkzeug.wrappers import Response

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


PHOTO_SIZE = 240  # px, square: sharp on a phone for the largest photo shown (68px)


@frappe.whitelist(methods=["GET"])
def photo(src: str):
	"""A staff photo, for any active employee or manager.

	Photos on Employee records are private files, which Frappe shows only to people who may open
	that whole record. This sends the photo alone, and only if ``src`` is an employee's photo:
	any other private file is refused.
	"""
	ctx = permissions.require_login()
	if not (ctx.employee or ctx.is_management):
		frappe.throw(_("Your login is not linked to an active employee record."), frappe.PermissionError)
	if not src.startswith("/private/files/") or not frappe.db.exists("Employee", {"image": src}):
		raise frappe.DoesNotExistError

	key = f"bb_performance_manager:photo:{PHOTO_SIZE}:{hashlib.md5(src.encode()).hexdigest()}"
	data = frappe.cache.get_value(key)
	if not data:
		data = _thumbnail(src)
		frappe.cache.set_value(key, data, expires_in_sec=7 * 24 * 3600)
	return Response(data, mimetype="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


def _thumbnail(src: str) -> bytes:
	"""A small square JPEG, upright, keeping the upper part where the face is."""
	from PIL import Image, ImageOps

	name = frappe.db.get_value("File", {"file_url": src}, "name")
	if not name:
		raise frappe.DoesNotExistError
	try:
		image = ImageOps.exif_transpose(Image.open(io.BytesIO(frappe.get_doc("File", name).get_content())))
		image = ImageOps.fit(image.convert("RGB"), (PHOTO_SIZE, PHOTO_SIZE), Image.LANCZOS, centering=(0.5, 0.1))
	except Exception:
		raise frappe.DoesNotExistError  # missing or unreadable: the app shows initials instead
	out = io.BytesIO()
	image.save(out, "JPEG", quality=85, optimize=True)
	return out.getvalue()
