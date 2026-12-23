/** Shapes of the bb_performance_manager.api.* responses the app uses. */

export interface Boot {
	user: string
	full_name: string
	has_access: boolean
	employee: { name: string; employee_name: string; image: string | null; department: string | null; designation: string | null } | null
	roles: { employee: boolean; manager: boolean; senior_manager: boolean; md: boolean; management: boolean; level: number; referral_reviewer: boolean }
	features: { monthly_kpi: boolean; star_performer: boolean; allow_points_override: boolean }
	unread_notifications: number
}

export interface PeriodInfo {
	period_type: "Monthly" | "Weekly"
	start: string
	end: string
	label: string
	key: string
}

export interface Person {
	employee: string
	employee_name: string
	image: string | null
	department?: string | null
	designation?: string | null
}

export interface Standing extends Person {
	/** mistake points plus GK test points */
	points: number
	mistakes: number
	/** part of points from wrong GK answers (first attempts only) */
	exam_points?: number
	rank: number | null
	ranked: boolean
	is_winner: boolean
	wins: number
	/** academy-wide rank, present when the board is filtered to one designation */
	overall_rank?: number | null
}

export type RankStatus = "Live" | "Provisional" | "Final" | "Not ranked"

export interface Leaderboard {
	period: PeriodInfo
	previous: PeriodInfo
	next: PeriodInfo | null
	status: RankStatus
	final_after: string | null
	rankings_start: string | null
	rule: string
	podium: Standing[]
	winners_count: number
	summary: { ranked: number; listed: number; mistakes: number; points: number; clean: number }
	me: Standing | null
	full_access: boolean
	rows: Standing[]
	total: number
	departments: string[]
	/** designations that can be chosen for this period */
	designations: string[]
	/** the designation the podium and ranks are for; null = whole academy */
	designation: string | null
}

export interface WinnerGroup {
	period: PeriodInfo
	winners: (Person & { points: number; mistakes: number })[]
}

export interface HistoryRow {
	period: PeriodInfo
	rank: number | null
	ranked: boolean
	is_winner: boolean
	points: number
	mistakes: number
	of: number
}

export interface EmployeeHistory {
	employee: Person & { name: string }
	own: boolean
	kpi: HistoryBlock | null
	star: HistoryBlock | null
}

export interface HistoryBlock {
	wins: number
	periods_won: PeriodInfo[]
	history: HistoryRow[]
	current: { period: PeriodInfo; status: RankStatus; rank: number | null; of: number; points: number; mistakes: number }
	/** The mistakes counted in the current period, newest first. */
	mistake_list: Mistake[]
	/** The same mistakes grouped by type, most points first. */
	mistake_types: MistakeTypeTotal[]
}

/** One mistake type in an employee's current period: how often and how many points. */
export interface MistakeTypeTotal {
	mistake: string
	category: string
	source_type: Mistake["source_type"]
	count: number
	points: number
}

export type AckStatus = "Pending" | "Agreed" | "Disputed" | "Auto-Acknowledged"

export interface Mistake {
	name: string
	employee: string
	employee_name: string
	employee_image: string | null
	department: string | null
	designation: string | null
	mistake: string
	category: string
	points: number
	default_points: number
	points_overridden: number
	mistake_title: string | null
	mistake_date: string
	mistake_time: string | null
	description: string | null
	identified_by: string | null
	identified_by_name: string | null
	proof_photo: string | null
	explanation_audio: string | null
	acknowledgement_audio: string | null
	recorded_by: string
	recorded_by_name?: string
	recorded_on: string
	acknowledgement_status: AckStatus
	acknowledgement_deadline: string
	acknowledged_on: string | null
	employee_comments: string | null
	dispute_reason: string | null
	disputed_on: string | null
	resolution_status: "" | "Upheld" | "Points Reduced" | "Withdrawn" | null
	resolved_on: string | null
	resolution_remarks: string | null
	points_before_resolution: number | null
	record_status: "Active" | "Cancelled"
	cancel_reason: string | null
	source_type: "Manual" | "Worklist" | "Attendance"
	override_reason?: string | null
	can_respond?: boolean
	can_resolve?: boolean
	can_cancel?: boolean
	can_add_proof?: boolean
}

export interface MistakeOptions {
	categories: { name: string; description: string | null }[]
	mistakes: { name: string; mistake_name: string | null; category: string; default_points: number; description: string | null }[]
	employees: { name: string; employee_name: string; image: string | null; department: string | null; designation: string | null }[]
	identifiers: { name: string; employee_name: string; image: string | null; department: string | null; designation: string | null }[]
	allow_points_override: boolean
}

export interface Page<T> {
	rows: T[]
	total: number
}

export interface Meeting {
	name: string
	employee: string
	employee_name: string
	employee_image: string | null
	department: string | null
	escalation_level: "Manager" | "Senior Manager" | "Managing Director"
	level: number
	threshold: number
	mistake_count: number
	total_points: number
	window_type: string
	window_start: string
	window_end: string | null
	required_by: string
	status: string
	scheduled_on: string | null
	meeting_date: string | null
	remarks?: string | null
	employee_acknowledged: number
	employee_commitment?: string | null
	verification_status: "" | "Verified" | "Not Verified" | null
	verification_remarks?: string | null
	closed_reason?: string | null
	overdue: boolean
	can_update?: boolean
	can_acknowledge?: boolean
	can_verify?: boolean
	needs_acknowledgement?: boolean
	next_statuses?: string[]
	mistakes?: { name: string; mistake: string; mistake_title: string | null; category: string; points: number; mistake_date: string }[]
}

export interface WorklistEntry {
	name: string
	worklist: string
	description: string | null
	frequency: "Daily" | "Weekly" | "Monthly"
	employee: string
	employee_name: string
	employee_image: string | null
	department: string | null
	period_start: string
	period_end: string
	due_on: string
	deadline: string
	status: "Pending" | "Submitted" | "Completed" | "Missed" | "Excused"
	verification_status: string | null
	remarks: string | null
	attachment: string | null
	submitted_on: string | null
	submit_count: number
	resubmit_by: string | null
	verification_required: number
	evidence_required: number
	verified_on: string | null
	verification_remarks: string | null
	mistake: string | null
	excused_reason: string | null
	can_submit: boolean
	sent_back: boolean
	can_verify?: boolean
}

export interface ExamListRow {
	name: string
	paper: string
	employee: string
	employee_name: string
	employee_image?: string | null
	department?: string | null
	status: "Scheduled" | "In Progress" | "Submitted" | "Missed" | "Cancelled"
	window_start: string
	window_end: string
	duration_minutes: number
	total_questions: number
	total_marks: number
	passing_marks: number
	submitted_on: string | null
	result_visible?: boolean
	can_start?: boolean
	marks_obtained?: number
	percentage?: number
	result?: "Pass" | "Fail"
	/** 1 for the first test; a retest counts up from the test it repeats */
	attempt_no: number
	retest_of: string | null
	/** failed and no retest scheduled yet */
	retest_due?: 0 | 1
	retest?: string | null
	/** status of the scheduled retest (Pass / Fail once submitted) */
	retest_status?: string
	retest_window_start?: string
}

export interface ExamState {
	name: string
	paper: string
	status: string
	deadline: string
	server_now: string
	seconds_left: number
	total_questions: number
	total_marks: number
	questions: { seq: number; marks: number; time_limit_seconds: number; opened: boolean; seconds_left: number | null; locked: boolean; selected_option: string | null }[]
}

export interface ExamQuestion {
	seq: number
	question: string
	options: Record<"A" | "B" | "C" | "D", string>
	marks: number
	time_limit_seconds: number
	seconds_left: number | null
	locked: boolean
	selected_option: string | null
}

export interface TimeUp {
	time_up: true
	status: string
	result: ExamResult
}

export interface ExamResult {
	name: string
	paper: string
	employee_name: string
	status: string
	submitted_on: string | null
	submit_reason: string | null
	visible: boolean
	message?: string
	/** only while the test is Scheduled / In Progress */
	window_start?: string
	window_end?: string
	/** still Scheduled but its window has closed (about to be Missed) */
	window_closed?: boolean
	/** the viewer's own test is open now: the page sends them to take it */
	can_start?: boolean
	attempt_no: number
	retest_of: string | null
	/** false for a retest: its marks and wrong answers do not count in Team Performance */
	counts_in_ranking: boolean
	penalty_points?: number
	retest_due?: boolean
	can_schedule_retest?: boolean
	retest?: { name: string; status: string; window_start: string; window_end: string } | null
	total_questions?: number
	attempted?: number
	correct?: number
	incorrect?: number
	unanswered?: number
	total_marks?: number
	marks_obtained?: number
	percentage?: number
	passing_marks?: number
	result?: "Pass" | "Fail"
	review?: {
		seq: number
		question: string
		options: Record<"A" | "B" | "C" | "D", string>
		selected_option: string | null
		correct_option: string
		is_correct: boolean
		marks: number
		marks_awarded: number
		explanation: string | null
	}[]
}

export interface ImportPreview {
	rows: Record<string, string | number>[]
	errors: { row: number; column: string; message: string }[]
	total: number
	valid: number
	invalid: number
	can_import: boolean
	token?: string
	imported?: number
	/** Question papers the imported questions were added to (named after the test name). */
	papers?: { name: string; created: boolean; added: number }[]
	message?: string
	/** The test name chosen on the page; every row goes into it. */
	category?: string | null
	/** Test names the file uses that do not exist yet. */
	missing_test_names?: string[]
}

export interface TestName {
	name: string
	questions: number
}

export interface Referral {
	name: string
	candidate_name: string
	mobile_number: string
	email: string | null
	position: string
	qualification: string | null
	experience: string | null
	remarks: string | null
	resume: string | null
	referral_date: string
	status: "Submitted" | "Under Review" | "Contacted" | "Shortlisted" | "Rejected" | "Hired"
	status_note: string | null
	status_updated_on: string | null
	referred_by?: string
	referred_by_name?: string
	internal_notes?: string | null
	can_attach_resume?: boolean
	can_update?: boolean
}

export interface Notice {
	name: string
	subject: string
	document_type: string
	document_name: string
	read: number
	creation: string
	link: string
}

export interface MiniStanding {
	period: PeriodInfo
	status: RankStatus
	rank: number | null
	of: number
	points: number
	mistakes: number
	exam_points?: number
	is_winner: boolean
	winners_count: number
	podium: (Person & { points: number; mistakes: number; rank: number })[]
}

export interface EmployeeDashboard {
	employee: { name: string; employee_name: string; image: string | null; department: string | null; designation: string | null }
	kpi: MiniStanding | null
	star: MiniStanding | null
	month: { period: PeriodInfo; mistakes: number; points: number; exam_points: number }
	pending_acknowledgements: { count: number; rows: Pick<Mistake, "name" | "mistake" | "mistake_title" | "category" | "points" | "mistake_date" | "acknowledgement_deadline">[] }
	worklists: { due_today: number; pending: number; sent_back: number; completed_this_month: number }
	/** open and upcoming tests; can_start is decided on the server clock */
	exams: (Pick<
		ExamListRow,
		"name" | "paper" | "status" | "window_start" | "window_end" | "duration_minutes" | "total_questions" | "total_marks" | "attempt_no"
	> & { deadline: string | null; can_start: boolean })[]
	meetings_to_acknowledge: number
	referrals: Record<string, number>
	notifications: { rows: Notice[]; unread: number }
	server_now: string
}

export interface ManagementDashboard {
	month: PeriodInfo
	level: number
	totals: {
		employees: number
		mistakes: number
		points: number
		pending_acknowledgements: number
		open_disputes: number
		pending_meetings: number
		overdue_meetings: number
		pending_verification: number
		upcoming_tests: number
		/** failed GK tests still waiting for a retest to be scheduled */
		retest_due: number
	}
	departments: { department: string; mistakes: number; points: number; employees: number }[]
	categories: { category: string; mistakes: number; points: number }[]
	trend: { date: string; mistakes: number }[]
	highest: (Person & { mistakes: number; points: number })[]
	escalations: Pick<Meeting, "name" | "employee" | "employee_name" | "employee_image" | "escalation_level" | "mistake_count" | "required_by" | "status">[]
	kpi: MiniStanding | null
	star: MiniStanding | null
}
