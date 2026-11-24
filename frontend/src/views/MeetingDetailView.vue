<script setup lang="ts">
import { computed, ref } from "vue"

import { acknowledgeMeeting, getMeeting, updateMeeting, verifyMeeting } from "@/api/epms"
import AppButton from "@/components/ui/AppButton.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import SheetDialog from "@/components/ui/SheetDialog.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import { date, dateTime, plural, points as fmtPoints } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"
import { useToast } from "@/stores/toast"

const props = defineProps<{ name: string }>()
const toast = useToast()
const { data: m, error, load } = useLoad(() => getMeeting(props.name))

const sheet = ref<"" | "update" | "verify" | "ack">("")
const busy = ref(false)
const status = ref("")
const when = ref("")
const remarks = ref("")
const verified = ref(true)
const commitment = ref("")
const comments = ref("")

const localNow = () => {
	const d = new Date()
	d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
	return d.toISOString().slice(0, 16)
}
function openUpdate() {
	status.value = m.value?.next_statuses?.[0] || ""
	when.value = localNow()
	remarks.value = m.value?.remarks || ""
	sheet.value = "update"
}
const needsWhen = computed(() => status.value === "Scheduled" || status.value === "Completed")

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
const saveUpdate = () =>
	run(
		() =>
			updateMeeting({
				name: props.name,
				status: status.value,
				scheduled_on: status.value === "Scheduled" ? when.value.replace("T", " ") + ":00" : undefined,
				meeting_date: status.value === "Completed" ? when.value.replace("T", " ") + ":00" : undefined,
				remarks: remarks.value || undefined,
			}),
		"Meeting updated.",
	)
const saveVerify = () =>
	run(() => verifyMeeting(props.name, verified.value, remarks.value), "Meeting verification saved.")
const saveAck = () =>
	run(() => acknowledgeMeeting(props.name, commitment.value, comments.value || undefined), "Thank you. Your meeting commitment was recorded.")
</script>

<template>
	<ErrorState v-if="error" :message="error" @retry="load" />
	<div v-else-if="!m" class="space-y-4" aria-busy="true"><SkeletonBlock class="h-40 rounded-2xl" /><SkeletonBlock class="h-32 rounded-2xl" /></div>
	<article v-else class="mx-auto max-w-2xl space-y-6">
		<!-- Header Card -->
		<header class="panel p-6 shadow-sm">
			<div class="flex items-center gap-4">
				<PersonPhoto :src="m.employee_image" :name="m.employee_name" :size="56" ring="ring-3 ring-indigo-100" />
				<div class="min-w-0 flex-1">
					<span class="rounded-full bg-indigo-50 px-2.5 py-0.5 text-2xs font-bold text-action-600 ring-1 ring-indigo-200/50">
						{{ m.escalation_level }} Meeting
					</span>
					<h1 class="mt-1 text-xl font-bold tracking-tight text-facade-800">{{ m.employee_name }}</h1>
				</div>
			</div>
			<div class="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
				<StatusPill :status="m.overdue ? 'Overdue' : m.status" />
				<StatusPill v-if="m.verification_status" :status="m.verification_status" />
			</div>
			<p class="mt-3 text-xs text-facade-600 leading-relaxed">
				Triggered by {{ plural(m.mistake_count, "mistake") }} ({{ fmtPoints(m.total_points) }} points) counted over
				{{ m.window_type === "All time" ? "all time" : `${date(m.window_start)} to ${date(m.window_end)}` }} (threshold:
				{{ m.threshold }}). Action required by {{ date(m.required_by) }}.
			</p>
		</header>

		<!-- Meeting Schedule and Discussion Details -->
		<section class="panel divide-y divide-slate-100 text-sm shadow-sm overflow-hidden">
			<dl class="grid gap-x-6 gap-y-3.5 p-5 sm:grid-cols-2 bg-slate-50/50">
				<div v-if="m.scheduled_on"><dt class="text-xs font-semibold text-slate-500">Scheduled For</dt><dd class="mt-0.5 font-bold text-facade-800">{{ dateTime(m.scheduled_on) }}</dd></div>
				<div v-if="m.meeting_date"><dt class="text-xs font-semibold text-slate-500">Held On</dt><dd class="mt-0.5 font-bold text-facade-800">{{ dateTime(m.meeting_date) }}</dd></div>
			</dl>
			<div v-if="m.remarks" class="p-5">
				<p class="text-xs font-bold uppercase tracking-wider text-slate-400">Discussion Minutes</p>
				<p class="mt-1.5 whitespace-pre-line text-sm text-facade-800 leading-relaxed">{{ m.remarks }}</p>
			</div>
			<div v-if="m.employee_commitment" class="p-5 bg-emerald-50/40">
				<p class="text-xs font-bold text-emerald-800">Employee Commitment</p>
				<p class="mt-1.5 whitespace-pre-line text-sm text-facade-800">{{ m.employee_commitment }}</p>
			</div>
			<div v-if="m.verification_remarks" class="p-5 bg-slate-50/60">
				<p class="text-xs font-bold text-facade-700">Verification Outcome</p>
				<p class="mt-1 text-sm text-facade-600">{{ m.verification_remarks }}</p>
			</div>
			<div v-if="m.closed_reason" class="p-5 text-sm text-slate-500"><p class="font-bold text-slate-700">No longer required</p><p class="mt-1">{{ m.closed_reason }}</p></div>
		</section>

		<!-- Mistakes Under Review -->
		<section v-if="m.mistakes?.length" aria-labelledby="mtg-mistakes">
			<h2 id="mtg-mistakes" class="mb-3 text-base font-bold text-facade-800">Mistakes to Discuss ({{ m.mistakes.length }})</h2>
			<ul class="panel divide-y divide-slate-100 overflow-hidden shadow-sm">
				<li v-for="x in m.mistakes" :key="x.name">
					<RouterLink :to="`/mistakes/${x.name}`" class="group flex items-center justify-between gap-3 p-4 transition-colors hover:bg-slate-50">
						<span class="min-w-0">
							<span class="block truncate text-sm font-bold text-facade-800 group-hover:text-action-600 transition-colors">{{ x.mistake_title || x.mistake }}</span>
							<span class="block text-2xs text-facade-500">{{ x.category }} • {{ date(x.mistake_date) }}</span>
						</span>
						<span class="shrink-0 rounded-lg bg-rose-50 px-2.5 py-1 text-xs font-bold text-rose-600 ring-1 ring-rose-200">
							{{ fmtPoints(x.points) }} pts
						</span>
					</RouterLink>
				</li>
			</ul>
		</section>

		<AppButton v-if="m.can_acknowledge" block size="lg" @click="sheet = 'ack'">Confirm Meeting & Submit Commitment</AppButton>
		<div v-if="m.can_update && m.next_statuses?.length" class="flex gap-3">
			<AppButton class="flex-1" size="lg" @click="openUpdate">Update Meeting Record</AppButton>
			<AppButton v-if="m.can_verify" class="flex-1" size="lg" variant="secondary" @click="(remarks = ''), (verified = true), (sheet = 'verify')">Verify Meeting</AppButton>
		</div>
		<AppButton v-else-if="m.can_verify" block size="lg" variant="secondary" @click="(remarks = ''), (verified = true), (sheet = 'verify')">Verify Meeting</AppButton>

		<!-- Update Dialog -->
		<SheetDialog :open="sheet === 'update'" title="Update Meeting Status" @close="sheet = ''">
			<div class="space-y-4">
				<div>
					<label class="label" for="mt-s">Meeting Status</label>
					<select id="mt-s" v-model="status" class="field">
						<option v-for="s in m.next_statuses" :key="s" :value="s">{{ s }}</option>
					</select>
				</div>
				<div v-if="needsWhen">
					<label class="label" for="mt-w">{{ status === "Completed" ? "Held On Date & Time" : "Scheduled For" }}</label>
					<input id="mt-w" v-model="when" type="datetime-local" class="field" :max="status === 'Completed' ? localNow() : undefined" />
				</div>
				<div>
					<label class="label" for="mt-r">{{ status === "Completed" ? "Discussion Summary" : "Remarks" }}</label>
					<textarea id="mt-r" v-model="remarks" rows="4" class="field" maxlength="1000" placeholder="Provide notes from discussion..." />
				</div>
			</div>
			<template #footer>
				<AppButton block :loading="busy" :disabled="!status || (needsWhen && !when) || (status === 'Completed' && !remarks.trim())" @click="saveUpdate">Save Changes</AppButton>
			</template>
		</SheetDialog>

		<!-- Verification Dialog -->
		<SheetDialog :open="sheet === 'verify'" title="Verify Meeting Completion" @close="sheet = ''">
			<fieldset class="space-y-2.5">
				<legend class="sr-only">Verification confirmation</legend>
				<label class="flex cursor-pointer gap-3 rounded-xl p-3.5 ring-1 ring-inset transition-colors" :class="verified ? 'bg-emerald-50/80 ring-2 ring-emerald-500' : 'bg-white ring-slate-200'">
					<input v-model="verified" type="radio" :value="true" class="mt-1 accent-emerald-600" />
					<span><span class="block text-sm font-bold text-facade-800">Yes, the meeting was held as recorded</span></span>
				</label>
				<label class="flex cursor-pointer gap-3 rounded-xl p-3.5 ring-1 ring-inset transition-colors" :class="!verified ? 'bg-rose-50/80 ring-2 ring-rose-500' : 'bg-white ring-slate-200'">
					<input v-model="verified" type="radio" :value="false" class="mt-1 accent-rose-600" />
					<span><span class="block text-sm font-bold text-facade-800">No, meeting did not happen</span><span class="block text-xs text-facade-500">Requires follow-up scheduling.</span></span>
				</label>
			</fieldset>
			<label class="label mt-4" for="mt-vr">{{ verified ? "Optional Notes" : "Reason" }}</label>
			<textarea id="mt-vr" v-model="remarks" rows="3" class="field" maxlength="1000" />
			<template #footer><AppButton block :loading="busy" :disabled="!verified && !remarks.trim()" @click="saveVerify">Save Verification</AppButton></template>
		</SheetDialog>

		<!-- Acknowledge Dialog -->
		<SheetDialog :open="sheet === 'ack'" title="Confirm Meeting & Record Commitment" @close="sheet = ''">
			<p class="mb-4 text-sm text-facade-600">Acknowledge that this review discussion took place and record your action commitment to improve.</p>
			<label class="label" for="mt-c">My Commitment & Improvement Plan</label>
			<textarea id="mt-c" v-model="commitment" rows="4" class="field" maxlength="1000" placeholder="What specific steps will you take to prevent these mistakes?" />
			<label class="label mt-4" for="mt-cm">Additional Comments (Optional)</label>
			<textarea id="mt-cm" v-model="comments" rows="2" class="field" maxlength="1000" />
			<template #footer><AppButton block :loading="busy" :disabled="!commitment.trim()" @click="saveAck">Confirm & Submit</AppButton></template>
		</SheetDialog>
	</article>
</template>
