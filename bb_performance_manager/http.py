"""Response headers for the BB Performance app.

Mistakes, exam results and referral details must never sit in a shared or browser HTTP cache,
so every EPMS API response and the session-bound /performance page are private + no-store.
The service worker script is revalidated on every load so new builds roll out promptly.
"""

API_PREFIX = "/api/method/bb_performance_manager."
APP = "/performance"


def after_request(response, request):
	path = request.path or ""
	if path.startswith(API_PREFIX) or path == APP or path.startswith(APP + "/"):
		response.headers["Cache-Control"] = "private, no-store, max-age=0"
		response.headers["Pragma"] = "no-cache"
		response.headers["X-Content-Type-Options"] = "nosniff"
	elif path == "/performance_sw.js":
		response.headers["Cache-Control"] = "no-cache, max-age=0"
	return response
