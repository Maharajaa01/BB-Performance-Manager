<script setup lang="ts">
import { Paperclip } from "lucide-vue-next"
import { ref } from "vue"

import { getReferral, updateReferral, uploadResume } from "@/api/epms"
import AppButton from "@/components/ui/AppButton.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SheetDialog from "@/components/ui/SheetDialog.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import { date, dateTime } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"
import { useToast } from "@/stores/toast"

const props = defineProps<{ name: string }>()
const toast = useToast()
const { data: r, error, load } = useLoad(() => getReferral(props.name))
const STATUSES = ["Under Review", "Contacted", "Shortlisted", "Rejected", "Hired"]
const sheet = ref(false)
const busy = ref(false)
const form = ref({ status: "", note: "", internal: "" })

function openUpdate() {
	form.value = { status: r.value?.status === "Submitted" ? "Under Review" : r.value?.status || "", note: r.value?.status_note || "", internal: r.value?.internal_notes || "" }
	sheet.value = true
}
async function save() {
	busy.value = true
	try {
		await updateReferral({ name: props.name, status: form.value.status, note: form.value.note, internal_notes: form.value.internal })
		toast.success("Referral updated. The referring staff member has been notified.")
		sheet.value = false
		await load()
	} catch (e) {
		toast.error(e)
	} finally {
		busy.value = false
	}
}
async function attach(e: Event) {
	const f = (e.target as HTMLInputElement).files?.[0]
	if (!f) return
	busy.value = true
	try {
		await uploadResume(props.name, f, f.name)
		toast.success("Resume attached.")
		await load()
	} catch (err) {
		toast.error(err)
	} finally {
		busy.value = false
	}
}
</script>

<template>
	<ErrorState v-if="error" :message="error" @retry="load" />
	<div v-else-if="!r" class="space-y-4" aria-busy="true"><SkeletonBlock class="h-48 rounded-2xl" /></div>
	<article v-else class="mx-auto max-w-2xl space-y-6">
		<header class="panel p-6 shadow-sm">
			<div class="flex flex-wrap items-start justify-between gap-3">
				<div>
					<span class="rounded-full bg-rose-50 px-2.5 py-0.5 text-2xs font-bold text-rose-700 ring-1 ring-rose-200">
						Candidate Referral
					</span>
					<h1 class="mt-2 text-xl font-bold tracking-tight text-facade-800">{{ r.candidate_name }}</h1>
					<p class="mt-0.5 text-xs font-semibold text-action-600">{{ r.position || "Candidate" }}</p>
				</div>
				<StatusPill :status="r.status" />
			</div>
			<p v-if="r.status_note" class="mt-4 rounded-xl bg-slate-50 p-3.5 text-xs font-medium text-facade-700 ring-1 ring-slate-200/60 leading-relaxed">{{ r.status_note }}</p>
		</header>

		<section class="panel text-sm shadow-sm overflow-hidden">
			<dl class="grid gap-x-6 gap-y-3.5 p-5 sm:grid-cols-2 bg-slate-50/50">
				<div><dt class="text-xs font-semibold text-slate-500">Contact Number</dt><dd class="mt-0.5"><a :href="`tel:${r.mobile_number}`" class="link font-bold">{{ r.mobile_number }}</a></dd></div>
				<div v-if="r.email"><dt class="text-xs font-semibold text-slate-500">Email Address</dt><dd class="mt-0.5 break-all font-semibold text-facade-800">{{ r.email }}</dd></div>
				<div v-if="r.qualification"><dt class="text-xs font-semibold text-slate-500">Qualification</dt><dd class="mt-0.5 font-semibold text-facade-800">{{ r.qualification }}</dd></div>
				<div v-if="r.experience"><dt class="text-xs font-semibold text-slate-500">Experience</dt><dd class="mt-0.5 font-semibold text-facade-800">{{ r.experience }}</dd></div>
				<div><dt class="text-xs font-semibold text-slate-500">Referred On</dt><dd class="mt-0.5 font-semibold text-facade-700">{{ date(r.referral_date) }}<template v-if="r.referred_by_name"> by {{ r.referred_by_name }}</template></dd></div>
				<div v-if="r.status_updated_on"><dt class="text-xs font-semibold text-slate-500">Last Status Update</dt><dd class="mt-0.5 font-semibold text-facade-700">{{ dateTime(r.status_updated_on) }}</dd></div>
			</dl>
			<div v-if="r.remarks" class="border-t border-slate-100 p-5">
				<p class="text-xs font-bold uppercase tracking-wider text-slate-400">Referral Recommendation</p>
				<p class="mt-1.5 whitespace-pre-line text-sm text-facade-800 leading-relaxed">{{ r.remarks }}</p>
			</div>
			<div v-if="r.internal_notes" class="border-t border-slate-100 p-5 bg-amber-50/30">
				<p class="text-xs font-bold uppercase tracking-wider text-amber-800">Reviewer Internal Notes</p>
				<p class="mt-1.5 whitespace-pre-line text-sm text-facade-800">{{ r.internal_notes }}</p>
			</div>
			<div class="border-t border-slate-100 p-5">
				<a v-if="r.resume" :href="r.resume" target="_blank" rel="noopener" class="inline-flex items-center gap-2 rounded-xl bg-indigo-50 px-3.5 py-2 text-xs font-bold text-action-600 ring-1 ring-indigo-200 hover:bg-indigo-100 transition-colors">
					<Paperclip class="h-4 w-4" /> Download Resume Document
				</a>
				<template v-else-if="r.can_attach_resume">
					<input id="rd-f" type="file" accept=".pdf,.doc,.docx" class="sr-only" @change="attach" />
					<label for="rd-f" class="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-slate-50 px-3.5 py-2 text-xs font-bold text-facade-700 ring-1 ring-slate-200 hover:bg-indigo-50 hover:text-action-600 hover:ring-indigo-200 transition-all">
						<Paperclip class="h-4 w-4" /> Attach Resume File
					</label>
				</template>
				<p v-else class="text-xs text-slate-400">No resume document attached.</p>
			</div>
		</section>

		<AppButton v-if="r.can_update" block size="lg" @click="openUpdate">Update Pipeline Status</AppButton>

		<SheetDialog :open="sheet" title="Update Candidate Pipeline Status" @close="sheet = false">
			<div class="space-y-4">
				<div>
					<label class="label" for="rd-s">Recruitment Stage</label>
					<select id="rd-s" v-model="form.status" class="field"><option v-for="s in STATUSES" :key="s">{{ s }}</option></select>
				</div>
				<div><label class="label" for="rd-n">Feedback Note for Submitting Employee</label><textarea id="rd-n" v-model="form.note" rows="3" class="field" maxlength="1000" placeholder="Let the employee know what the status is..." /></div>
				<div><label class="label" for="rd-i">Confidential Internal Notes</label><textarea id="rd-i" v-model="form.internal" rows="3" class="field" maxlength="1000" placeholder="HR review notes..." /></div>
			</div>
			<template #footer><AppButton block :loading="busy" :disabled="!form.status" @click="save">Save Updates</AppButton></template>
		</SheetDialog>
	</article>
</template>
