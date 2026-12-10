<script setup lang="ts">
import { RotateCcw } from "lucide-vue-next"
import { ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"

import { allocations } from "@/api/epms"
import type { ExamListRow } from "@/api/types"
import RetestDialog from "@/components/exams/RetestDialog.vue"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import TabBar from "@/components/ui/TabBar.vue"
import { dateTime, points as fmtPoints } from "@/lib/format"

/** Everyone who failed a GK test, so management can schedule the retest. */
const route = useRoute()
const router = useRouter()

type Tab = "due" | "scheduled" | "all"
const TABS: Tab[] = ["due", "scheduled", "all"]
const tab = ref<Tab>(TABS.includes(route.query.tab as Tab) ? (route.query.tab as Tab) : "due")
const counts = ref<Partial<Record<Tab, number>>>({})

const rows = ref<ExamListRow[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref("")

function argsFor(t: Tab) {
	if (t === "due") return { retest_due: 1 }
	if (t === "scheduled") return { result: "Fail", retest_scheduled: 1 }
	return { result: "Fail" }
}

async function load(append = false) {
	loading.value = true
	error.value = ""
	try {
		const res = await allocations({ ...argsFor(tab.value), start: append ? rows.value.length : 0 })
		rows.value = append ? [...rows.value, ...res.rows] : res.rows
		total.value = res.total
		counts.value = { ...counts.value, [tab.value]: res.total }
	} catch (e) {
		error.value = (e as Error).message
	} finally {
		loading.value = false
	}
}

/** Tab badges: fetch just the totals of the other tabs. */
function loadCounts() {
	for (const t of TABS) {
		if (t === tab.value) continue
		allocations({ ...argsFor(t), limit: 1 })
			.then((r) => (counts.value = { ...counts.value, [t]: r.total }))
			.catch(() => {})
	}
}

watch(
	tab,
	(t) => {
		router.replace({ query: t === "due" ? {} : { tab: t } })
		load()
	},
	{ immediate: true },
)
loadCounts()

const RETEST_TONE: Record<string, string> = { Scheduled: "action", "In Progress": "action", Pass: "clean", Fail: "penalty", Missed: "penalty" }

const retestFor = ref<ExamListRow | null>(null)
function scheduled() {
	load()
	loadCounts()
}
</script>

<template>
	<div class="space-y-5">
		<header>
			<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Failed GK Tests</h1>
			<p class="mt-1 text-sm text-facade-500">Staff who failed a GK test. Schedule a retest for anyone still waiting.</p>
		</header>

		<TabBar
			class="w-max max-w-full"
			:tabs="[
				{ key: 'due', label: 'Retest due', count: counts.due },
				{ key: 'scheduled', label: 'Retest scheduled', count: counts.scheduled },
				{ key: 'all', label: 'All failed', count: counts.all },
			]"
			:model-value="tab"
			@update:model-value="(v) => (tab = v as Tab)"
		/>

		<ErrorState v-if="error" :message="error" @retry="load()" />
		<div v-else-if="loading && !rows.length" class="space-y-2.5"><SkeletonBlock v-for="i in 4" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="!rows.length" class="panel">
			<EmptyState
				:title="tab === 'due' ? 'No one is waiting for a retest' : tab === 'scheduled' ? 'No retests scheduled' : 'No failed tests'"
				:body="tab === 'due' ? 'Everyone who failed a GK test already has a retest scheduled.' : ''"
			/>
		</div>
		<template v-else>
			<ul class="panel divide-y divide-slate-100 overflow-hidden shadow-sm">
				<li v-for="t in rows" :key="t.name" class="flex flex-wrap items-center gap-x-3 sm:flex-nowrap">
					<RouterLink :to="`/exams/${t.name}`" class="group flex min-w-0 flex-1 items-center gap-3.5 p-4 transition-colors hover:bg-slate-50">
						<PersonPhoto :src="t.employee_image" :name="t.employee_name" :size="40" />
						<span class="min-w-0 flex-1">
							<span class="block truncate text-sm font-bold text-facade-800 transition-colors group-hover:text-action-600">{{ t.employee_name }}</span>
							<span class="block truncate text-xs text-facade-600">
								<span v-if="t.attempt_no > 1" class="font-bold text-amber-700">Retest {{ t.attempt_no - 1 }} • </span>{{ t.paper }}
							</span>
							<span class="block truncate text-2xs text-facade-500">
								Submitted {{ dateTime(t.submitted_on) }}<template v-if="t.department"> • {{ t.department }}</template>
							</span>
						</span>
						<span class="shrink-0 text-right text-xs font-bold text-facade-700">
							<span class="figure text-sm text-rose-600">{{ fmtPoints(t.marks_obtained) }}</span>/{{ fmtPoints(t.total_marks) }}
							<span class="block text-2xs font-medium text-facade-500">pass {{ fmtPoints(t.passing_marks) }}</span>
						</span>
					</RouterLink>
					<div class="flex w-full shrink-0 items-center justify-end gap-2 px-4 pb-3 sm:w-44 sm:pb-0 sm:pl-0">
						<AppButton v-if="t.retest_due" size="sm" @click="retestFor = t"><RotateCcw class="h-3.5 w-3.5" /> Give retest</AppButton>
						<RouterLink v-else-if="t.retest" :to="t.retest_status && ['Pass', 'Fail'].includes(t.retest_status) ? `/exams/${t.retest}` : '/team/exams'" class="flex flex-col items-end gap-0.5">
							<StatusPill :status="`Retest: ${t.retest_status || 'Scheduled'}`" :tone="RETEST_TONE[t.retest_status || 'Scheduled'] || 'neutral'" />
							<span v-if="t.retest_window_start && t.retest_status === 'Scheduled'" class="text-2xs text-facade-500">{{ dateTime(t.retest_window_start) }}</span>
						</RouterLink>
						<StatusPill v-else status="Fail" />
					</div>
				</li>
			</ul>
			<div v-if="rows.length < total" class="pt-2 text-center"><AppButton variant="ghost" size="sm" :loading="loading" @click="load(true)">Show more</AppButton></div>
		</template>

		<RetestDialog :open="!!retestFor" :test="retestFor" @close="retestFor = null" @scheduled="scheduled" />
	</div>
</template>
