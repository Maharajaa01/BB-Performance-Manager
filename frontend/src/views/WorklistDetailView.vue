<script setup lang="ts">
import { Paperclip, X } from "lucide-vue-next"
import { ref } from "vue"

import { getWorklist, submitWorklist, uploadEvidence, verifyWorklist } from "@/api/epms"
import AppButton from "@/components/ui/AppButton.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import SheetDialog from "@/components/ui/SheetDialog.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import { date, dateTime, relative } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"
import { useSession } from "@/stores/session"
import { useToast } from "@/stores/toast"

const props = defineProps<{ name: string }>()
const toast = useToast()
const session = useSession()
const { data: w, error, load } = useLoad(() => getWorklist(props.name))

const remarks = ref("")
const file = ref<{ url: string; name: string } | null>(null)
const progress = ref<number | null>(null)
const busy = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const MAX = 5 * 1024 * 1024

async function pickFile(e: Event) {
	const f = (e.target as HTMLInputElement).files?.[0]
	if (!f) return
	if (f.size > MAX) {
		toast.error("The file is larger than 5 MB.")
		return
	}
	progress.value = 0
	try {
		const res = await uploadEvidence(props.name, f, f.name, (p) => (progress.value = p)).promise
		file.value = { url: res.file_url, name: f.name }
	} catch (err) {
		toast.error(err)
	} finally {
		progress.value = null
		if (fileInput.value) fileInput.value.value = ""
	}
}

async function submit() {
	busy.value = true
	try {
		const res = await submitWorklist(props.name, remarks.value, file.value?.url)
		toast.success(res.status === "Completed" ? "Task marked as completed." : "Submitted for management review.")
		await load()
	} catch (e) {
		toast.error(e)
	} finally {
		busy.value = false
	}
}

const sheet = ref("")
const verifyRemarks = ref("")
async function decide(decision: string) {
	busy.value = true
	try {
		await verifyWorklist(props.name, decision, verifyRemarks.value)
		toast.success(decision === "Verified" ? "Worklist verified." : "Sent back to the employee.")
		sheet.value = ""
		await load()
	} catch (e) {
		toast.error(e)
	} finally {
		busy.value = false
	}
}
</script>

<template>
	<ErrorState v-if="error" :message="error" @retry="load" />
	<div v-else-if="!w" class="space-y-4" aria-busy="true"><SkeletonBlock class="h-36 rounded-2xl" /><SkeletonBlock class="h-44 rounded-2xl" /></div>
	<article v-else class="mx-auto max-w-2xl space-y-6">
		<!-- Header Card -->
		<header class="panel p-6 shadow-sm">
			<div class="flex items-center gap-2">
				<span class="rounded-full bg-indigo-50 px-2.5 py-0.5 text-2xs font-bold text-action-600 ring-1 ring-indigo-200/50">
					{{ w.frequency }} Task
				</span>
				<StatusPill :status="w.sent_back ? w.verification_status : w.status === 'Submitted' ? 'Pending Verification' : w.status" />
			</div>
			<h1 class="mt-2.5 text-xl font-bold tracking-tight text-facade-800">{{ w.worklist }}</h1>
			<p v-if="w.description" class="mt-2 whitespace-pre-line text-sm text-facade-600 leading-relaxed">{{ w.description }}</p>
			<p class="mt-4 text-xs font-semibold text-facade-500 border-t border-slate-100 pt-3">
				Cycle: {{ w.frequency === "Daily" ? date(w.period_start) : `${date(w.period_start)} to ${date(w.period_end)}` }}
			</p>
		</header>

		<!-- Employee Info (when viewed by manager) -->
		<section v-if="session.boot?.employee?.name !== w.employee" class="panel flex items-center gap-3.5 p-4 shadow-sm">
			<PersonPhoto :src="w.employee_image" :name="w.employee_name" :size="42" />
			<div class="min-w-0">
				<p class="truncate text-sm font-bold text-facade-800">{{ w.employee_name }}</p>
				<p class="truncate text-xs text-facade-500">{{ w.department }}</p>
			</div>
		</section>

		<!-- Details Table -->
		<section class="panel divide-y divide-slate-100 text-sm shadow-sm overflow-hidden">
			<dl class="grid gap-x-6 gap-y-3.5 p-5 sm:grid-cols-2 bg-slate-50/50">
				<div>
					<dt class="text-xs font-semibold text-slate-500">{{ w.sent_back ? "Resubmit by" : "Deadline" }}</dt>
					<dd class="mt-0.5 font-bold text-facade-800">{{ dateTime(w.deadline) }} <span v-if="w.status === 'Pending'" class="text-xs font-semibold text-amber-600">({{ relative(w.deadline) }})</span></dd>
				</div>
				<div v-if="w.submitted_on">
					<dt class="text-xs font-semibold text-slate-500">Submitted On</dt>
					<dd class="mt-0.5 font-bold text-facade-800">{{ dateTime(w.submitted_on) }}<template v-if="w.submit_count > 1"> ({{ w.submit_count }} times)</template></dd>
				</div>
				<div>
					<dt class="text-xs font-semibold text-slate-500">Requires Verification</dt>
					<dd class="mt-0.5 font-semibold text-facade-700">{{ w.verification_required ? "Yes (Management check)" : "No (Auto-complete)" }}</dd>
				</div>
				<div>
					<dt class="text-xs font-semibold text-slate-500">Evidence</dt>
					<dd class="mt-0.5 font-semibold text-facade-700">{{ w.evidence_required ? "Mandatory attachment" : "Optional" }}</dd>
				</div>
			</dl>
			<div v-if="w.remarks" class="p-5">
				<p class="text-xs font-bold uppercase tracking-wider text-slate-400">Submission Remarks</p>
				<p class="mt-1.5 whitespace-pre-line text-sm text-facade-700">{{ w.remarks }}</p>
			</div>
			<div v-if="w.attachment" class="p-5">
				<a :href="w.attachment" target="_blank" rel="noopener" class="inline-flex items-center gap-2 rounded-xl bg-indigo-50 px-3.5 py-2 text-xs font-bold text-action-600 ring-1 ring-indigo-200 hover:bg-indigo-100 transition-colors">
					<Paperclip class="h-4 w-4" /> View Submitted Evidence Attachment
				</a>
			</div>
			<div v-if="w.verification_remarks" class="p-5" :class="w.sent_back ? 'bg-amber-50/60' : 'bg-slate-50/40'">
				<p class="text-xs font-bold" :class="w.sent_back ? 'text-amber-800' : 'text-facade-600'">
					{{ w.verification_status }}{{ w.verified_on ? ` • ${dateTime(w.verified_on)}` : "" }}
				</p>
				<p class="mt-1.5 whitespace-pre-line text-sm text-facade-700">{{ w.verification_remarks }}</p>
			</div>
			<div v-if="w.status === 'Missed'" class="p-5 text-sm font-semibold text-rose-600 bg-rose-50/50">
				The deadline passed without submission.
				<RouterLink v-if="w.mistake" :to="`/mistakes/${w.mistake}`" class="link ml-2">View Mistake Entry →</RouterLink>
			</div>
			<div v-if="w.excused_reason" class="p-5 text-sm text-facade-600">Excused: {{ w.excused_reason }}</div>
		</section>

		<!-- Submission Form -->
		<section v-if="w.can_submit" class="panel space-y-4 p-6 shadow-card" aria-labelledby="submit-title">
			<h2 id="submit-title" class="text-base font-bold text-facade-800">{{ w.sent_back ? "Resubmit Task" : "Submit Completion" }}</h2>
			<div>
				<label class="label" for="wl-r">Remarks {{ w.evidence_required ? "(optional)" : "" }}</label>
				<textarea id="wl-r" v-model="remarks" rows="3" class="field" maxlength="1000" placeholder="Add any details, notes, or explanations..." />
			</div>
			<div>
				<p class="label">Evidence File {{ w.evidence_required ? "(Required)" : "(Optional)" }}</p>
				<div v-if="file" class="flex items-center gap-2.5 rounded-xl bg-slate-50 px-3.5 py-2.5 ring-1 ring-slate-200">
					<Paperclip class="h-4 w-4 text-action-500" />
					<span class="min-w-0 flex-1 truncate text-xs font-semibold text-facade-800">{{ file.name }}</span>
					<button type="button" class="rounded p-1 text-slate-400 hover:text-rose-600" aria-label="Remove file" @click="file = null"><X class="h-4 w-4" /></button>
				</div>
				<template v-else>
					<input ref="fileInput" type="file" accept="image/jpeg,image/png,image/webp,application/pdf" class="sr-only" id="wl-f" @change="pickFile" />
					<label for="wl-f" class="flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50/50 text-xs font-bold text-facade-600 hover:border-action-500 hover:bg-indigo-50/30 transition-all">
						<Paperclip class="h-4 w-4 text-action-500" />
						{{ progress !== null ? `Uploading (${Math.round(progress * 100)}%)...` : "Upload evidence photo or PDF (max 5 MB)" }}
					</label>
				</template>
			</div>
			<AppButton block size="lg" :loading="busy" :disabled="progress !== null || (!!w.evidence_required && !file)" @click="submit">
				{{ w.verification_required ? "Submit for Management Verification" : "Mark as Completed" }}
			</AppButton>
		</section>

		<!-- Management Action Buttons -->
		<div v-if="w.can_verify" class="flex gap-3">
			<AppButton class="flex-1" size="lg" :loading="busy" @click="decide('Verified')">Verify & Approve</AppButton>
			<AppButton class="flex-1" size="lg" variant="secondary" @click="(verifyRemarks = ''), (sheet = 'back')">Send Back for Rework</AppButton>
		</div>

		<SheetDialog :open="sheet === 'back'" title="Request Rework from Employee" @close="sheet = ''">
			<p class="mb-4 text-sm text-facade-600">The employee will receive a new deadline to fix and resubmit this worklist.</p>
			<label class="label" for="wl-vr">What needs to be revised?</label>
			<textarea id="wl-vr" v-model="verifyRemarks" rows="3" class="field" maxlength="1000" placeholder="Specify instructions clearly..." />
			<template #footer>
				<AppButton variant="secondary" class="flex-1" :loading="busy" :disabled="!verifyRemarks.trim()" @click="decide('Rework Required')">Rework Required</AppButton>
				<AppButton variant="danger" class="flex-1" :loading="busy" :disabled="!verifyRemarks.trim()" @click="decide('Rejected')">Reject Task</AppButton>
			</template>
		</SheetDialog>
	</article>
</template>
