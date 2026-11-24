"""Role names, statuses and other values shared by the backend.

Management roles are the BB Help Desk roles (client decision, 2026-11-14), so one role assignment
gives a manager access to both apps. Change them here only: everything else imports these names.
An "employee" is any user linked to an Active Employee record; there is no separate employee role.
"""

ROLE_MANAGER = "Helpdesk Manager"
ROLE_SENIOR_MANAGER = "Helpdesk Senior Manager"
ROLE_MD = "Helpdesk MD"

MANAGEMENT_ROLES = (ROLE_MANAGER, ROLE_SENIOR_MANAGER, ROLE_MD)
# Desk administrators who may always configure the app.
ADMIN_ROLES = ("System Manager",)

SETTINGS = "Performance Management Settings"
EMPLOYEE_MISTAKE = "Employee Mistake"
MISTAKE_MASTER = "Mistake Master"
MISTAKE_CATEGORY = "Mistake Category"

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class Ack:
	"""Employee acknowledgement of a mistake."""

	PENDING = "Pending"
	AGREED = "Agreed"
	DISPUTED = "Disputed"
	AUTO = "Auto-Acknowledged"

	ALL = (PENDING, AGREED, DISPUTED, AUTO)


# Acknowledgement moves an employee (or the scheduler, for Auto-Acknowledged) may make.
# A dispute never changes back; it is closed by a Resolution.
ACK_TRANSITIONS = {
	Ack.PENDING: frozenset({Ack.AGREED, Ack.DISPUTED, Ack.AUTO}),
	Ack.AGREED: frozenset(),
	Ack.AUTO: frozenset(),
	Ack.DISPUTED: frozenset(),
}


class Resolution:
	"""Management decision on a disputed mistake."""

	UPHELD = "Upheld"
	REDUCED = "Points Reduced"
	WITHDRAWN = "Withdrawn"

	ALL = (UPHELD, REDUCED, WITHDRAWN)


class RecordStatus:
	ACTIVE = "Active"
	CANCELLED = "Cancelled"


class Source:
	MANUAL = "Manual"
	WORKLIST = "Worklist"
	ATTENDANCE = "Attendance"

	ALL = (MANUAL, WORKLIST, ATTENDANCE)
	AUTOMATIC = (WORKLIST, ATTENDANCE)


# Categories created on install. Admins may rename, disable or add more; setup never overwrites them.
DEFAULT_CATEGORIES = (
	("Discipline", "Conduct, punctuality of duties and following instructions."),
	(
		"Office Fit Culture",
		"Dress code, workspace upkeep and behaviour with colleagues, students and parents.",
	),
	("Critical Mistakes", "Errors that affect students, parents or academy records."),
	(
		"Worklist Mistakes",
		"Assigned responsibilities not completed on time. Created automatically for missed worklists.",
	),
	(
		"Attendance Mistakes",
		"Attendance rule breaches. Created automatically from HRMS attendance when enabled.",
	),
	("Dangerous Mistakes", "Safety risks to students or staff."),
)
WORKLIST_CATEGORY = "Worklist Mistakes"
ATTENDANCE_CATEGORY = "Attendance Mistakes"


EMPLOYEE_MEETING = "Employee Meeting"


class Meeting:
	"""Escalation meeting levels and statuses."""

	MANAGER = "Manager"
	SENIOR = "Senior Manager"
	MD = "Managing Director"
	# (level number, label, settings threshold field) in escalation order
	LEVELS = (
		(1, MANAGER, "manager_threshold"),
		(2, SENIOR, "senior_manager_threshold"),
		(3, MD, "md_threshold"),
	)

	PENDING = "Pending"
	SCHEDULED = "Scheduled"
	COMPLETED = "Completed"
	NOT_AVAILABLE = "Employee Not Available"
	FOLLOW_UP = "Follow-up Required"
	NOT_REQUIRED = "Not Required"

	OPEN = (PENDING, SCHEDULED, NOT_AVAILABLE, FOLLOW_UP)
	# statuses management may set by hand (Not Required is set only by the system)
	SETTABLE = (SCHEDULED, COMPLETED, NOT_AVAILABLE, FOLLOW_UP, PENDING)
	# a meeting that has not happened yet may be closed when the count drops below its threshold
	CLOSABLE = (PENDING, SCHEDULED, NOT_AVAILABLE)


MEETING_TRANSITIONS = {
	Meeting.PENDING: frozenset(
		{Meeting.SCHEDULED, Meeting.COMPLETED, Meeting.NOT_AVAILABLE, Meeting.FOLLOW_UP}
	),
	Meeting.SCHEDULED: frozenset(
		{Meeting.SCHEDULED, Meeting.COMPLETED, Meeting.NOT_AVAILABLE, Meeting.FOLLOW_UP, Meeting.PENDING}
	),
	Meeting.NOT_AVAILABLE: frozenset({Meeting.SCHEDULED, Meeting.COMPLETED, Meeting.FOLLOW_UP}),
	Meeting.FOLLOW_UP: frozenset({Meeting.SCHEDULED, Meeting.COMPLETED}),
	# a held meeting may still need a follow-up, until it has been verified
	Meeting.COMPLETED: frozenset({Meeting.FOLLOW_UP}),
	Meeting.NOT_REQUIRED: frozenset(),
}


WORKLIST_MASTER = "Worklist Master"
WORKLIST_ENTRY = "Employee Worklist Entry"
DEFAULT_WORKLIST_MISTAKE = "Missed worklist"


class Worklist:
	DAILY = "Daily"
	WEEKLY = "Weekly"
	MONTHLY = "Monthly"
	FREQUENCIES = (DAILY, WEEKLY, MONTHLY)

	# entry status
	PENDING = "Pending"  # not submitted yet (or sent back for rework)
	SUBMITTED = "Submitted"  # submitted on time, waiting for verification
	COMPLETED = "Completed"  # done: verified, or submitted when no verification is needed
	MISSED = "Missed"  # deadline passed without an accepted submission
	EXCUSED = "Excused"  # deadline passed on a day of approved leave

	# verification status
	PENDING_VERIFICATION = "Pending Verification"
	VERIFIED = "Verified"
	REJECTED = "Rejected"
	REWORK = "Rework Required"
	DECISIONS = (VERIFIED, REJECTED, REWORK)
	SENT_BACK = (REJECTED, REWORK)


class AttendanceRule:
	ABSENT = "Absent"
	LATE = "Late Arrival"
	EARLY = "Early Departure"
	MISSING = "Missing Attendance"
	HALF_DAY = "Half Day"
	ALL = (ABSENT, LATE, EARLY, MISSING, HALF_DAY)


# Mistake types created on install for the attendance rules (category Attendance Mistakes,
# source Attendance, 1 point). Every rule starts disabled.
DEFAULT_ATTENDANCE_MISTAKES = {
	AttendanceRule.ABSENT: "Absent without leave",
	AttendanceRule.LATE: "Late arrival",
	AttendanceRule.EARLY: "Early departure",
	AttendanceRule.MISSING: "Attendance not marked",
	AttendanceRule.HALF_DAY: "Half day",
}


GK_QUESTION = "GK Question"
GK_PAPER = "GK Question Paper"
GK_ALLOCATION = "GK Test Allocation"


class Exam:
	SCHEDULED = "Scheduled"
	IN_PROGRESS = "In Progress"
	SUBMITTED = "Submitted"
	MISSED = "Missed"
	CANCELLED = "Cancelled"

	OPTIONS = ("A", "B", "C", "D")
	QUESTION_TYPES = ("Single Choice",)
	DIFFICULTIES = ("Easy", "Medium", "Hard")

	# submit reasons
	BY_EMPLOYEE = "Submitted by the employee"
	TIME_UP = "Time ran out"

	# Settings > "Employees see their result"
	RESULT_NOW = "Right after submitting"
	RESULT_AFTER_WINDOW = "After the test window closes"
	RESULT_HIDDEN = "Not shown"

	# answers arriving this many seconds after a limit are still accepted (network delay)
	GRACE_SECONDS = 3


STAFF_REFERRAL = "Staff Referral"
# Settings > "Who reviews referrals" starts with these (HR roles come from HRMS).
DEFAULT_REFERRAL_REVIEWER_ROLES = (ROLE_SENIOR_MANAGER, ROLE_MD, "HR Manager", "HR User")


class Referral:
	SUBMITTED = "Submitted"
	UNDER_REVIEW = "Under Review"
	CONTACTED = "Contacted"
	SHORTLISTED = "Shortlisted"
	REJECTED = "Rejected"
	HIRED = "Hired"

	ALL = (SUBMITTED, UNDER_REVIEW, CONTACTED, SHORTLISTED, REJECTED, HIRED)
	OPEN = (SUBMITTED, UNDER_REVIEW, CONTACTED, SHORTLISTED)
	# Hired is final; a rejected candidate may be looked at again
	FINAL = (HIRED,)
