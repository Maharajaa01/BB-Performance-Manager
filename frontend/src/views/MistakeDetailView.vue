<script setup lang="ts">
import { Camera, Mic } from "lucide-vue-next"
import { computed, ref } from "vue"

import { acknowledgeMistake, cancelMistake, disputeMistake, getMistake, resolveMistake, uploadMistakeProof } from "@/api/epms"
import AppButton from "@/components/ui/AppButton.vue"
import AudioRecorder from "@/components/ui/AudioRecorder.vue"
import CameraCapture from "@/components/ui/CameraCapture.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import SheetDialog from "@/components/ui/SheetDialog.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import { ACK_MAX_SECONDS, ACK_STATEMENT, audioProblem, EXPLANATION_MAX_SECONDS } from "@/lib/acknowledgement"
import { date, dateTime, deadline, points as fmtPoints, time } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"
import { useSession } from "@/stores/session"
import { useToast } from "@/stores/toast"

const props = defineProps<{ name: string }>()
const toast = useToast()
const session = useSession()
const { data: m, error, load } = useLoad(() => getMistake(props.name))

const sheet = ref<"" | "agree" | "dispute" | "resolve" | "cancel">("")
const busy = ref(false)
const comments = ref("")
const reason = ref("")
const resolution = ref("Upheld")
const newPoints = ref<number | null>(null)

function open(kind: typeof sheet.value) {
	comments.value = ""
	reason.value = ""
	resolution.value = "Upheld"
	newPoints.value = null
	sheet.value = kind
}

async function run(action: () => Promise<unknown>, done: string) {
	busy.value = true
	try {
		await action()
		toast.success(done)
		sheet.value = ""
		await load()
	} catch (e) {
		toast.error(e)
	} finally {
		busy.value = false
	}
}
const agree = () => run(() => acknowledgeMistake(props.name, comments.value), "Thanks. Your agreement is recorded.")
const dispute = () => run(() => disputeMistake(props.name, reason.value, comments.value), "Sent to your manager for review.")
const resolve = () =>
	run(
		() => resolveMistake(props.name, resolution.value, reason.value, resolution.value === "Points Reduced" ? (newPoints.value ?? undefined) : undefined),
		"Dispute resolved.",
	)
type ProofKind = "proof" | "explanation" | "acknowledgement"
const showProof = computed(() => !!(m.value && (m.value.proof_photo || m.value.can_add_proof)))
const showExplanation = computed(() => !!(m.value && (m.value.explanation_audio || (m.value.can_add_proof && m.value.source_type === "Manual"))))
const showAudio = computed(() => !!(m.value && (m.value.acknowledgement_audio || (m.value.can_add_proof && m.value.source_type === "Manual"))))
const captureFor = ref<ProofKind | "">("")
const uploadingKind = ref<ProofKind | "">("")
const uploading = ref<number | null>(null)
async function addProof(kind: ProofKind, f: File) {
	captureFor.value = ""
	if (kind === "proof") {
		if (!/^image\/(jpeg|png|webp)$/.test(f.type)) return toast.error("Take the photo as JPG, PNG or WebP.")
		if (f.size > 5 * 1024 * 1024) return toast.error("The photo is larger than 5 MB.")
	} else {
		const problem = audioProblem(f)
		if (problem) return toast.error(problem)
	}
	uploadingKind.value = kind
	uploading.value = 0
	try {
		await uploadMistakeProof(props.name, f, f.name, kind, (p) => (uploading.value = p)).promise
		toast.success(kind === "proof" ? "Photo proof saved." : kind === "explanation" ? "Mistake explanation audio saved." : "Acknowledgement audio saved.")
		await load()
	} catch (err) {
		toast.error(err)
	} finally {
		uploading.value = null
		uploadingKind.value = ""
	}
}
const cancel = () => run(() => cancelMistake(props.name, reason.value), "Mistake cancelled.")
</script>

<template>
	<ErrorState v-if="error" :message="error" @retry="load" />
	<div v-else-if="!m" class="space-y-4" aria-busy="true"><SkeletonBlock class="h-40 rounded-2xl" /><SkeletonBlock class="h-32 rounded-2xl" /></div>
	<article v-else class="mx-auto max-w-2xl space-y-6">
		<!-- Header Card -->
		<header class="panel p-6 shadow-sm">
			<div class="flex items-start justify-between gap-4">
				<div class="min-w-0 flex-1">
					<span class="rounded-full bg-slate-100 px-2.5 py-0.5 text-2xs font-bold text-facade-600 ring-1 ring-slate-200">
						{{ m.category }}
					</span>
					<h1 class="mt-2.5 text-xl font-bold tracking-tight text-facade-800" :class="m.record_status === 'Cancelled' ? 'line-through decoration-2 text-slate-400' : ''">
						{{ m.mistake_title || m.mistake }}
					</h1>
					<p class="mt-1 text-xs font-medium text-facade-500">
						{{ date(m.mistake_date) }}<template v-if="m.mistake_time"> at {{ time(`2000-01-01 ${m.mistake_time}`) }}</template>
					</p>
				</div>
				<div class="flex flex-col items-end rounded-2xl bg-rose-50 px-4 py-2.5 ring-1 ring-rose-200/60 shadow-xs">
					<p class="figure text-2xl font-black text-rose-600 leading-none">{{ fmtPoints(m.points) }}</p>
					<p class="mt-0.5 text-2xs font-bold text-rose-700 uppercase tracking-wider">{{ m.points === 1 ? "point" : "points" }}</p>
				</div>
			</div>
			<div class="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-3.5">
				<StatusPill :status="m.record_status === 'Cancelled' ? 'Cancelled' : m.acknowledgement_status" />
				<StatusPill v-if="m.resolution_status" :status="m.resolution_status" />
			</div>
		</header>

		<!-- Employee Info -->
		<section v-if="!session.boot?.employee || session.boot.employee.name !== m.employee" class="panel flex items-center gap-3.5 p-4 shadow-sm">
			<PersonPhoto :src="m.employee_image" :name="m.employee_name" :size="42" />
			<div class="min-w-0">
				<RouterLink :to="`/people/${m.employee}`" class="block truncate text-sm font-bold text-facade-800 hover:text-action-600 transition-colors">{{ m.employee_name }}</RouterLink>
				<p class="truncate text-xs text-facade-500">{{ m.employee }}<template v-if="m.department"> • {{ m.department }}</template></p>
			</div>
		</section>

		<!-- Details Table -->
		<section class="panel divide-y divide-slate-100 text-sm shadow-sm overflow-hidden">
			<div v-if="m.description" class="p-5">
				<p class="text-xs font-bold uppercase tracking-wider text-slate-400">Occurrence Context</p>
				<p class="mt-1.5 whitespace-pre-line text-sm text-facade-800 leading-relaxed">{{ m.description }}</p>
			</div>
			<div v-if="showProof" class="p-5">
				<p class="text-xs font-bold uppercase tracking-wider text-slate-400">Photo Proof</p>
				<a v-if="m.proof_photo" :href="m.proof_photo" target="_blank" rel="noopener" class="mt-2 inline-block">
					<img :src="m.proof_photo" alt="Photo Proof" class="max-h-72 w-auto max-w-full rounded-xl object-contain ring-1 ring-slate-200" loading="lazy" />
				</a>
				<p v-else class="mt-1.5 text-xs text-slate-400">No photo attached.</p>
				<template v-if="m.can_add_proof">
					<CameraCapture v-if="captureFor === 'proof'" class="mt-3 max-w-md" facing="environment" @captured="(f) => addProof('proof', f)" @cancel="captureFor = ''" />
					<button v-else type="button" class="mt-3 flex w-fit items-center gap-2 rounded-xl bg-indigo-50 px-3.5 py-2 text-xs font-bold text-action-600 ring-1 ring-indigo-200 transition-colors hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-60" :disabled="uploading !== null" @click="captureFor = 'proof'">
						<Camera class="h-4 w-4" />
						<template v-if="uploadingKind === 'proof' && uploading !== null">Uploading… {{ Math.round(uploading * 100) }}%</template>
						<template v-else>{{ m.proof_photo ? "Retake photo" : "Take a photo" }}</template>
					</button>
				</template>
			</div>
			<div v-if="showExplanation" class="p-5">
				<p class="text-xs font-bold uppercase tracking-wider text-slate-400">Mistake Explanation Audio</p>
				<audio v-if="m.explanation_audio" :src="m.explanation_audio" controls preload="metadata" class="mt-2 h-10 w-full max-w-md" />
				<p v-else class="mt-1.5 text-xs text-slate-400">No audio attached.</p>
				<template v-if="m.can_add_proof">
					<AudioRecorder v-if="captureFor === 'explanation'" :max-seconds="EXPLANATION_MAX_SECONDS" class="mt-3 max-w-md" @captured="(f) => addProof('explanation', f)" @cancel="captureFor = ''" />
					<button v-else type="button" class="mt-3 flex w-fit items-center gap-2 rounded-xl bg-indigo-50 px-3.5 py-2 text-xs font-bold text-action-600 ring-1 ring-indigo-200 transition-colors hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-60" :disabled="uploading !== null" @click="captureFor = 'explanation'">
						<Mic class="h-4 w-4" />
						<template v-if="uploadingKind === 'explanation' && uploading !== null">Uploading… {{ Math.round(uploading * 100) }}%</template>
						<template v-else>{{ m.explanation_audio ? "Record again" : "Record audio" }}</template>
					</button>
				</template>
			</div>
			<div v-if="showAudio" class="p-5">
				<p class="text-xs font-bold uppercase tracking-wider text-slate-400">Acknowledgement Audio</p>
				<p class="mt-0.5 text-xs text-slate-500">The staff member saying: “{{ ACK_STATEMENT }}”</p>
				<audio v-if="m.acknowledgement_audio" :src="m.acknowledgement_audio" controls preload="metadata" class="mt-2 h-10 w-full max-w-md" />
				<p v-else class="mt-1.5 text-xs text-slate-400">No audio attached.</p>
				<template v-if="m.can_add_proof">
					<AudioRecorder v-if="captureFor === 'acknowledgement'" :max-seconds="ACK_MAX_SECONDS" class="mt-3 max-w-md" @captured="(f) => addProof('acknowledgement', f)" @cancel="captureFor = ''" />
					<button v-else type="button" class="mt-3 flex w-fit items-center gap-2 rounded-xl bg-indigo-50 px-3.5 py-2 text-xs font-bold text-action-600 ring-1 ring-indigo-200 transition-colors hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-60" :disabled="uploading !== null" @click="captureFor = 'acknowledgement'">
						<Mic class="h-4 w-4" />
						<template v-if="uploadingKind === 'acknowledgement' && uploading !== null">Uploading… {{ Math.round(uploading * 100) }}%</template>
						<template v-else>{{ m.acknowledgement_audio ? "Record again" : "Record audio" }}</template>
					</button>
				</template>
			</div>
			<dl class="grid gap-x-6 gap-y-3.5 p-5 sm:grid-cols-2 bg-slate-50/50">
				<div v-if="m.identified_by"><dt class="text-xs font-semibold text-slate-500">Identified by</dt><dd class="mt-0.5 font-bold text-facade-800">{{ m.identified_by_name || m.identified_by }}</dd></div>
				<div><dt class="text-xs font-semibold text-slate-500">Recorded by</dt><dd class="mt-0.5 font-bold text-facade-800">{{ m.recorded_by_name }}<template v-if="m.source_type !== 'Manual'"> ({{ m.source_type.toLowerCase() }})</template></dd></div>
				<div><dt class="text-xs font-semibold text-slate-500">Recorded on</dt><dd class="mt-0.5 font-semibold text-facade-700">{{ dateTime(m.recorded_on) }}</dd></div>
				<div v-if="m.acknowledgement_status === 'Pending'"><dt class="text-xs font-semibold text-slate-500">Response Deadline</dt><dd class="mt-0.5 font-bold text-amber-700 first-letter:uppercase">{{ deadline(m.acknowledgement_deadline) }}</dd></div>
				<div v-if="m.acknowledged_on"><dt class="text-xs font-semibold text-slate-500">{{ m.acknowledgement_status === "Auto-Acknowledged" ? "Auto-acknowledged on" : m.acknowledged_on === m.recorded_on ? "Acknowledged in person on" : "Agreed on" }}</dt><dd class="mt-0.5 font-semibold text-facade-700">{{ dateTime(m.acknowledged_on) }}</dd></div>
				<div v-if="m.points_overridden"><dt class="text-xs font-semibold text-slate-500">Standard points</dt><dd class="mt-0.5 text-xs text-facade-600">{{ fmtPoints(m.default_points) }}<template v-if="m.override_reason"> • {{ m.override_reason }}</template></dd></div>
			</dl>
			<div v-if="m.acknowledgement_status === 'Auto-Acknowledged'" class="p-4 text-xs font-medium text-slate-500 bg-slate-50/70">
				No response was submitted before deadline. Automatically acknowledged per academy policy.
			</div>
			<div v-if="m.employee_comments" class="p-5">
				<p class="text-xs font-bold uppercase tracking-wider text-slate-400">Employee Comments</p>
				<p class="mt-1.5 whitespace-pre-line text-sm text-facade-800">{{ m.employee_comments }}</p>
			</div>
			<div v-if="m.dispute_reason" class="p-5 bg-amber-50/40">
				<p class="text-xs font-bold text-amber-800">Dispute Reason ({{ dateTime(m.disputed_on) }})</p>
				<p class="mt-1.5 whitespace-pre-line text-sm text-facade-800">{{ m.dispute_reason }}</p>
			</div>
			<div v-if="m.resolution_status" class="p-5 bg-slate-50/60">
				<p class="text-xs font-bold text-facade-800">Resolution: {{ m.resolution_status }} ({{ dateTime(m.resolved_on) }})</p>
				<p v-if="m.resolution_status === 'Points Reduced'" class="mt-1 text-xs font-semibold text-action-600">Points revised from {{ fmtPoints(m.points_before_resolution) }} to {{ fmtPoints(m.points) }}.</p>
				<p class="mt-1 whitespace-pre-line text-sm text-facade-700">{{ m.resolution_remarks }}</p>
			</div>
			<div v-if="m.record_status === 'Cancelled'" class="p-5 text-sm text-slate-500">
				<p class="font-bold text-slate-700">Cancelled Record</p>
				<p class="mt-1">{{ m.cancel_reason }}</p>
			</div>
		</section>

		<!-- Action Buttons -->
		<div v-if="m.can_respond" class="flex gap-3">
			<AppButton class="flex-1" size="lg" @click="open('agree')">Acknowledge & Agree</AppButton>
			<AppButton class="flex-1" size="lg" variant="secondary" @click="open('dispute')">Raise Dispute</AppButton>
		</div>
		<AppButton v-if="m.can_resolve" block size="lg" @click="open('resolve')">Resolve this Dispute</AppButton>
		<AppButton v-if="m.can_cancel" block variant="quiet-danger" @click="open('cancel')">Cancel this Mistake Entry</AppButton>

		<!-- Dialogs -->
		<SheetDialog :open="sheet === 'agree'" title="Acknowledge Mistake" @close="sheet = ''">
			<label class="label" for="agree-c">Optional Comments</label>
			<textarea id="agree-c" v-model="comments" rows="3" class="field" maxlength="1000" placeholder="Add any comments on this record..." />
			<template #footer><AppButton block :loading="busy" @click="agree">Confirm Agreement</AppButton></template>
		</SheetDialog>

		<SheetDialog :open="sheet === 'dispute'" title="Submit Dispute for Manager Review" @close="sheet = ''">
			<p class="mb-4 text-sm text-facade-600">Your manager will review the facts you provide. The mistake remains provisional until resolved.</p>
			<label class="label" for="dis-r">Why do you disagree with this record?</label>
			<textarea id="dis-r" v-model="reason" rows="4" class="field" maxlength="1000" required placeholder="State why this mistake is inaccurate..." />
			<template #footer><AppButton block :loading="busy" :disabled="!reason.trim()" @click="dispute">Submit Dispute</AppButton></template>
		</SheetDialog>

		<SheetDialog :open="sheet === 'resolve'" title="Review and Resolve Dispute" @close="sheet = ''">
			<fieldset class="space-y-2.5">
				<legend class="label">Management Decision</legend>
				<label
					v-for="o in [
						{ v: 'Upheld', d: 'The mistake stands with its original points.' },
						{ v: 'Points Reduced', d: 'The mistake stands but points are lowered.' },
						{ v: 'Withdrawn', d: 'The mistake is dismissed and points removed.' },
					]"
					:key="o.v"
					class="flex cursor-pointer gap-3 rounded-xl p-3.5 ring-1 ring-inset transition-colors"
					:class="resolution === o.v ? 'bg-indigo-50/80 ring-2 ring-action-500 shadow-xs' : 'bg-white ring-slate-200 hover:bg-slate-50'"
				>
					<input v-model="resolution" type="radio" :value="o.v" class="mt-0.5 accent-action-500" />
					<span><span class="block text-sm font-bold text-facade-800">{{ o.v }}</span><span class="block text-xs text-facade-500">{{ o.d }}</span></span>
				</label>
			</fieldset>
			<div v-if="resolution === 'Points Reduced'" class="mt-4">
				<label class="label" for="res-p">New Points (less than {{ fmtPoints(m.points) }})</label>
				<input id="res-p" v-model.number="newPoints" type="number" min="0" :max="m.points" step="0.5" class="field w-32" />
			</div>
			<div class="mt-4">
				<label class="label" for="res-r">Resolution Note for Employee</label>
				<textarea id="res-r" v-model="reason" rows="3" class="field" maxlength="1000" placeholder="Explain the rationale for this decision..." />
			</div>
			<template #footer><AppButton block :loading="busy" :disabled="!reason.trim()" @click="resolve">Save Resolution</AppButton></template>
		</SheetDialog>

		<SheetDialog :open="sheet === 'cancel'" title="Cancel Mistake" @close="sheet = ''">
			<p class="mb-4 text-sm text-facade-600">A cancelled mistake stays in history for record-keeping but no longer counts toward rankings or meeting triggers.</p>
			<label class="label" for="can-r">Reason for Cancellation</label>
			<textarea id="can-r" v-model="reason" rows="3" class="field" maxlength="1000" placeholder="State reason..." />
			<template #footer><AppButton block variant="danger" :loading="busy" :disabled="!reason.trim()" @click="cancel">Confirm Cancellation</AppButton></template>
		</SheetDialog>
	</article>
</template>
