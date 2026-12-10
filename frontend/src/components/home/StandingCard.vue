<script setup lang="ts">
import { ArrowRight, Trophy } from "lucide-vue-next"

import type { MiniStanding } from "@/api/types"
import { ordinal, plural, points as fmtPoints } from "@/lib/format"

/** The caller's place this month or week: rank with vibrant celebratory styling. */
defineProps<{ title: string; standing: MiniStanding; to: string }>()
</script>

<template>
	<RouterLink
		:to="to"
		class="panel-interactive group relative flex items-center gap-4 overflow-hidden p-4 sm:p-5"
		:class="standing.is_winner ? 'bg-gradient-to-br from-amber-500/10 via-yellow-500/5 to-white ring-1 ring-amber-300/80 shadow-amber-500/5' : ''"
	>
		<!-- Rank Badge Container -->
		<div
			class="flex h-16 w-16 shrink-0 flex-col items-center justify-center rounded-2xl transition-transform duration-200 group-hover:scale-105"
			:class="
				standing.is_winner
					? 'bg-gradient-to-br from-amber-400 via-yellow-400 to-amber-500 text-amber-950 shadow-md shadow-amber-500/20 ring-2 ring-yellow-200'
					: 'bg-gradient-to-br from-indigo-50 to-violet-100 text-action-600 ring-1 ring-indigo-200/60'
			"
		>
			<Trophy v-if="standing.is_winner" class="h-4 w-4 fill-amber-950" />
			<p class="figure text-2xl font-black leading-none">
				{{ standing.rank ?? "-" }}
			</p>
			<p class="mt-0.5 text-[10px] font-bold" :class="standing.is_winner ? 'text-amber-900/80' : 'text-action-500/80'">of {{ standing.of }}</p>
		</div>

		<div class="min-w-0 flex-1">
			<div class="flex items-center gap-2">
				<p class="text-2xs font-bold uppercase tracking-wider text-slate-400">{{ title }} • {{ standing.period.label }}</p>
				<span v-if="standing.is_winner" class="rounded-full bg-amber-400/30 px-2 py-0.5 text-2xs font-extrabold text-amber-900">WINNER</span>
			</div>
			<p class="mt-1 text-sm font-bold text-facade-800">
				<template v-if="standing.is_winner">🎉 First place{{ standing.winners_count > 1 ? ` (shared with ${standing.winners_count - 1})` : "!" }}</template>
				<template v-else-if="standing.rank">{{ ordinal(standing.rank) }} place</template>
				<template v-else>Not ranked yet</template>
			</p>
			<p class="mt-0.5 text-xs text-facade-600">
				<span class="font-semibold text-facade-700">{{ plural(standing.mistakes, "mistake") }}</span>, {{ fmtPoints(standing.points) }} {{ standing.points === 1 ? "penalty point" : "penalty points" }}<template v-if="standing.exam_points">
					(incl. {{ fmtPoints(standing.exam_points) }} from GK tests)</template
				>
			</p>
			<p class="mt-2 inline-flex items-center gap-1 text-xs font-bold text-action-500 group-hover:text-action-600">
				View leaderboard <ArrowRight class="h-3.5 w-3.5 transition-transform group-hover:translate-x-1" />
			</p>
		</div>
	</RouterLink>
</template>
