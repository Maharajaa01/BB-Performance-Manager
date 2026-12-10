<script setup lang="ts">
import {
	AlertTriangle,
	Award,
	BookOpenCheck,
	CheckCircle2,
	ChevronRight,
	Clock,
	ListChecks,
	PlayCircle,
	RotateCcw,
	Sparkles,
	UserPlus,
	Users,
} from "lucide-vue-next"
import { computed } from "vue"

import { employeeDashboard } from "@/api/epms"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import { dateTime, deadline, plural, points as fmtPoints, relative } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"
import { useSession } from "@/stores/session"

import StandingCard from "./StandingCard.vue"

const session = useSession()
const { data, error, load } = useLoad(employeeDashboard)

const greeting = computed(() => {
	const h = new Date().getHours()
	return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"
})

const todo = computed(() => {
	const d = data.value
	if (!d) return []
	const items: {
		key: string
		icon: unknown
		title: string
		detail: string
		to: string
		urgent?: boolean
		badgeBg: string
		badgeText: string
	}[] = []

	for (const m of d.pending_acknowledgements.rows) {
		items.push({
			key: m.name,
			icon: AlertTriangle,
			title: `Respond to: ${m.mistake_title || m.mistake}`,
			detail: `${fmtPoints(m.points)} ${m.points === 1 ? "point" : "points"}, respond by ${deadline(m.acknowledgement_deadline)}`,
			to: `/mistakes/${m.name}`,
			urgent: true,
			badgeBg: "bg-rose-50 ring-1 ring-rose-200/80",
			badgeText: "text-rose-600",
		})
	}
	const moreAcks = d.pending_acknowledgements.count - d.pending_acknowledgements.rows.length
	if (moreAcks > 0)
		items.push({
			key: "acks",
			icon: AlertTriangle,
			title: `${plural(moreAcks, "more mistake")} to respond to`,
			detail: "Review and acknowledge pending mistake logs",
			to: "/mistakes",
			badgeBg: "bg-amber-50 ring-1 ring-amber-200/80",
			badgeText: "text-amber-600",
		})
	if (d.worklists.sent_back)
		items.push({
			key: "sent-back",
			icon: RotateCcw,
			title: `${plural(d.worklists.sent_back, "worklist")} sent back for rework`,
			detail: "Resubmit before the new deadline",
			to: "/worklists?view=rejected",
			urgent: true,
			badgeBg: "bg-amber-50 ring-1 ring-amber-200/80",
			badgeText: "text-amber-600",
		})
	if (d.worklists.due_today)
		items.push({
			key: "due",
			icon: ListChecks,
			title: `${plural(d.worklists.due_today, "worklist")} due today`,
			detail: "Mark them done before deadline",
			to: "/worklists",
			badgeBg: "bg-emerald-50 ring-1 ring-emerald-200/80",
			badgeText: "text-emerald-600",
		})
	if (d.meetings_to_acknowledge)
		items.push({
			key: "meet",
			icon: Users,
			title: `Confirm ${plural(d.meetings_to_acknowledge, "meeting")}`,
			detail: "Acknowledge the discussion and your commitment",
			to: "/meetings",
			badgeBg: "bg-sky-50 ring-1 ring-sky-200/80",
			badgeText: "text-sky-600",
		})
	for (const t of d.exams.filter((e) => e.can_start))
		items.push({
			key: t.name,
			icon: BookOpenCheck,
			title: t.status === "In Progress" ? `Finish GK test: ${t.paper}` : `GK test open: ${t.paper}`,
			detail: t.status === "In Progress" ? `Submit by ${dateTime(t.deadline)}` : `Closes ${dateTime(t.window_end)}`,
			to: `/exams/${t.name}/take`,
			urgent: true,
			badgeBg: "bg-violet-50 ring-1 ring-violet-200/80",
			badgeText: "text-violet-600",
		})
	return items
})

const openTests = computed(() => (data.value?.exams ?? []).filter((e) => e.can_start))
const upcomingTests = computed(() => (data.value?.exams ?? []).filter((e) => !e.can_start))
const referralTotal = computed(() => Object.values(data.value?.referrals ?? {}).reduce((a, b) => a + b, 0))
</script>

<template>
	<ErrorState v-if="error" :message="error" @retry="load" />
	<div v-else-if="!data" class="space-y-4" aria-busy="true">
		<SkeletonBlock class="h-28 w-full rounded-2xl" />
		<div class="grid gap-3 sm:grid-cols-2"><SkeletonBlock class="h-32" /><SkeletonBlock class="h-32" /></div>
		<SkeletonBlock class="h-40" />
	</div>
	<div v-else class="space-y-8">
		<!-- Welcome Header Banner -->
		<div class="relative overflow-hidden rounded-2xl bg-gradient-to-r from-indigo-600 via-indigo-700 to-violet-700 p-6 text-white shadow-md shadow-indigo-500/10 sm:p-7">
			<div class="relative z-10 flex flex-wrap items-center justify-between gap-4">
				<div>
					<div class="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-2xs font-semibold text-indigo-100 backdrop-blur-xs">
						<Sparkles class="h-3.5 w-3.5 text-yellow-300" /> Performance Dashboard
					</div>
					<h1 class="mt-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
						{{ greeting }}, {{ session.firstName }}!
					</h1>
					<p class="mt-1 max-w-xl text-xs text-indigo-100/90 sm:text-sm">
						Stay on track with your goals, complete your daily worklists, and aim for top standing this period.
					</p>
				</div>
			</div>
			<!-- Background decorative blobs -->
			<div class="pointer-events-none absolute -right-8 -top-8 h-48 w-48 rounded-full bg-white/10 blur-2xl" />
			<div class="pointer-events-none absolute -bottom-8 right-32 h-40 w-40 rounded-full bg-violet-400/20 blur-xl" />
		</div>

		<!-- GK tests open right now: one tap to start -->
		<section v-if="openTests.length" aria-labelledby="open-tests-title" class="space-y-3">
			<h2 id="open-tests-title" class="flex items-center gap-2 text-base font-bold text-facade-800">
				<span class="relative flex h-2.5 w-2.5"><span class="absolute inline-flex h-full w-full animate-ping rounded-full bg-violet-400 opacity-75" /><span class="relative inline-flex h-2.5 w-2.5 rounded-full bg-violet-500" /></span>
				GK test open now
			</h2>
			<div
				v-for="t in openTests"
				:key="t.name"
				class="panel flex flex-wrap items-center gap-4 bg-gradient-to-r from-violet-50/80 via-white to-white p-5 ring-1 ring-violet-200"
			>
				<span class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-violet-100 text-violet-600 ring-1 ring-violet-200">
					<BookOpenCheck class="h-6 w-6" />
				</span>
				<div class="min-w-0 flex-1">
					<p class="text-sm font-bold text-facade-800">
						{{ t.paper }}<span v-if="t.attempt_no > 1" class="ml-1.5 text-xs font-bold text-amber-700">Retest {{ t.attempt_no - 1 }}</span>
					</p>
					<p class="text-xs text-facade-500">
						{{ t.total_questions }} questions • {{ t.duration_minutes }} mins •
						<template v-if="t.status === 'In Progress'">submit by {{ dateTime(t.deadline) }}</template>
						<template v-else>closes {{ dateTime(t.window_end) }}</template>
					</p>
				</div>
				<RouterLink
					:to="`/exams/${t.name}/take`"
					class="inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-control bg-gradient-to-r from-indigo-600 to-violet-600 px-5 text-sm font-bold text-white shadow-sm transition-all hover:from-indigo-500 hover:to-violet-500 hover:shadow-card active:scale-[0.98] sm:w-auto"
				>
					<PlayCircle class="h-4 w-4" /> {{ t.status === "In Progress" ? "Continue test" : "Start test" }}
				</RouterLink>
			</div>
		</section>

		<!-- Gamified Standing Cards -->
		<div v-if="data.kpi || data.star" class="grid gap-4 sm:grid-cols-2">
			<StandingCard v-if="data.kpi" title="Monthly KPI" :standing="data.kpi" to="/leaderboard?type=Monthly" />
			<StandingCard v-if="data.star" title="Star Performer" :standing="data.star" to="/leaderboard?type=Weekly" />
		</div>

		<!-- Actionable Needs-You Section -->
		<section aria-labelledby="todo-title">
			<div class="mb-3 flex items-center justify-between">
				<h2 id="todo-title" class="flex items-center gap-2 text-base font-bold text-facade-800">
					Needs your action
					<span v-if="todo.length" class="flex h-5 items-center justify-center rounded-full bg-indigo-50 px-2 text-2xs font-bold text-action-600 ring-1 ring-indigo-200/50">
						{{ todo.length }}
					</span>
				</h2>
			</div>
			<div v-if="!todo.length" class="panel">
				<EmptyState title="You're all caught up!" body="Great job! There are no urgent actions waiting for you right now." />
			</div>
			<ul v-else class="panel divide-y divide-slate-100 overflow-hidden">
				<li v-for="item in todo" :key="item.key">
					<RouterLink :to="item.to" class="group flex items-center gap-3.5 px-4 py-3.5 transition-colors hover:bg-slate-50/80">
						<span
							class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl transition-transform group-hover:scale-105"
							:class="[item.badgeBg, item.badgeText]"
						>
							<component :is="item.icon" class="h-5 w-5" />
						</span>
						<span class="min-w-0 flex-1">
							<span class="block truncate text-sm font-semibold text-facade-800 group-hover:text-action-600 transition-colors">{{ item.title }}</span>
							<span v-if="item.detail" class="block truncate text-xs text-facade-500">{{ item.detail }}</span>
						</span>
						<ChevronRight class="h-4 w-4 shrink-0 text-slate-300 transition-transform group-hover:translate-x-1 group-hover:text-action-500" />
					</RouterLink>
				</li>
			</ul>
		</section>

		<!-- Monthly Progress Metric Tiles -->
		<section aria-labelledby="month-title">
			<h2 id="month-title" class="mb-3 text-base font-bold text-facade-800">{{ data.month.period.label }} Overview</h2>
			<dl class="grid grid-cols-3 gap-3.5">
				<RouterLink to="/mistakes" class="panel-interactive flex flex-col justify-between p-4">
					<div class="flex items-center justify-between">
						<dt class="text-xs font-semibold text-slate-500">Mistakes</dt>
						<span class="flex h-7 w-7 items-center justify-center rounded-lg" :class="data.month.mistakes ? 'bg-rose-50 text-rose-600' : 'bg-emerald-50 text-emerald-600'">
							<AlertTriangle v-if="data.month.mistakes" class="h-4 w-4" />
							<CheckCircle2 v-else class="h-4 w-4" />
						</span>
					</div>
					<dd class="figure mt-2 text-2xl font-black" :class="data.month.mistakes ? 'text-rose-600' : 'text-emerald-600'">
						{{ data.month.mistakes }}
					</dd>
				</RouterLink>

				<RouterLink to="/mistakes" class="panel-interactive flex flex-col justify-between p-4">
					<div class="flex items-center justify-between">
						<dt class="text-xs font-semibold text-slate-500">Penalty Points</dt>
						<span class="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
							<Award class="h-4 w-4" />
						</span>
					</div>
					<dd class="figure mt-2 text-2xl font-black text-facade-800">{{ fmtPoints(data.month.points) }}</dd>
					<p v-if="data.month.exam_points" class="mt-0.5 text-2xs text-facade-500">incl. {{ fmtPoints(data.month.exam_points) }} from GK tests</p>
				</RouterLink>

				<RouterLink to="/worklists?view=completed" class="panel-interactive flex flex-col justify-between p-4">
					<div class="flex items-center justify-between">
						<dt class="text-xs font-semibold text-slate-500">Tasks Done</dt>
						<span class="flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
							<ListChecks class="h-4 w-4" />
						</span>
					</div>
					<dd class="figure mt-2 text-2xl font-black text-emerald-600">{{ data.worklists.completed_this_month }}</dd>
				</RouterLink>
			</dl>
		</section>

		<!-- Upcoming Tests & Referrals Grid -->
		<div class="grid gap-6 lg:grid-cols-2">
			<section aria-labelledby="tests-title">
				<h2 id="tests-title" class="mb-3 text-base font-bold text-facade-800">Upcoming GK Tests</h2>
				<div v-if="!upcomingTests.length" class="panel p-5 text-center text-sm text-facade-500">
					No upcoming tests.
				</div>
				<ul v-else class="panel divide-y divide-slate-100 overflow-hidden">
					<li v-for="t in upcomingTests" :key="t.name">
						<RouterLink to="/exams" class="group flex items-center gap-3 p-4 transition-colors hover:bg-slate-50/80">
							<div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-50 text-violet-600 ring-1 ring-violet-200/50">
								<Clock class="h-5 w-5" />
							</div>
							<div class="min-w-0 flex-1">
								<p class="truncate text-sm font-bold text-facade-800 transition-colors group-hover:text-action-600">{{ t.paper }}</p>
								<p class="truncate text-xs text-facade-500">Opens {{ dateTime(t.window_start) }} • {{ t.duration_minutes }} mins</p>
							</div>
							<ChevronRight class="h-4 w-4 shrink-0 text-slate-300 group-hover:text-action-500" />
						</RouterLink>
					</li>
				</ul>
			</section>

			<section aria-labelledby="ref-title">
				<h2 id="ref-title" class="mb-3 text-base font-bold text-facade-800">Your Referrals</h2>
				<RouterLink to="/referrals" class="panel-interactive group block p-5">
					<div class="flex items-center gap-3">
						<div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rose-50 text-rose-600 ring-1 ring-rose-200/50">
							<UserPlus class="h-5 w-5" />
						</div>
						<div class="min-w-0 flex-1">
							<p v-if="!referralTotal" class="text-sm font-semibold text-facade-800">Know someone great?</p>
							<p v-else class="text-sm font-bold text-facade-800">Your Referral Pipeline</p>
							<p class="text-xs text-action-500 group-hover:underline">
								{{ referralTotal ? `${referralTotal} candidate referrals submitted` : "Refer a candidate & earn rewards →" }}
							</p>
						</div>
					</div>
					<div v-if="referralTotal" class="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-3 text-xs">
						<template v-for="(n, s) in data.referrals" :key="s">
							<span v-if="n" class="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-2xs font-semibold text-facade-700">
								<span class="font-bold text-action-600">{{ n }}</span> {{ String(s).toLowerCase() }}
							</span>
						</template>
					</div>
				</RouterLink>
			</section>
		</div>

		<!-- Recent Notifications -->
		<section v-if="data.notifications.rows.length" aria-labelledby="latest-title">
			<div class="mb-3 flex items-center justify-between">
				<h2 id="latest-title" class="text-base font-bold text-facade-800">Latest Updates</h2>
				<RouterLink to="/notifications" class="link text-xs">View all</RouterLink>
			</div>
			<ul class="panel divide-y divide-slate-100 overflow-hidden">
				<li v-for="n in data.notifications.rows" :key="n.name">
					<RouterLink :to="n.link" class="group flex items-center gap-3 px-4 py-3.5 transition-colors hover:bg-slate-50/80">
						<span class="h-2 w-2 rounded-full" :class="n.read ? 'bg-transparent' : 'bg-action-500 ring-4 ring-indigo-100'" />
						<div class="min-w-0 flex-1">
							<p class="truncate text-sm group-hover:text-action-600 transition-colors" :class="n.read ? 'text-facade-600' : 'font-bold text-facade-800'">
								{{ n.subject }}
							</p>
							<p class="text-2xs text-slate-400">{{ relative(n.creation) }}</p>
						</div>
						<ChevronRight class="h-4 w-4 text-slate-300 group-hover:text-action-500 transition-transform group-hover:translate-x-1" />
					</RouterLink>
				</li>
			</ul>
		</section>
	</div>
</template>
