<script setup lang="ts">
import { ChevronLeft, ChevronRight, Crown, Search, Trophy } from "lucide-vue-next"
import { computed, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"

import { leaderboard, rankingYears, winners } from "@/api/epms"
import type { Leaderboard, Standing, WinnerGroup } from "@/api/types"
import Podium from "@/components/Podium.vue"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import TabBar from "@/components/ui/TabBar.vue"
import { date, ordinal, plural, points as fmtPoints } from "@/lib/format"
import { useSession } from "@/stores/session"

const route = useRoute()
const router = useRouter()
const session = useSession()

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
const types = computed(() =>
	[
		session.boot?.features.monthly_kpi && { key: "Monthly", label: "Monthly KPI" },
		session.boot?.features.star_performer && { key: "Weekly", label: "Star Performer" },
	].filter(Boolean) as { key: string; label: string }[],
)
const type = computed(() => (route.query.type === "Weekly" ? "Weekly" : types.value[0]?.key || "Monthly"))

const board = ref<Leaderboard | null>(null)
const rows = ref<Standing[]>([])
const loading = ref(false)
const more = ref(false)
const error = ref("")
const search = ref(String(route.query.q || ""))
const department = ref(String(route.query.dept || ""))
const designation = ref(String(route.query.desig || ""))
const years = ref<number[]>([])
const PAGE = 25

function args(start = 0) {
	return {
		period_type: type.value,
		year: route.query.year,
		month: route.query.month,
		date: route.query.date,
		search: search.value.trim() || undefined,
		department: department.value || undefined,
		designation: designation.value || undefined,
		limit: PAGE,
		start,
	}
}

async function load() {
	loading.value = true
	error.value = ""
	try {
		board.value = await leaderboard(args())
		rows.value = board.value.rows
	} catch (e) {
		error.value = (e as Error).message
	} finally {
		loading.value = false
	}
}
async function loadMore() {
	more.value = true
	try {
		const page = await leaderboard(args(rows.value.length))
		rows.value = [...rows.value, ...page.rows]
	} catch (e) {
		error.value = (e as Error).message
	} finally {
		more.value = false
	}
}

watch(() => [route.query.type, route.query.year, route.query.month, route.query.date], load, { immediate: true })
let searchTimer = 0
watch([search, department], () => {
	window.clearTimeout(searchTimer)
	searchTimer = window.setTimeout(() => {
		router.replace({ query: { ...route.query, q: search.value || undefined, dept: department.value || undefined } })
		load()
	}, 250)
})
rankingYears()
	.then((y) => (years.value = y))
	.catch(() => undefined)

// Who is the star within one designation: re-ranks the podium, so it reloads at once.
watch(designation, () => {
	router.replace({ query: { ...route.query, desig: designation.value || undefined } })
	load()
})

function setType(t: string) {
	router.replace({ query: { type: t, desig: designation.value || undefined } })
}
function goTo(p: { start: string } | null) {
	if (!p) return
	const [y, m] = p.start.split("-")
	const desig = designation.value || undefined
	router.replace({ query: type.value === "Monthly" ? { type: "Monthly", year: y, month: String(Number(m)), desig } : { type: "Weekly", date: p.start, desig } })
}
const selYear = computed(() => Number(board.value?.period.start.slice(0, 4)) || new Date().getFullYear())
const selMonth = computed(() => Number(board.value?.period.start.slice(5, 7)) || new Date().getMonth() + 1)
function pick(year: number, month: number) {
	router.replace({ query: { type: "Monthly", year: String(year), month: String(month), desig: designation.value || undefined } })
}

const statusLine = computed(() => {
	const b = board.value
	if (!b) return ""
	if (b.status === "Live") return `Live: changes as mistakes are recorded. Final on ${date(b.final_after)}.`
	if (b.status === "Provisional") return `Provisional while open acknowledgements and disputes settle. Final on ${date(b.final_after)}.`
	if (b.status === "Final") return "Final: saved to official winner history."
	return `Not ranked. Rankings started on ${date(b.rankings_start)}.`
})
const open = (employee: string) => router.push({ name: "person", params: { employee } })

// winner history
const winYear = ref<number | undefined>(undefined)
const history = ref<WinnerGroup[] | null>(null)
const historyError = ref("")
async function loadHistory() {
	historyError.value = ""
	try {
		history.value = (await winners(type.value, winYear.value)).rows
	} catch (e) {
		historyError.value = (e as Error).message
	}
}
watch([type, winYear], loadHistory, { immediate: true })
</script>

<template>
	<div class="space-y-8">
		<header class="space-y-4">
			<div class="flex flex-wrap items-center justify-between gap-4">
				<div>
					<div class="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-3 py-0.5 text-2xs font-bold text-amber-800 ring-1 ring-amber-200">
						<Trophy class="h-3.5 w-3.5 text-amber-600" />
						{{ type === "Monthly" ? "Academy Monthly Standings" : "Weekly Star Performer" }}
					</div>
					<h1 class="mt-1.5 text-2xl font-bold tracking-tight text-facade-800 sm:text-3xl">
						{{ type === "Monthly" ? "Monthly KPI Leaderboard" : "Star Performer Leaderboard" }}
					</h1>
					<p class="mt-0.5 text-xs text-facade-500 sm:text-sm">
						{{ type === "Monthly" ? "Fewest penalty points this month wins the title." : "Fewest penalty points this week takes the star." }}
					</p>
				</div>
				<TabBar v-if="types.length > 1" :tabs="types" :model-value="type" @update:model-value="setType" />
			</div>

			<!-- Navigation controls: Previous / Month / Year / Next -->
			<div class="flex flex-wrap items-center gap-2">
				<AppButton variant="secondary" size="sm" :disabled="!board" aria-label="Previous period" @click="goTo(board?.previous ?? null)">
					<ChevronLeft class="h-4 w-4" />
				</AppButton>
				<template v-if="type === 'Monthly'">
					<label class="sr-only" for="lb-month">Month</label>
					<select id="lb-month" class="field w-auto py-1.5 pr-8 text-xs font-semibold" :value="selMonth" @change="pick(selYear, Number(($event.target as HTMLSelectElement).value))">
						<option v-for="(m, i) in MONTHS" :key="m" :value="i + 1">{{ m }}</option>
					</select>
					<label class="sr-only" for="lb-year">Year</label>
					<select id="lb-year" class="field w-auto py-1.5 pr-8 text-xs font-semibold" :value="selYear" @change="pick(Number(($event.target as HTMLSelectElement).value), selMonth)">
						<option v-for="y in years.length ? years : [selYear]" :key="y" :value="y">{{ y }}</option>
					</select>
				</template>
				<p v-else class="rounded-lg bg-white px-3 py-1.5 text-xs font-bold text-facade-800 shadow-xs ring-1 ring-slate-200">{{ board?.period.label }}</p>
				<AppButton variant="secondary" size="sm" :disabled="!board?.next" aria-label="Next period" @click="goTo(board?.next ?? null)">
					<ChevronRight class="h-4 w-4" />
				</AppButton>
				<AppButton v-if="route.query.year || route.query.date" variant="ghost" size="sm" @click="setType(type)">
					{{ type === "Monthly" ? "Current Month" : "Current Week" }}
				</AppButton>
				<label class="sr-only" for="lb-desig">Designation</label>
				<select
					id="lb-desig"
					v-model="designation"
					class="field w-auto max-w-[16rem] py-1.5 pr-8 text-xs font-semibold sm:ml-auto"
					:class="designation ? 'ring-2 ring-amber-300 bg-amber-50/60' : ''"
				>
					<option value="">All designations</option>
					<option v-if="designation && !board?.designations.includes(designation)" :value="designation">{{ designation }}</option>
					<option v-for="d in board?.designations ?? []" :key="d" :value="d">{{ d }}</option>
				</select>
			</div>
		</header>

		<ErrorState v-if="error && !board" :message="error" @retry="load" />
		<div v-else-if="!board" class="space-y-4" aria-busy="true">
			<SkeletonBlock class="mx-auto h-72 max-w-xl rounded-2xl" />
			<SkeletonBlock class="h-10 rounded-xl" />
		</div>

		<template v-else>
			<!-- Celebratory Podium Showcase -->
			<section aria-labelledby="podium-title" class="panel relative overflow-hidden bg-gradient-to-b from-white via-indigo-50/20 to-white px-4 pb-8 pt-6 sm:px-8 shadow-card ring-1 ring-slate-200/80">
				<div class="mb-6 flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-slate-100 pb-4">
					<div class="flex items-center gap-2.5">
						<h2 id="podium-title" class="text-base font-bold text-facade-800">
							{{ board.period.label }} Podium<template v-if="board.designation"> <span class="text-amber-700">• {{ board.designation }}</span></template>
						</h2>
						<StatusPill :status="board.status" />
					</div>
					<p class="text-2xs text-facade-500">{{ statusLine }}</p>
				</div>
				<EmptyState v-if="board.status === 'Not ranked'" title="No ranking for this period" body="This period ended before the academy started recording mistakes here." />
				<EmptyState v-else-if="board.designation && !board.podium.length" :title="`No one ranked as ${board.designation}`" body="Nobody with this designation was ranked in this period." />
				<div v-else class="mx-auto max-w-xl">
					<Podium :podium="board.podium" :winners-count="board.winners_count" :replay-key="board.period.key" @open="open" />
				</div>
				<p class="mx-auto mt-6 max-w-xl border-t border-slate-100 pt-3.5 text-center text-xs text-facade-500">{{ board.rule }}</p>
			</section>

			<!-- Summary Stats -->
			<dl class="grid grid-cols-2 gap-3.5 sm:grid-cols-4">
				<div class="panel p-4">
					<dt class="text-xs font-semibold text-facade-500">Total Ranked</dt>
					<dd class="figure mt-1 text-2xl font-black text-facade-800">{{ board.summary.ranked }}</dd>
				</div>
				<div class="panel p-4 ring-1 ring-emerald-200/70 bg-emerald-50/30">
					<dt class="text-xs font-semibold text-emerald-700">Zero Mistakes</dt>
					<dd class="figure mt-1 text-2xl font-black text-emerald-600">{{ board.summary.clean }}</dd>
				</div>
				<div class="panel p-4">
					<dt class="text-xs font-semibold text-facade-500">Total Mistakes</dt>
					<dd class="figure mt-1 text-2xl font-black text-facade-800">{{ board.summary.mistakes }}</dd>
				</div>
				<div class="panel p-4">
					<dt class="text-xs font-semibold text-facade-500">Penalty Points</dt>
					<dd class="figure mt-1 text-2xl font-black text-action-600">{{ fmtPoints(board.summary.points) }}</dd>
				</div>
			</dl>

			<!-- User's Standing Card -->
			<section
				v-if="board.me"
				class="panel-interactive flex items-center gap-4 p-4 sm:p-5"
				:class="board.me.is_winner ? 'bg-gradient-to-r from-amber-500/10 via-yellow-500/5 to-white ring-1 ring-amber-300' : ''"
				aria-label="Your standing"
			>
				<span
					class="figure flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl text-2xl font-black shadow-xs"
					:class="
						board.me.is_winner
							? 'bg-gradient-to-br from-amber-400 to-yellow-500 text-amber-950 ring-2 ring-yellow-200'
							: 'bg-indigo-50 text-action-600 ring-1 ring-indigo-200/60'
					"
				>
					{{ board.me.ranked ? board.me.rank : "-" }}
				</span>
				<div class="min-w-0 flex-1">
					<p class="text-sm font-bold text-facade-800">
						{{ board.me.ranked ? (board.me.is_winner ? "🎉 You're in first place!" : `You're currently ranked ${ordinal(board.me.rank)} of ${board.summary.ranked}`) : "You're not ranked this period" }}
					</p>
					<p class="mt-0.5 text-xs text-facade-600">
						{{ plural(board.me.mistakes, "mistake") }}, {{ fmtPoints(board.me.points) }} penalty {{ board.me.points === 1 ? "point" : "points" }}<template v-if="board.me.exam_points">
							(incl. {{ fmtPoints(board.me.exam_points) }} from GK tests)</template
						><template v-if="board.me.wins">,
							{{ plural(board.me.wins, type === "Monthly" ? "monthly win" : "weekly win") }} so far</template>
					</p>
				</div>
				<RouterLink :to="{ name: 'my-history' }" class="link shrink-0 text-xs font-bold">My History →</RouterLink>
			</section>

			<!-- All Standings Table -->
			<section aria-labelledby="standings-title">
				<div class="mb-3.5 flex flex-wrap items-center gap-3">
					<h2 id="standings-title" class="mr-auto text-base font-bold text-facade-800">All Standings</h2>
					<template v-if="board.full_access">
						<label class="relative">
							<span class="sr-only">Search employees</span>
							<Search class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
							<input v-model="search" type="search" class="field w-48 py-2 pl-9 text-xs" placeholder="Search name or ID..." />
						</label>
						<label>
							<span class="sr-only">Department</span>
							<select v-model="department" class="field w-auto py-2 pr-8 text-xs">
								<option value="">All departments</option>
								<option v-for="d in board.departments" :key="d" :value="d">{{ d }}</option>
							</select>
						</label>
					</template>
				</div>
				<div v-if="!board.full_access" class="panel p-5 text-center text-sm text-facade-600">
					Only the top three and your own rank are shown to staff.
				</div>
				<div v-else-if="!rows.length" class="panel"><EmptyState title="No employees match" body="Try searching for another name or department." /></div>
				<div v-else class="panel overflow-hidden">
					<div class="hidden grid-cols-[3.5rem_minmax(0,1fr)_6rem_6rem_5rem] gap-3 border-b border-slate-100 bg-slate-50/75 px-4 py-3 text-2xs font-bold uppercase tracking-wider text-slate-400 sm:grid">
						<span>Rank</span><span>Employee</span><span class="text-right">Mistakes</span><span class="text-right">Points</span><span class="text-right">Wins</span>
					</div>
					<ul class="divide-y divide-slate-100" :class="loading ? 'opacity-60' : ''">
						<li v-for="r in rows" :key="r.employee">
							<button
								type="button"
								class="grid w-full grid-cols-[2.75rem_minmax(0,1fr)_auto] items-center gap-3 px-4 py-3.5 text-left transition-colors hover:bg-indigo-50/40 sm:grid-cols-[3.5rem_minmax(0,1fr)_6rem_6rem_5rem]"
								@click="open(r.employee)"
							>
								<!-- Colorful rank badge -->
								<div>
									<span
										v-if="r.ranked && r.rank != null && r.rank <= 3"
										class="figure inline-flex h-7 w-7 items-center justify-center rounded-lg text-xs font-black shadow-xs"
										:class="
											r.rank === 1
												? 'bg-gradient-to-br from-amber-400 to-yellow-500 text-amber-950 ring-1 ring-amber-300'
												: r.rank === 2
													? 'bg-slate-200 text-slate-800 ring-1 ring-slate-300'
													: 'bg-orange-100 text-orange-900 ring-1 ring-orange-200'
										"
									>
										{{ r.rank }}
									</span>
									<span
										v-else
										class="figure text-sm font-bold"
										:class="r.ranked ? 'text-facade-700' : 'text-slate-300'"
									>
										{{ r.ranked ? r.rank : "-" }}
									</span>
								</div>

								<span class="flex min-w-0 items-center gap-3">
									<PersonPhoto :src="r.image" :name="r.employee_name" :size="36" />
									<span class="min-w-0">
										<span class="block truncate text-sm font-bold text-facade-800">{{ r.employee_name }}</span>
										<span class="block truncate text-2xs text-facade-500"
										>{{ r.employee }}<template v-if="r.designation && !board.designation"> • {{ r.designation }}</template
										><template v-if="r.department"> • {{ r.department }}</template
										><template v-if="r.overall_rank"> • #{{ r.overall_rank }} overall</template></span
									>
									</span>
								</span>
								<span class="text-right text-xs text-facade-500 sm:hidden">
									<span class="figure text-sm font-bold text-facade-800">{{ fmtPoints(r.points) }}</span> pts<br />{{ plural(r.mistakes, "mistake") }}
								</span>
								<span class="hidden text-right text-sm tabular-nums text-facade-600 sm:block">{{ r.mistakes }}</span>
								<span class="hidden text-right text-sm font-bold tabular-nums text-facade-800 sm:block">{{ fmtPoints(r.points) }}</span>
								<span class="hidden text-right text-sm font-bold tabular-nums text-action-600 sm:block">{{ r.wins || "" }}</span>
							</button>
						</li>
					</ul>
					<div v-if="rows.length < board.total" class="border-t border-slate-100 p-3.5 text-center">
						<AppButton variant="ghost" size="sm" :loading="more" @click="loadMore">Show more ({{ board.total - rows.length }} remaining)</AppButton>
					</div>
				</div>
				<p v-if="board.full_access" class="mt-2 px-1 text-2xs text-slate-400">"-" indicates employee with too few active days in this period.</p>
			</section>

			<!-- Past Winners History -->
			<section aria-labelledby="winners-title">
				<div class="mb-3.5 flex items-center justify-between gap-3">
					<div class="flex items-center gap-2">
						<Crown class="h-4 w-4 text-amber-500" />
						<h2 id="winners-title" class="text-base font-bold text-facade-800">Past Hall of Fame Winners</h2>
					</div>
					<label>
						<span class="sr-only">Year</span>
						<select v-model="winYear" class="field w-auto py-1.5 pr-8 text-xs font-semibold">
							<option :value="undefined">All years</option>
							<option v-for="y in years" :key="y" :value="y">{{ y }}</option>
						</select>
					</label>
				</div>
				<ErrorState v-if="historyError" :message="historyError" @retry="loadHistory" />
				<div v-else-if="history && !history.length" class="panel">
					<EmptyState title="No winners saved yet" :body="`Official winners appear here once a ${type === 'Monthly' ? 'month' : 'week'} is finalized.`" />
				</div>
				<ul v-else-if="history" class="panel divide-y divide-slate-100 overflow-hidden">
					<li v-for="g in history" :key="g.period.key" class="flex flex-wrap items-center gap-x-4 gap-y-2 p-4">
						<span class="w-36 shrink-0 text-sm font-bold text-facade-800">{{ g.period.label }}</span>
						<div class="flex min-w-0 flex-1 flex-wrap gap-2.5">
							<button
								v-for="p in g.winners"
								:key="p.employee"
								type="button"
								class="inline-flex items-center gap-2 rounded-xl bg-amber-50/80 px-3 py-1.5 ring-1 ring-amber-200/80 transition-all hover:bg-amber-100/80"
								@click="open(p.employee)"
							>
								<PersonPhoto :src="p.image" :name="p.employee_name" :size="24" ring="ring-1 ring-amber-400" />
								<span class="text-xs font-bold text-amber-900">{{ p.employee_name }}</span>
							</button>
						</div>
					</li>
				</ul>
			</section>
		</template>
	</div>
</template>
