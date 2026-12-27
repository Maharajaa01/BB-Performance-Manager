app_name = "bb_performance_manager"
app_title = "Bb Performance Manager"
app_publisher = "Maharajan"
app_description = "This App Is used For Managing the Staff Performance Tracker "
app_email = "vijaymaharajan38@gmail.com"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "bb_performance_manager",
# 		"logo": "/assets/bb_performance_manager/logo.png",
# 		"title": "Bb Performance Manager",
# 		"route": "/bb_performance_manager",
# 		"has_permission": "bb_performance_manager.api.permission.has_app_permission"
# 	}
# ]

# Installation / migration
# ------------------------
# Live sites: `bench --site <site> execute bb_performance_manager.setup.install.sync`
# syncs only this app (see docs/CODEBASE_ANALYSIS.md, "Conflicts and limitations").

after_install = "bb_performance_manager.setup.install.after_install"
after_migrate = "bb_performance_manager.setup.install.after_migrate"

# Record-level access (bb_performance_manager/permissions.py)
_P = "bb_performance_manager.permissions"
permission_query_conditions = {
	"Employee Mistake": f"{_P}.get_employee_mistake_conditions",
	"Employee Meeting": f"{_P}.get_employee_meeting_conditions",
	"Employee Worklist Entry": f"{_P}.get_worklist_entry_conditions",
	"GK Test Allocation": f"{_P}.get_gk_allocation_conditions",
	"Staff Referral": f"{_P}.get_staff_referral_conditions",
}
has_permission = {
	"Employee Mistake": f"{_P}.has_employee_mistake_permission",
	"Employee Meeting": f"{_P}.has_employee_meeting_permission",
	"Employee Worklist Entry": f"{_P}.has_worklist_entry_permission",
	"GK Test Allocation": f"{_P}.has_gk_allocation_permission",
	"Staff Referral": f"{_P}.has_staff_referral_permission",
}

# Every job runs through services/automation.run and does nothing until
# Performance Management Settings > "Enable scheduled automation" is switched on.
scheduler_events = {
	"cron": {
		"*/15 * * * *": ["bb_performance_manager.services.automation.run"],
	},
}

# The /performance PWA (frontend/ -> public/performance, www/performance.html)
website_route_rules = [
	{"from_route": "/performance/<path:app_path>", "to_route": "performance"},
]
after_request = ["bb_performance_manager.http.after_request"]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/bb_performance_manager/css/bb_performance_manager.css"
# app_include_js = "/assets/bb_performance_manager/js/bb_performance_manager.js"

# include js, css files in header of web template
# web_include_css = "/assets/bb_performance_manager/css/bb_performance_manager.css"
# web_include_js = "/assets/bb_performance_manager/js/bb_performance_manager.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "bb_performance_manager/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "bb_performance_manager/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "bb_performance_manager.utils.jinja_methods",
# 	"filters": "bb_performance_manager.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "bb_performance_manager.install.before_install"
# after_install = "bb_performance_manager.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "bb_performance_manager.uninstall.before_uninstall"
# after_uninstall = "bb_performance_manager.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "bb_performance_manager.utils.before_app_install"
# after_app_install = "bb_performance_manager.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "bb_performance_manager.utils.before_app_uninstall"
# after_app_uninstall = "bb_performance_manager.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "bb_performance_manager.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"bb_performance_manager.tasks.all"
# 	],
# 	"daily": [
# 		"bb_performance_manager.tasks.daily"
# 	],
# 	"hourly": [
# 		"bb_performance_manager.tasks.hourly"
# 	],
# 	"weekly": [
# 		"bb_performance_manager.tasks.weekly"
# 	],
# 	"monthly": [
# 		"bb_performance_manager.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "bb_performance_manager.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "bb_performance_manager.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "bb_performance_manager.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["bb_performance_manager.utils.before_request"]
# after_request = ["bb_performance_manager.utils.after_request"]

# Job Events
# ----------
# before_job = ["bb_performance_manager.utils.before_job"]
# after_job = ["bb_performance_manager.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"bb_performance_manager.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

# Tile on the apps screen
add_to_apps_screen = [
	{
		"name": "bb_performance_manager",
		"logo": "/assets/bb_performance_manager/performance/icons/icon-192.png",
		"title": "Performance",
		"route": "/performance",
		"desk_route": "/desk/performance-manager",
		"has_permission": "bb_performance_manager.permissions.check_app_permission",
		"sequence_id": 0.3,
	}
]
