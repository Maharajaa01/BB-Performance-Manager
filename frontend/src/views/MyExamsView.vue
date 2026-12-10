<script setup lang="ts">
import { BookOpen, ChevronRight, Clock, Sparkles } from "lucide-vue-next"
import { computed } from "vue"
import { RouterLink, useRoute, useRouter } from "vue-router"

import { myTests } from "@/api/epms"
import type { ExamListRow } from "@/api/types"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import TabBar from "@/components/ui/TabBar.vue"
import { dateTime, parse, points as fmtPoints, time } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"

const { data, error, load } = useLoad(myTests)
// A 24-hour test closes on a later day, so show the date unless it closes today.
const closes = (v: string | null) => (parse(v)?.toDateString() === new Date().toDateString() ? `at ${time(v)}` : dateTime(v))
const facts = (t: ExamListRow) => `${t.total_questions} questions • ${fmtPoints(t.total_marks)} marks • ${t.duration_minutes} minutes`

// History filters; the choice lives in the URL (?show=failed) so it survives a trip to a result and back.
type Filter = "all" | "submitted" | "failed" | "retests"
const FILTERS: Filter[] = ["all", "submitted", "failed", "retests"]
const route = useRoute()
const router = useRouter()
const filter = computed<Filter>({
	get: () => (FILTERS.includes(route.query.show as Filter) ? (route.query.show as Filter) : "all"),
	set: (v) => router.replace({ query: v === "all" ? {} : { show: v } }),
})

const isFailed = (t: ExamListRow) => !!t.result_visible && t.result === "Fail"
const isRetest = (t: ExamListRow) => t.attempt_no > 1
const lists = computed(() => {
	const d = data.value
	if (!d) return null
	return {
		all: d.history,
		submitted: d.history.filter((t) => t.status === "Submitted"),
		failed: d.history.filter(isFailed),
		// every retest, including ones still open or scheduled, plus failed tests still waiting for one
		retests: [...d.available.filter(isRetest), ...d.upcoming.filter(isRetest), ...d.history.filter((t) => isRetest(t) || t.retest_due)],
	}
})
const filterTabs = computed(() => [
	{ key: "all", label: "All", count: lists.value?.all.length },
	{ key: "submitted", label: "Submitted", count: lists.value?.submitted.length },
	{ key: "failed", label: "Failed", count: lists.value?.failed.length },
	{ key: "retests", label: "Retests", count: lists.value?.retests.length },
])
const shown = computed(() => lists.value?.[filter.value] ?? [])
const EMPTY: Record<Filter, string> = {
	all: "No past tests completed",
	submitted: "No submitted tests yet",
	failed: "No failed tests. Keep it up!",
	retests: "No retests",
}

/** Where a row leads: open tests to the test, finished ones to their result. */
const rowLink = (t: ExamListRow) => (t.can_start ? `/exams/${t.name}/take` : t.status === "Scheduled" ? null : `/exams/${t.name}`)
const rowNote = (t: ExamListRow) => {
	if (t.can_start) return `Open now • closes ${closes(t.window_end)}`
	if (t.status === "Scheduled") return `Opens ${dateTime(t.window_start)}`
	return t.submitted_on ? `Submitted ${dateTime(t.submitted_on)}` : `Closed ${dateTime(t.window_end)}`
}
</script>

<template>
	<div class="space-y-6">
		<header>
			<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">General Knowledge Tests</h1>
			<p class="mt-1 text-sm text-facade-500">Timed assessments to test and sharpen your academy skills.</p>
		</header>

		<ErrorState v-if="error" :message="error" @retry="load" />
		<div v-else-if="!data" class="space-y-3"><SkeletonBlock v-for="i in 3" :key="i" class="h-24 rounded-2xl" /></div>
		<template v-else>
			<!-- Open Now Tests -->
			<section aria-labelledby="open-title">
				<div class="mb-3 flex items-center gap-2">
					<Sparkles class="h-4 w-4 text-action-500" />
					<h2 id="open-title" class="text-base font-bold text-facade-800">Available Now</h2>
				</div>
				<div v-if="!data.available.length" class="panel p-5 text-center text-sm text-facade-500">
					No tests are currently open.
				</div>
				<ul v-else class="space-y-3">
					<li v-for="t in data.available" :key="t.name" class="panel-interactive relative overflow-hidden bg-gradient-to-r from-indigo-50/50 via-white to-white p-5 sm:p-6 ring-1 ring-indigo-200/80 shadow-card">
						<div class="flex flex-wrap items-start justify-between gap-3">
							<div class="min-w-0">
								<div class="flex items-center gap-2">
									<span class="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-0.5 text-2xs font-bold text-action-600 ring-1 ring-indigo-200/60">
										<Clock class="h-3 w-3" /> Closes {{ closes(t.window_end) }}
									</span>
									<StatusPill :status="t.status" />
									<StatusPill v-if="t.attempt_no > 1" :status="`Retest ${t.attempt_no - 1}`" tone="caution" />
								</div>
								<h3 class="mt-2 text-lg font-bold text-facade-800">{{ t.paper }}</h3>
								<p class="mt-1 text-xs font-medium text-facade-500">{{ facts(t) }}</p>
							</div>
						</div>
						<p class="mt-3 text-xs text-facade-600">
							The timer runs continuously once started. Answers are saved as you choose them.
						</p>
						<RouterLink :to="`/exams/${t.name}/take`" class="mt-4 inline-flex min-h-11 items-center gap-2 rounded-control bg-gradient-to-r from-indigo-600 to-violet-600 px-5 text-sm font-bold text-white shadow-sm hover:from-indigo-500 hover:to-violet-500 hover:shadow-card active:scale-[0.98] transition-all">
							{{ t.status === "In Progress" ? "Resume Test →" : "Start Test Now →" }}
						</RouterLink>
					</li>
				</ul>
			</section>

			<!-- Upcoming Scheduled Tests -->
			<section aria-labelledby="up-title">
				<h2 id="up-title" class="mb-3 text-base font-bold text-facade-800">Upcoming Tests</h2>
				<div v-if="!data.upcoming.length" class="panel p-4 text-center text-sm text-facade-500">No tests scheduled in the upcoming window.</div>
				<ul v-else class="panel divide-y divide-slate-100 overflow-hidden">
					<li v-for="t in data.upcoming" :key="t.name" class="flex items-center gap-3.5 p-4">
						<div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-50 text-violet-600 ring-1 ring-violet-200/60">
							<BookOpen class="h-5 w-5" />
						</div>
						<div class="min-w-0 flex-1">
							<p class="truncate text-sm font-bold text-facade-800">
								{{ t.paper }}<span v-if="t.attempt_no > 1" class="ml-1.5 text-2xs font-bold text-amber-700">Retest {{ t.attempt_no - 1 }}</span>
							</p>
							<p class="truncate text-xs text-facade-500">Opens {{ dateTime(t.window_start) }} • {{ facts(t) }}</p>
						</div>
					</li>
				</ul>
			</section>

			<!-- Test History -->
			<section aria-labelledby="hist-title">
				<h2 id="hist-title" class="mb-3 text-base font-bold text-facade-800">My Tests</h2>
				<TabBar v-model="filter" :tabs="filterTabs" class="mb-3" />
				<div v-if="!shown.length" class="panel"><EmptyState :title="EMPTY[filter]" /></div>
				<ul v-else class="panel divide-y divide-slate-100 overflow-hidden">
					<li v-for="t in shown" :key="t.name">
						<component
							:is="rowLink(t) ? RouterLink : 'div'"
							:to="rowLink(t) ?? undefined"
							class="group flex items-center gap-3.5 px-4 py-3.5 transition-colors"
							:class="rowLink(t) ? 'hover:bg-slate-50' : ''"
						>
							<div class="min-w-0 flex-1">
								<p class="truncate text-sm font-bold text-facade-800 group-hover:text-action-600 transition-colors">
									{{ t.paper }}<span v-if="t.attempt_no > 1" class="ml-1.5 text-2xs font-bold text-amber-700">Retest {{ t.attempt_no - 1 }}</span>
								</p>
								<p class="text-2xs text-facade-500">{{ rowNote(t) }}</p>
							</div>
							<span v-if="t.result_visible" class="text-right text-xs text-facade-600">
								<span class="figure text-sm font-bold text-facade-800">{{ fmtPoints(t.marks_obtained) }}</span>/{{ fmtPoints(t.total_marks) }}
							</span>
							<StatusPill v-if="t.result_visible && t.retest_due" status="Retest Due" />
							<StatusPill :status="t.result_visible ? t.result : t.status" />
							<ChevronRight v-if="rowLink(t)" class="h-4 w-4 text-slate-300 group-hover:text-action-500 group-hover:translate-x-1 transition-all" />
						</component>
					</li>
				</ul>
			</section>
		</template>
	</div>
</template>
