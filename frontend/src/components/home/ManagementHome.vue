<script setup lang="ts">
import {
	AlertCircle,
	AlertTriangle,
	Award,
	BookOpenCheck,
	Calendar,
	ClipboardCheck,
	ChevronRight,
	Clock,
	RotateCcw,
	Users,
} from "lucide-vue-next"
import { computed } from "vue"
import { useRouter } from "vue-router"

import { managementDashboard } from "@/api/epms"
import type { MiniStanding } from "@/api/types"
import BarList from "@/components/charts/BarList.vue"
import DailyColumns from "@/components/charts/DailyColumns.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import { date, plural, points as fmtPoints } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"

const router = useRouter()
const pad = (n: number) => String(n).padStart(2, "0")
const now = new Date()
const today = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
const { data, error, load } = useLoad(managementDashboard)

const tiles = computed(() => {
	const t = data.value?.totals
	if (!t) return []
	return [
		{
			label: "Team Members",
			value: t.employees,
			to: "/leaderboard",
			icon: Users,
			color: "text-blue-600 bg-blue-50 ring-blue-200/60",
		},
		{
			label: "Mistakes this month",
			value: t.mistakes,
			to: "/team/mistakes",
			icon: AlertTriangle,
			color: "text-rose-600 bg-rose-50 ring-rose-200/60",
		},
		{
			label: "Penalty points",
			value: fmtPoints(t.points),
			to: "/team/mistakes",
			icon: Award,
			color: "text-amber-600 bg-amber-50 ring-amber-200/60",
		},
		{
			label: "Awaiting response",
			value: t.pending_acknowledgements,
			to: "/team/mistakes?ack=Pending",
			icon: Clock,
			color: "text-orange-600 bg-orange-50 ring-orange-200/60",
		},
		{
			label: "Open disputes",
			value: t.open_disputes,
			to: "/team/disputes",
			alert: t.open_disputes > 0,
			icon: AlertCircle,
			color: "text-purple-600 bg-purple-50 ring-purple-200/60",
		},
		{
			label: "Pending meetings",
			value: t.pending_meetings,
			sub: t.overdue_meetings ? `${t.overdue_meetings} overdue` : "",
			to: "/team/meetings",
			alert: t.overdue_meetings > 0,
			icon: Calendar,
			color: "text-sky-600 bg-sky-50 ring-sky-200/60",
		},
		{
			label: "Worklists to verify",
			value: t.pending_verification,
			to: "/team/verify",
			alert: t.pending_verification > 0,
			icon: ClipboardCheck,
			color: "text-emerald-600 bg-emerald-50 ring-emerald-200/60",
		},
		{
			label: "Upcoming GK tests",
			value: t.upcoming_tests,
			to: "/team/exams",
			icon: BookOpenCheck,
			color: "text-indigo-600 bg-indigo-50 ring-indigo-200/60",
		},
	]
})

const podiums = computed(() =>
	[
		data.value?.kpi && { key: "Monthly", title: "Monthly KPI", s: data.value.kpi },
		data.value?.star && { key: "Weekly", title: "Star Performer", s: data.value.star },
	].filter(Boolean) as { key: string; title: string; s: MiniStanding }[],
)
</script>

<template>
	<ErrorState v-if="error" :message="error" @retry="load" />
	<div v-else-if="!data" class="space-y-4" aria-busy="true">
		<SkeletonBlock class="h-10 w-64 rounded-xl" />
		<div class="grid grid-cols-2 gap-3 sm:grid-cols-4"><SkeletonBlock v-for="i in 8" :key="i" class="h-24 rounded-2xl" /></div>
		<SkeletonBlock class="h-52 rounded-2xl" />
	</div>
	<div v-else class="space-y-8">
		<header>
			<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Team Performance Dashboard</h1>
			<p class="mt-1 text-sm text-facade-500">{{ data.month.label }} • Real-time overview of academy staff</p>
		</header>

		<!-- Shortcut: failed GK tests waiting for a retest -->
		<RouterLink
			to="/team/failed-tests"
			class="panel-interactive flex items-center gap-4 p-4 ring-1"
			:class="data.totals.retest_due ? 'bg-rose-50/60 ring-rose-200' : 'ring-transparent'"
		>
			<span
				class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ring-1"
				:class="data.totals.retest_due ? 'bg-rose-100 text-rose-600 ring-rose-200' : 'bg-slate-100 text-slate-500 ring-slate-200'"
			>
				<RotateCcw class="h-5 w-5" />
			</span>
			<span class="min-w-0 flex-1">
				<span class="block text-sm font-bold text-facade-800">Failed GK tests</span>
				<span class="block text-xs text-facade-500">
					{{ data.totals.retest_due ? `${plural(data.totals.retest_due, "employee")} waiting for a retest` : "No one is waiting for a retest" }}
				</span>
			</span>
			<span v-if="data.totals.retest_due" class="figure text-2xl font-black text-rose-600">{{ data.totals.retest_due }}</span>
			<span class="hidden text-xs font-bold text-action-600 sm:inline">{{ data.totals.retest_due ? "Give retest" : "View" }}</span>
			<ChevronRight class="h-4 w-4 shrink-0 text-slate-400" />
		</RouterLink>

		<!-- 8 Colorful Metric Tiles -->
		<dl class="grid grid-cols-2 gap-3.5 sm:grid-cols-4">
			<RouterLink
				v-for="t in tiles"
				:key="t.label"
				:to="t.to"
				class="panel-interactive flex flex-col justify-between p-4"
			>
				<div class="flex items-center justify-between">
					<dt class="truncate text-xs font-semibold text-facade-500">{{ t.label }}</dt>
					<span class="flex h-7 w-7 items-center justify-center rounded-lg ring-1" :class="t.color">
						<component :is="t.icon" class="h-4 w-4" />
					</span>
				</div>
				<dd class="mt-2 flex items-baseline gap-2">
					<span class="figure text-2xl font-black" :class="t.alert ? 'text-rose-600' : 'text-facade-800'">{{ t.value }}</span>
					<span v-if="t.sub" class="rounded-full bg-rose-50 px-2 py-0.5 text-2xs font-bold text-rose-600 ring-1 ring-rose-200/50">{{ t.sub }}</span>
				</dd>
			</RouterLink>
		</dl>

		<!-- Leaderboard Highlights -->
		<div class="grid gap-4 lg:grid-cols-2">
			<section v-for="p in podiums" :key="p.key" class="panel p-5 sm:p-6" :aria-label="p.title">
				<div class="mb-4 flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
					<div>
						<h2 class="text-base font-bold text-facade-800">{{ p.title }}</h2>
						<p class="text-2xs text-slate-400">{{ p.s.period.label }}</p>
					</div>
					<RouterLink :to="`/leaderboard?type=${p.key}`" class="link shrink-0 text-xs font-bold">Full Leaderboard →</RouterLink>
				</div>
				<ol class="space-y-2.5">
					<li v-for="r in p.s.podium" :key="r.employee">
						<button
							type="button"
							class="group flex w-full items-center gap-3 rounded-xl p-2 text-left transition-colors hover:bg-slate-50"
							@click="router.push(`/people/${r.employee}`)"
						>
							<span
								class="figure flex h-7 w-7 items-center justify-center rounded-lg text-sm font-black shadow-xs"
								:class="
									r.rank === 1
										? 'bg-gradient-to-br from-amber-400 to-yellow-500 text-amber-950 font-black ring-1 ring-amber-300'
										: r.rank === 2
											? 'bg-slate-200 text-slate-700 ring-1 ring-slate-300'
											: 'bg-orange-100 text-orange-800 ring-1 ring-orange-200'
								"
							>
								{{ r.rank }}
							</span>
							<PersonPhoto :src="r.image" :name="r.employee_name" :size="36" />
							<span class="min-w-0 flex-1 truncate text-sm font-bold text-facade-800 group-hover:text-action-500 transition-colors">{{ r.employee_name }}</span>
							<span class="text-xs font-semibold tabular-nums text-facade-500">{{ fmtPoints(r.points) }} {{ r.points === 1 ? "pt" : "pts" }}</span>
						</button>
					</li>
				</ol>
				<p v-if="p.s.winners_count > 1" class="mt-3.5 text-center text-xs font-medium text-amber-800 bg-amber-50/70 py-1 rounded-lg">
					🎉 {{ p.s.winners_count }} employees share first place.
				</p>
			</section>
		</div>

		<!-- Daily Mistakes Trend Chart -->
		<section class="panel p-5 sm:p-6" aria-labelledby="trend-title">
			<div class="mb-4">
				<h2 id="trend-title" class="text-base font-bold text-facade-800">Mistakes Recorded Per Day</h2>
				<p class="text-xs text-facade-500">{{ data.month.label }} • Hover or focus columns to see day details</p>
			</div>
			<DailyColumns :points="data.trend" :caption="`Mistakes recorded each day in ${data.month.label}`" />
		</section>

		<!-- Breakdowns by Department & Category -->
		<div class="grid gap-4 lg:grid-cols-2">
			<section class="panel p-5 sm:p-6" aria-labelledby="dept-title">
				<h2 id="dept-title" class="mb-4 text-base font-bold text-facade-800">Penalty Points by Department</h2>
				<EmptyState v-if="!data.departments.length" title="No mistakes this month!" />
				<BarList
					v-else
					:rows="data.departments.map((d) => ({ label: d.department || 'No department', value: d.points, detail: `(${plural(d.mistakes, 'mistake')})` }))"
					:value-label="(v) => `${fmtPoints(v)} pts`"
					caption="Penalty points by department this month"
				/>
			</section>

			<section class="panel p-5 sm:p-6" aria-labelledby="cat-title">
				<h2 id="cat-title" class="mb-4 text-base font-bold text-facade-800">Mistakes by Category</h2>
				<EmptyState v-if="!data.categories.length" title="No mistakes this month!" />
				<BarList
					v-else
					:rows="data.categories.map((c) => ({ label: c.category, value: c.mistakes, detail: `(${fmtPoints(c.points)} pts)` }))"
					:value-label="(v) => plural(v, 'mistake')"
					caption="Mistakes by category this month"
				/>
			</section>
		</div>

		<!-- High Penalties & Meetings Due Grid -->
		<div class="grid gap-4 lg:grid-cols-2">
			<section aria-labelledby="high-title">
				<h2 id="high-title" class="mb-3 text-base font-bold text-facade-800">Highest Penalties this Month</h2>
				<div v-if="!data.highest.length" class="panel"><EmptyState title="No penalties recorded!" /></div>
				<ul v-else class="panel divide-y divide-slate-100 overflow-hidden">
					<li v-for="h in data.highest" :key="h.employee">
						<RouterLink :to="`/team/mistakes?employee=${h.employee}`" class="group flex items-center gap-3.5 px-4 py-3.5 transition-colors hover:bg-slate-50">
							<PersonPhoto :src="h.image" :name="h.employee_name" :size="36" />
							<span class="min-w-0 flex-1">
								<span class="block truncate text-sm font-bold text-facade-800 group-hover:text-action-500 transition-colors">{{ h.employee_name }}</span>
								<span class="block truncate text-2xs text-facade-500">{{ h.department }}</span>
							</span>
							<span class="text-right text-xs text-facade-500">
								<span class="figure text-sm font-bold text-rose-600">{{ fmtPoints(h.points) }}</span> pts<br />{{ plural(h.mistakes, "mistake") }}
							</span>
						</RouterLink>
					</li>
				</ul>
			</section>

			<section aria-labelledby="esc-title">
				<div class="mb-3 flex items-center justify-between">
					<h2 id="esc-title" class="text-base font-bold text-facade-800">Meetings Due</h2>
					<RouterLink to="/team/meetings" class="link text-xs font-bold">All meetings</RouterLink>
				</div>
				<div v-if="!data.escalations.length" class="panel"><EmptyState title="No meetings pending" /></div>
				<ul v-else class="panel divide-y divide-slate-100 overflow-hidden">
					<li v-for="m in data.escalations" :key="m.name">
						<RouterLink :to="`/meetings/${m.name}`" class="group flex items-center gap-3.5 px-4 py-3.5 transition-colors hover:bg-slate-50">
							<PersonPhoto :src="m.employee_image" :name="m.employee_name" :size="36" />
							<span class="min-w-0 flex-1">
								<span class="block truncate text-sm font-bold text-facade-800 group-hover:text-action-500 transition-colors">{{ m.employee_name }}</span>
								<span class="block truncate text-2xs text-facade-500">{{ m.escalation_level }} meeting • {{ plural(m.mistake_count, "mistake") }} • due {{ date(m.required_by) }}</span>
							</span>
							<StatusPill :status="m.status !== 'Completed' && m.required_by < today ? 'Overdue' : m.status" />
						</RouterLink>
					</li>
				</ul>
			</section>
		</div>
	</div>
</template>
