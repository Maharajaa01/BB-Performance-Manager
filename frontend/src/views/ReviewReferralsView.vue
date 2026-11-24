<script setup lang="ts">
import { ChevronRight, Search } from "lucide-vue-next"
import { ref, watch } from "vue"

import { reviewReferrals } from "@/api/epms"
import type { Referral } from "@/api/types"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import TabBar from "@/components/ui/TabBar.vue"
import { date } from "@/lib/format"

const status = ref("Submitted")
const search = ref("")
const rows = ref<Referral[]>([])
const total = ref(0)
const counts = ref<Record<string, number>>({})
const loading = ref(true)
const error = ref("")
async function load(append = false) {
	loading.value = true
	error.value = ""
	try {
		const res = await reviewReferrals({ status: status.value === "All" ? undefined : status.value, search: search.value || undefined, start: append ? rows.value.length : 0 })
		rows.value = append ? [...rows.value, ...res.rows] : res.rows
		total.value = res.total
		counts.value = res.counts
	} catch (e) {
		error.value = (e as Error).message
	} finally {
		loading.value = false
	}
}
let timer = 0
watch(status, () => load(), { immediate: true })
watch(search, () => {
	window.clearTimeout(timer)
	timer = window.setTimeout(() => load(), 250)
})
</script>

<template>
	<div class="space-y-5">
		<header>
			<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Staff Candidate Referrals</h1>
			<p class="mt-1 text-sm text-facade-500">Review recommendations, update recruitment stages, and communicate outcomes.</p>
		</header>

		<TabBar
			v-model="status"
			:tabs="[
				{ key: 'Submitted', label: 'New', count: counts.Submitted },
				{ key: 'Under Review', label: 'Under Review', count: counts['Under Review'] },
				{ key: 'Contacted', label: 'Contacted', count: counts.Contacted },
				{ key: 'Shortlisted', label: 'Shortlisted', count: counts.Shortlisted },
				{ key: 'Hired', label: 'Hired' },
				{ key: 'Rejected', label: 'Rejected' },
				{ key: 'All', label: 'All' },
			]"
		/>

		<label class="relative block max-w-sm">
			<span class="sr-only">Search referrals</span>
			<Search class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
			<input v-model="search" type="search" class="field pl-9 text-xs" placeholder="Search candidate, role, or mobile..." />
		</label>

		<ErrorState v-if="error" :message="error" @retry="load()" />
		<div v-else-if="loading && !rows.length" class="space-y-2.5"><SkeletonBlock v-for="i in 4" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="!rows.length" class="panel"><EmptyState title="No candidate referrals in this stage" /></div>
		<template v-else>
			<ul class="panel divide-y divide-slate-100 overflow-hidden shadow-sm">
				<li v-for="r in rows" :key="r.name">
					<RouterLink :to="`/referrals/${r.name}`" class="group flex items-center gap-3.5 p-4 transition-colors hover:bg-slate-50">
						<div class="min-w-0 flex-1">
							<span class="block truncate text-sm font-bold text-facade-800 group-hover:text-action-600 transition-colors">{{ r.candidate_name }}</span>
							<span class="block truncate text-2xs text-facade-500">{{ r.position || "General" }} • Referred by {{ r.referred_by_name }} on {{ date(r.referral_date) }}</span>
						</div>
						<StatusPill :status="r.status" />
						<ChevronRight class="h-4 w-4 text-slate-300 group-hover:text-action-500 group-hover:translate-x-1 transition-all" />
					</RouterLink>
				</li>
			</ul>
			<div v-if="rows.length < total" class="text-center pt-2"><AppButton variant="ghost" size="sm" :loading="loading" @click="load(true)">Show more</AppButton></div>
		</template>
	</div>
</template>
