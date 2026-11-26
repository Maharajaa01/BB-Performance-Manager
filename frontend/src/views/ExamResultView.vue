<script setup lang="ts">
import { Check, Trophy, X, XCircle } from "lucide-vue-next"

import { testResult } from "@/api/epms"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import { dateTime, points as fmtPoints } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"

const props = defineProps<{ name: string }>()
const { data: r, error, load } = useLoad(() => testResult(props.name))
const OPTIONS = ["A", "B", "C", "D"] as const
</script>

<template>
	<ErrorState v-if="error" :message="error" @retry="load" />
	<div v-else-if="!r" class="space-y-4" aria-busy="true"><SkeletonBlock class="h-44 rounded-2xl" /></div>
	<article v-else class="mx-auto max-w-3xl space-y-6">
		<header>
			<div class="flex flex-wrap items-center justify-between gap-3">
				<div>
					<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">{{ r.paper }}</h1>
					<p class="mt-1 text-sm text-facade-500">
						{{ r.employee_name }}<template v-if="r.submitted_on"> • Submitted {{ dateTime(r.submitted_on) }}</template
						><template v-if="r.submit_reason === 'Time ran out'"> (auto-submitted on timeout)</template>
					</p>
				</div>
				<StatusPill :status="r.result" class="text-sm px-3 py-1 font-bold" />
			</div>
		</header>

		<div v-if="!r.visible" class="panel p-6 text-center text-sm text-facade-600">{{ r.message }}</div>
		<template v-else>
			<!-- Score Showcase Card -->
			<section
				class="panel flex flex-wrap items-center gap-6 p-6 sm:p-7 shadow-card"
				:class="r.result === 'Pass' ? 'bg-gradient-to-r from-emerald-50/60 via-white to-white ring-1 ring-emerald-200/80' : 'bg-gradient-to-r from-rose-50/50 via-white to-white ring-1 ring-rose-200/80'"
				aria-label="Score"
			>
				<div class="flex items-center gap-4">
					<div
						class="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl shadow-xs"
						:class="r.result === 'Pass' ? 'bg-gradient-to-br from-emerald-400 to-teal-500 text-white shadow-emerald-500/20' : 'bg-gradient-to-br from-rose-400 to-red-500 text-white shadow-rose-500/20'"
					>
						<Trophy v-if="r.result === 'Pass'" class="h-8 w-8 text-white fill-white/80" />
						<XCircle v-else class="h-8 w-8 text-white" />
					</div>
					<div>
						<p class="figure text-3xl font-black leading-none" :class="r.result === 'Pass' ? 'text-emerald-600' : 'text-rose-600'">
							{{ fmtPoints(r.marks_obtained) }}<span class="text-lg text-slate-400">/{{ fmtPoints(r.total_marks) }}</span>
						</p>
						<p class="mt-1.5 text-xs font-semibold text-facade-500">{{ r.percentage }}% • Pass mark: {{ fmtPoints(r.passing_marks) }} marks</p>
					</div>
				</div>

				<dl class="grid w-full grid-cols-4 gap-1 border-t border-slate-100 pt-4 text-center sm:w-auto sm:flex-1 sm:gap-2 sm:border-l sm:border-t-0 sm:pl-6 sm:pt-0 sm:min-w-[18rem]">
					<div class="min-w-0 py-2 sm:p-2"><dt class="truncate text-[0.625rem] font-bold uppercase sm:text-2xs sm:tracking-wider text-slate-400">Questions</dt><dd class="figure text-lg font-black text-facade-800">{{ r.total_questions }}</dd></div>
					<div class="min-w-0 py-2 sm:p-2"><dt class="truncate text-[0.625rem] font-bold uppercase sm:text-2xs sm:tracking-wider text-emerald-600">Correct</dt><dd class="figure text-lg font-black text-emerald-600">{{ r.correct }}</dd></div>
					<div class="min-w-0 py-2 sm:p-2"><dt class="truncate text-[0.625rem] font-bold uppercase sm:text-2xs sm:tracking-wider text-rose-600">Wrong</dt><dd class="figure text-lg font-black text-rose-600">{{ r.incorrect }}</dd></div>
					<div class="min-w-0 py-2 sm:p-2"><dt class="truncate text-[0.625rem] font-bold uppercase sm:text-2xs sm:tracking-wider text-slate-400">Skipped</dt><dd class="figure text-lg font-black text-slate-500">{{ r.unanswered }}</dd></div>
				</dl>
			</section>

			<!-- Answer Key & Review -->
			<section v-if="r.review" aria-labelledby="review-title">
				<h2 id="review-title" class="mb-3.5 text-base font-bold text-facade-800">Review Questions & Answers</h2>
				<ol class="space-y-3.5">
					<li v-for="item in r.review" :key="item.seq" class="panel p-5 shadow-xs">
						<div class="flex items-start gap-3.5">
							<span
								class="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl"
								:class="item.is_correct ? 'bg-emerald-50 text-emerald-600 ring-1 ring-emerald-200' : 'bg-rose-50 text-rose-600 ring-1 ring-rose-200'"
								:aria-label="item.is_correct ? 'Correct' : item.selected_option ? 'Wrong' : 'Not answered'"
							>
								<Check v-if="item.is_correct" class="h-4 w-4" /><X v-else class="h-4 w-4" />
							</span>
							<div class="min-w-0 flex-1">
								<p class="text-sm font-bold text-facade-800">{{ item.seq }}. {{ item.question }}</p>
								<ul class="mt-3 space-y-2 text-xs">
									<li
										v-for="o in OPTIONS"
										:key="o"
										class="flex items-center gap-2.5 rounded-lg p-2"
										:class="[
											o === item.correct_option ? 'bg-emerald-50 font-bold text-emerald-800 ring-1 ring-emerald-200' : '',
											o === item.selected_option && !item.is_correct ? 'bg-rose-50 font-semibold text-rose-800 ring-1 ring-rose-200' : 'text-facade-600',
										]"
									>
										<span class="font-bold text-xs">{{ o }}.</span>
										<span>{{ item.options[o] }}</span>
										<span v-if="o === item.correct_option" class="ml-auto text-2xs font-bold text-emerald-700">✓ Correct Answer</span>
										<span v-else-if="o === item.selected_option" class="ml-auto text-2xs font-bold text-rose-600">Your Answer</span>
									</li>
								</ul>
								<p v-if="item.explanation" class="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-facade-600 border border-slate-100">
									<strong class="text-facade-800">Explanation:</strong> {{ item.explanation }}
								</p>
							</div>
						</div>
					</li>
				</ol>
			</section>
		</template>
	</article>
</template>
