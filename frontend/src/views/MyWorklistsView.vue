<script setup lang="ts">
import { ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"

import { myWorklists } from "@/api/epms"
import type { WorklistEntry } from "@/api/types"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import TabBar from "@/components/ui/TabBar.vue"
import WorklistRow from "@/components/worklists/WorklistRow.vue"

const route = useRoute()
const router = useRouter()
const view = ref(String(route.query.view || "pending"))
const rows = ref<WorklistEntry[]>([])
const total = ref(0)
const counts = ref<Record<string, number>>({})
const loading = ref(true)
const error = ref("")
const EMPTY: Record<string, string> = {
	pending: "Nothing is due right now. New tasks appear on their scheduled day, week, or month.",
	rejected: "No tasks have been sent back for rework.",
	submitted: "No submissions are currently awaiting management verification.",
	completed: "Completed tasks for this cycle will show here.",
	missed: "No missed tasks! Great job maintaining your worklist schedule.",
}

async function load(append = false) {
	loading.value = true
	error.value = ""
	try {
		const res = await myWorklists(view.value, append ? rows.value.length : 0)
		rows.value = append ? [...rows.value, ...res.rows] : res.rows
		total.value = res.total
		counts.value = res.counts
	} catch (e) {
		error.value = (e as Error).message
	} finally {
		loading.value = false
	}
}
watch(
	view,
	(v) => {
		router.replace({ query: { view: v } })
		load()
	},
	{ immediate: true },
)
</script>

<template>
	<div class="space-y-5">
		<header>
			<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">My Worklists</h1>
			<p class="mt-1 text-sm text-facade-500">Complete and submit your routine tasks and verification evidence.</p>
		</header>

		<TabBar
			v-model="view"
			:tabs="[
				{ key: 'pending', label: 'To do', count: counts.pending },
				{ key: 'rejected', label: 'Sent back', count: counts.rejected },
				{ key: 'submitted', label: 'Awaiting check', count: counts.submitted },
				{ key: 'completed', label: 'Done' },
				{ key: 'missed', label: 'Missed', count: counts.missed },
			]"
		/>

		<p v-if="view === 'pending'" class="text-xs text-facade-500">
			💡 Submit each task before its deadline. Work submitted on time is never counted as missed, even while awaiting verification.
		</p>

		<ErrorState v-if="error" :message="error" @retry="load()" />
		<div v-else-if="loading && !rows.length" class="space-y-2.5"><SkeletonBlock v-for="i in 4" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="!rows.length" class="panel"><EmptyState :title="view === 'pending' ? 'All tasks complete!' : 'Nothing here'" :body="EMPTY[view]" /></div>
		<template v-else>
			<ul class="panel divide-y divide-slate-100 overflow-hidden">
				<li v-for="w in rows" :key="w.name"><WorklistRow :w="w" /></li>
			</ul>
			<div v-if="rows.length < total" class="text-center pt-2">
				<AppButton variant="ghost" size="sm" :loading="loading" @click="load(true)">Show more</AppButton>
			</div>
		</template>
	</div>
</template>
