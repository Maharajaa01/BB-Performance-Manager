/** One function per endpoint the app calls. Every check that matters happens on the server. */
import { call, upload } from "./client"
import type {
	Boot,
	EmployeeDashboard,
	EmployeeHistory,
	ExamListRow,
	ExamQuestion,
	ExamResult,
	ExamState,
	ImportPreview,
	Leaderboard,
	ManagementDashboard,
	Meeting,
	Mistake,
	MistakeOptions,
	Notice,
	Page,
	Referral,
	TestName,
	TimeUp,
	WinnerGroup,
	WorklistEntry,
} from "./types"

const POST = { method: "POST" as const }

export const getBoot = () => call<Boot>("session.get_boot")

// dashboards
export const employeeDashboard = () => call<EmployeeDashboard>("dashboard.employee")
export const managementDashboard = () => call<ManagementDashboard>("dashboard.management")

// rankings
export const leaderboard = (args: Record<string, unknown>) => call<Leaderboard>("ranking.leaderboard", args)
export const winners = (period_type: string, year?: number) => call<{ rows: WinnerGroup[] }>("ranking.winners", { period_type, year })
export const employeeHistory = (employee?: string) => call<EmployeeHistory>("ranking.employee_history", { employee })
export const rankingYears = () => call<number[]>("ranking.years")

// mistakes
export const mistakeOptions = () => call<MistakeOptions>("mistakes.options")
/** Records a mistake with its photo proof (optional), explanation audio and acknowledgement audio (both required), in one multipart request. */
export const recordMistake = (
	args: Record<string, string>,
	photo: File | null,
	explanationAudio: File,
	ackAudio: File,
	onProgress?: (f: number) => void,
) =>
	upload<Mistake>(
		"mistakes.record",
		photo,
		photo?.name ?? "",
		{
			...args,
			explanation_audio: { file: explanationAudio, name: explanationAudio.name },
			ack_audio: { file: ackAudio, name: ackAudio.name },
		},
		onProgress,
	)
/** ``kind``: "proof" (photo proof), "explanation" (audio explaining the mistake) or "acknowledgement" (audio of the staff member accepting the mistake). */
export const uploadMistakeProof = (
	name: string,
	file: Blob,
	fileName: string,
	kind: "proof" | "explanation" | "acknowledgement",
	onProgress?: (f: number) => void,
) =>
	upload<Mistake>("mistakes.upload_proof", file, fileName, { name, kind }, onProgress)
export const getMistake = (name: string) => call<Mistake>("mistakes.get", { name })
export const myMistakes = (args: Record<string, unknown>) => call<Page<Mistake> & { pending: number }>("mistakes.mine", args)
export const teamMistakes = (args: Record<string, unknown>) => call<Page<Mistake>>("mistakes.team", args)
export const disputes = (args: Record<string, unknown>) => call<Page<Mistake>>("mistakes.disputes", args)
export const acknowledgeMistake = (name: string, comments?: string) => call<Mistake>("mistakes.acknowledge", { name, comments }, POST)
export const disputeMistake = (name: string, reason: string, comments?: string) =>
	call<Mistake>("mistakes.dispute", { name, reason, comments }, POST)
export const resolveMistake = (name: string, resolution: string, remarks: string, points?: number) =>
	call<Mistake>("mistakes.resolve", { name, resolution, remarks, points }, POST)
export const cancelMistake = (name: string, reason: string) => call<Mistake>("mistakes.cancel", { name, reason }, POST)

// meetings
export const teamMeetings = (args: Record<string, unknown>) =>
	call<Page<Meeting> & { counts: { pending: number; overdue: number; unverified: number } }>("meetings.team", args)
export const myMeetings = () => call<{ rows: Meeting[] }>("meetings.mine")
export const getMeeting = (name: string) => call<Meeting>("meetings.get", { name })
export const updateMeeting = (args: Record<string, unknown>) => call<Meeting>("meetings.update", args, POST)
export const acknowledgeMeeting = (name: string, commitment: string, comments?: string) =>
	call<Meeting>("meetings.acknowledge", { name, commitment, comments }, POST)
export const verifyMeeting = (name: string, verified: boolean, remarks?: string) =>
	call<Meeting>("meetings.verify", { name, verified: verified ? 1 : 0, remarks }, POST)

// worklists
export const myWorklists = (view: string, start = 0) =>
	call<Page<WorklistEntry> & { counts: Record<string, number> }>("worklists.mine", { view, start })
export const getWorklist = (name: string) => call<WorklistEntry>("worklists.get", { name })
export const submitWorklist = (name: string, remarks?: string, attachment?: string) =>
	call<WorklistEntry>("worklists.submit", { name, remarks, attachment }, POST)
export const uploadEvidence = (name: string, file: Blob, fileName: string, onProgress?: (f: number) => void) =>
	upload<{ file_url: string; file_name: string }>("worklists.upload_evidence", file, fileName, { name }, onProgress)
export const verifyQueue = (args: Record<string, unknown>) => call<Page<WorklistEntry>>("worklists.verify_queue", args)
export const verifyWorklist = (name: string, decision: string, remarks?: string) =>
	call<WorklistEntry>("worklists.verify", { name, decision, remarks }, POST)

// exams
export const myTests = () =>
	call<{ available: ExamListRow[]; upcoming: ExamListRow[]; history: ExamListRow[]; server_now: string }>("exams.my_tests")
export const startTest = (name: string) => call<ExamState | TimeUp>("exams.start", { name }, POST)
export const testState = (name: string) => call<ExamState | TimeUp>("exams.state", { name })
export const openQuestion = (name: string, seq: number) =>
	call<{ question: ExamQuestion; state: ExamState } | TimeUp>("exams.open_question", { name, seq }, POST)
export const answerQuestion = (name: string, seq: number, option: string | null) =>
	call<{ saved: true; seq: number; selected_option: string | null } | TimeUp>("exams.answer", { name, seq, option: option ?? "" }, POST)
export const submitTest = (name: string) => call<ExamResult>("exams.submit", { name }, POST)
export const testResult = (name: string) => call<ExamResult>("exams.result", { name })
export const papers = () =>
	call<{ name: string; category: string | null; total_questions: number; total_marks: number; default_duration_minutes: number | null }[]>(
		"exams.papers",
	)
export const allocateTest = (args: Record<string, unknown>) =>
	call<{
		batch: string
		created: string[]
		skipped: { employee: string; reason: string }[]
		names: Record<string, string>
		window_start: string
		window_end: string
		open_24_hours: 0 | 1
	}>(
		"exams.allocate",
		args,
		POST,
	)
export const allocations = (args: Record<string, unknown>) => call<Page<ExamListRow>>("exams.allocations", args)
export const scheduleRetest = (args: Record<string, unknown>) =>
	call<{ name: string; status: string; attempt_no: number; retest_of: string }>("exams.retest", args, POST)
export const testNames = () => call<TestName[]>("exams.test_names")
export const createTestName = (name: string, description = "") =>
	call<{ name: string; created: boolean }>("exams.create_test_name", { name, description }, POST)
export const importPreview = (file: Blob, fileName: string, category = "") =>
	upload<ImportPreview>("exams.import_preview", file, fileName, { category }).promise
export const importRevalidate = (token: string, category = "") =>
	call<ImportPreview>("exams.import_revalidate", { token, category }, POST)
export const importCommit = (token: string, category = "") => call<ImportPreview>("exams.import_commit", { token, category }, POST)
export const TEMPLATE_URL = "/api/method/bb_performance_manager.api.exams.template"

// referrals
export const submitReferral = (args: Record<string, unknown>) => call<Referral>("referrals.submit", args, POST)
export const uploadResume = (name: string, file: Blob, fileName: string) =>
	upload<{ file_url: string }>("referrals.upload_resume", file, fileName, { name }).promise
export const myReferrals = () => call<Page<Referral> & { counts: Record<string, number> }>("referrals.mine")
export const getReferral = (name: string) => call<Referral>("referrals.get", { name })
export const reviewReferrals = (args: Record<string, unknown>) =>
	call<Page<Referral> & { counts: Record<string, number> }>("referrals.review_list", args)
export const updateReferral = (args: Record<string, unknown>) => call<Referral>("referrals.update_status", args, POST)

// notifications
export const inbox = () => call<{ rows: Notice[]; unread: number }>("notifications.inbox")
export const markRead = (name?: string) => call<{ unread: number }>("notifications.mark_read", { name }, POST)
