<script setup lang="ts">
import { ChevronRight, UserPlus } from "lucide-vue-next"
import { ref } from "vue"
import { useRouter } from "vue-router"

import { myReferrals, submitReferral, uploadResume } from "@/api/epms"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import { date } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"
import { useToast } from "@/stores/toast"

const toast = useToast()
const router = useRouter()
const { data, error, load } = useLoad(myReferrals)
const blank = () => ({ candidate_name: "", mobile_number: "", email: "", position: "", qualification: "", experience: "", remarks: "" })
const form = ref(blank())
const resume = ref<File | null>(null)
const busy = ref(false)

function pick(e: Event) {
	const f = (e.target as HTMLInputElement).files?.[0] ?? null
	if (f && f.size > 5 * 1024 * 1024) {
		toast.error("The resume file exceeds the 5 MB limit.")
		return
	}
	resume.value = f
}

async function send() {
	busy.value = true
	try {
		const r = await submitReferral(form.value)
		if (resume.value) {
			try {
				await uploadResume(r.name, resume.value, resume.value.name)
			} catch (e) {
				toast.error(`The referral was sent, but the resume did not upload: ${(e as Error).message} You can attach it from the referral.`)
				return router.push(`/referrals/${r.name}`)
			}
		}
		toast.success("Thank you! Your referral was sent to HR.")
		form.value = blank()
		resume.value = null
		await load()
	} catch (e) {
		toast.error(e)
	} finally {
		busy.value = false
	}
}
</script>

<template>
	<div class="grid gap-8 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
		<!-- Submission Form -->
		<section aria-labelledby="ref-form-title">
			<div class="mb-4">
				<div class="inline-flex items-center gap-1.5 rounded-full bg-rose-50 px-3 py-0.5 text-2xs font-bold text-rose-700 ring-1 ring-rose-200">
					<UserPlus class="h-3.5 w-3.5 text-rose-600" /> Talent Rewards
				</div>
				<h1 id="ref-form-title" class="mt-1 text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Refer a Candidate</h1>
				<p class="mt-0.5 text-xs text-facade-500">Know someone talented who would thrive at Black Building Academy?</p>
			</div>

			<form class="panel space-y-4 p-6 shadow-sm" @submit.prevent="send">
				<div>
					<label class="label" for="rf-name">Candidate Name</label>
					<input id="rf-name" v-model="form.candidate_name" class="field" required placeholder="Full Name" />
				</div>
				<div class="grid grid-cols-2 gap-3.5">
					<div>
						<label class="label" for="rf-mob">Mobile Number</label>
						<input id="rf-mob" v-model="form.mobile_number" class="field" inputmode="tel" required placeholder="Phone number" />
					</div>
					<div>
						<label class="label" for="rf-em">Email Address</label>
						<input id="rf-em" v-model="form.email" type="email" class="field" placeholder="Email (optional)" />
					</div>
				</div>
				<div>
					<label class="label" for="rf-pos">Position / Department</label>
					<input id="rf-pos" v-model="form.position" class="field" placeholder="e.g. Teacher, Operations Lead, Developer" />
				</div>
				<div class="grid grid-cols-2 gap-3.5">
					<div>
						<label class="label" for="rf-q">Qualification</label>
						<input id="rf-q" v-model="form.qualification" class="field" placeholder="Degree / Background" />
					</div>
					<div>
						<label class="label" for="rf-exp">Experience</label>
						<input id="rf-exp" v-model="form.experience" class="field" placeholder="Years of experience" />
					</div>
				</div>
				<div>
					<label class="label" for="rf-res">Resume Attachment (PDF or Word, max 5 MB)</label>
					<input id="rf-res" type="file" accept=".pdf,.doc,.docx" class="field text-xs file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-1 file:text-xs file:font-semibold file:text-action-600" @change="pick" />
				</div>
				<div>
					<label class="label" for="rf-rem">Why do you recommend this candidate?</label>
					<textarea id="rf-rem" v-model="form.remarks" rows="3" class="field" placeholder="Share your perspective on their skills and culture fit..." />
				</div>
				<AppButton type="submit" block size="lg" :loading="busy" class="mt-2">Submit Referral to HR</AppButton>
			</form>
		</section>

		<!-- My Submissions -->
		<section aria-labelledby="ref-hist-title">
			<div class="mb-4">
				<h2 id="ref-hist-title" class="text-lg font-bold text-facade-800">Your Referrals History</h2>
				<p class="text-xs text-facade-500">Track candidates you have referred and their recruitment progress.</p>
			</div>

			<ErrorState v-if="error" :message="error" @retry="load" />
			<div v-else-if="!data" class="space-y-3"><SkeletonBlock v-for="i in 3" :key="i" class="h-20 rounded-xl" /></div>
			<div v-else-if="!data.rows.length" class="panel">
				<EmptyState title="No referrals yet" body="Submit your first candidate referral using the form to earn recognition!" />
			</div>
			<ul v-else class="panel divide-y divide-slate-100 overflow-hidden shadow-sm">
				<li v-for="r in data.rows" :key="r.name">
					<RouterLink :to="`/referrals/${r.name}`" class="group flex items-center justify-between gap-3.5 p-4 transition-colors hover:bg-slate-50">
						<div class="min-w-0 flex-1">
							<p class="truncate text-sm font-bold text-facade-800 group-hover:text-action-600 transition-colors">{{ r.candidate_name }}</p>
							<p class="truncate text-2xs text-facade-500">{{ r.position || "General Referral" }} • Submitted {{ date(r.referral_date) }}</p>
						</div>
						<StatusPill :status="r.status" />
						<ChevronRight class="h-4 w-4 text-slate-300 group-hover:text-action-500 group-hover:translate-x-1 transition-all" />
					</RouterLink>
				</li>
			</ul>
		</section>
	</div>
</template>
