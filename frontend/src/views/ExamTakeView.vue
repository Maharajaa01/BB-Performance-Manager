<script setup lang="ts">
import { Check, Clock, Lock } from "lucide-vue-next"
import { computed, onBeforeUnmount, onMounted, ref } from "vue"
import { onBeforeRouteLeave, useRouter } from "vue-router"

import { answerQuestion, openQuestion, startTest, submitTest, testState } from "@/api/epms"
import type { ExamQuestion, ExamState, TimeUp } from "@/api/types"
import AppButton from "@/components/ui/AppButton.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import { clock } from "@/lib/format"
import { useConfirm } from "@/stores/confirm"
import { useToast } from "@/stores/toast"

/**
 * Taking a GK test. The server owns every clock: the test deadline comes back as
 * "seconds_left" and is re-read every minute; each question's clock starts on the server when
 * the question is first opened.
 */
const props = defineProps<{ name: string }>()
const router = useRouter()
const toast = useToast()
const confirm = useConfirm()

const state = ref<ExamState | null>(null)
const q = ref<ExamQuestion | null>(null)
const error = ref("")
const saving = ref(false)
const finished = ref(false)
const now = ref(Date.now())
let deadlineAt = 0
let questionEndsAt: number | null = null
let tick = 0
let resync = 0

const isTimeUp = (r: unknown): r is TimeUp => !!r && typeof r === "object" && "time_up" in r

function finish(result?: TimeUp) {
	finished.value = true
	if (result) toast.show("Time is up. Your answers were submitted.", "info")
	router.replace({ name: "exam", params: { name: props.name } })
}

function applyState(s: ExamState) {
	state.value = s
	deadlineAt = Date.now() + s.seconds_left * 1000
}

async function show(seq: number) {
	try {
		const res = await openQuestion(props.name, seq)
		if (isTimeUp(res)) return finish(res)
		q.value = res.question
		applyState(res.state)
		questionEndsAt = res.question.seconds_left !== null ? Date.now() + res.question.seconds_left * 1000 : null
	} catch (e) {
		toast.error(e)
	}
}

async function choose(option: string) {
	if (!q.value || q.value.locked || saving.value) return
	const previous = q.value.selected_option
	const seq = q.value.seq
	q.value.selected_option = option
	saving.value = true
	try {
		const res = await answerQuestion(props.name, seq, option)
		if (isTimeUp(res)) return finish(res)
		const row = state.value?.questions.find((x) => x.seq === seq)
		if (row) row.selected_option = option
	} catch (e) {
		if (q.value?.seq === seq) q.value.selected_option = previous
		toast.error(e)
		if (/locked/i.test((e as Error).message) && q.value) q.value.locked = true
	} finally {
		saving.value = false
	}
}

const secondsLeft = computed(() => Math.max(0, Math.round((deadlineAt - now.value) / 1000)))
const questionLeft = computed(() => (questionEndsAt === null ? null : Math.max(0, Math.round((questionEndsAt - now.value) / 1000))))
const answered = computed(() => state.value?.questions.filter((x) => x.selected_option).length ?? 0)
const total = computed(() => state.value?.questions.length ?? 0)
/** Questions still needing an answer: not answered and their own clock hasn't run out. */
const pending = computed(() => state.value?.questions.filter((x) => !x.selected_option && !x.locked).map((x) => x.seq) ?? [])
const canSubmit = computed(() => pending.value.length === 0)

async function submit(auto = false) {
	if (!auto) {
		if (!canSubmit.value) {
			toast.show(`Answer every question before submitting. Still open: ${pending.value.join(", ")}.`, "info")
			return
		}
		const missing = total.value - answered.value
		const ok = await confirm.ask({
			title: "Submit your test?",
			message: missing ? `${missing} ${missing === 1 ? "question's" : "questions'"} time ran out unanswered. You can't change answers after submitting.` : "You can't change answers after submitting.",
			confirmLabel: "Submit test",
		})
		if (!ok) return
	}
	try {
		await submitTest(props.name)
		finish()
	} catch (e) {
		if (auto) finish()
		else toast.error(e)
	}
}

onMounted(async () => {
	try {
		const res = await startTest(props.name)
		if (isTimeUp(res)) return finish(res)
		applyState(res)
		const first = res.questions.find((x) => !x.selected_option && !x.locked) ?? res.questions[0]
		if (first) await show(first.seq)
	} catch (e) {
		error.value = (e as Error).message
	}
	tick = window.setInterval(() => {
		now.value = Date.now()
		if (state.value && !finished.value && secondsLeft.value <= 0) {
			window.clearInterval(tick)
			void submit(true)
		}
		if (q.value && !q.value.locked && questionLeft.value === 0) {
			q.value.locked = true
			const row = state.value?.questions.find((x) => x.seq === q.value?.seq)
			if (row) row.locked = true
		}
	}, 500)
	resync = window.setInterval(async () => {
		try {
			const res = await testState(props.name)
			if (isTimeUp(res)) finish(res)
			else applyState(res)
		} catch {
			/* retry next minute */
		}
	}, 60000)
})
onBeforeUnmount(() => {
	window.clearInterval(tick)
	window.clearInterval(resync)
})
onBeforeRouteLeave(async () => {
	if (finished.value || !state.value) return true
	return confirm.ask({
		title: "Leave the test?",
		message: "Your answers are saved, but the timer keeps running. You can come back while the test is open.",
		confirmLabel: "Leave",
	})
})

const OPTIONS = ["A", "B", "C", "D"] as const
</script>

<template>
	<ErrorState v-if="error" :message="error" @retry="router.go(0)" />
	<div v-else-if="!state || !q" class="space-y-4" aria-busy="true"><SkeletonBlock class="h-14 rounded-2xl" /><SkeletonBlock class="h-64 rounded-2xl" /></div>
	<div v-else class="mx-auto max-w-3xl space-y-6">
		<!-- Sticky Test Status Header -->
		<div class="sticky top-14 z-10 -mx-4 flex items-center justify-between gap-3 border-b border-slate-200/80 bg-white/95 px-4 py-3 backdrop-blur-md shadow-sm sm:mx-0 sm:rounded-2xl sm:border sm:px-6 lg:top-4">
			<div class="min-w-0 flex-1">
				<p class="truncate text-base font-bold text-facade-800">{{ state.paper }}</p>
				<p class="text-xs font-semibold text-action-600">{{ answered }} of {{ total }} answered</p>
			</div>
			<div
				class="flex items-center gap-2 rounded-xl px-3 py-1.5 ring-1"
				:class="secondsLeft < 120 ? 'bg-rose-50 text-rose-600 ring-rose-200 animate-pulse' : 'bg-slate-50 text-facade-800 ring-slate-200'"
				role="timer"
				:aria-label="`Time left ${clock(secondsLeft)}`"
			>
				<Clock class="h-4 w-4" />
				<span class="figure text-lg font-black">{{ clock(secondsLeft) }}</span>
			</div>
		</div>

		<!-- Question Navigation Matrix -->
		<nav aria-label="Questions" class="flex flex-wrap gap-2">
			<button
				v-for="x in state.questions"
				:key="x.seq"
				type="button"
				class="relative flex h-10 w-10 items-center justify-center rounded-xl text-xs font-bold tabular-nums ring-1 transition-all duration-150 active:scale-95"
				:class="[
					x.seq === q.seq ? 'ring-2 ring-indigo-500 ring-offset-2 ring-offset-white' : 'ring-slate-200',
					x.selected_option
						? 'bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow-xs'
						: x.locked
							? 'bg-slate-100 text-slate-400'
							: 'bg-white text-facade-700 hover:ring-indigo-300',
				]"
				:aria-label="`Question ${x.seq}${x.selected_option ? ', answered' : ''}${x.locked ? ', time over' : ''}`"
				:aria-current="x.seq === q.seq ? 'step' : undefined"
				@click="show(x.seq)"
			>
				{{ x.seq }}
				<Lock v-if="x.locked && !x.selected_option" class="absolute -right-1 -top-1 h-3.5 w-3.5 rounded-full bg-slate-200 p-0.5 text-slate-600" />
			</button>
		</nav>

		<!-- Question Box -->
		<section class="panel p-6 sm:p-7 shadow-card" :aria-labelledby="`q-${q.seq}`">
			<div class="mb-4 flex items-center justify-between gap-3 text-xs text-facade-500 border-b border-slate-100 pb-3">
				<span class="font-bold text-action-600">Question {{ q.seq }} of {{ total }} • {{ q.marks }} {{ q.marks === 1 ? "mark" : "marks" }}</span>
				<span v-if="q.locked" class="flex items-center gap-1 font-bold text-rose-600"><Lock class="h-3.5 w-3.5" /> Question time expired</span>
				<span v-else-if="questionLeft !== null" class="flex items-center gap-1 font-bold" :class="questionLeft < 10 ? 'text-rose-600 animate-pulse' : 'text-slate-600'">
					<Clock class="h-3.5 w-3.5" /> {{ clock(questionLeft) }} remaining
				</span>
			</div>

			<h2 :id="`q-${q.seq}`" class="whitespace-pre-line text-base font-bold leading-relaxed text-facade-800 sm:text-lg">
				{{ q.question }}
			</h2>

			<div role="radiogroup" :aria-labelledby="`q-${q.seq}`" class="mt-6 space-y-3">
				<button
					v-for="o in OPTIONS"
					:key="o"
					type="button"
					role="radio"
					:aria-checked="q.selected_option === o"
					:disabled="q.locked"
					class="group flex min-h-12 w-full items-center gap-3.5 rounded-xl px-4 py-3 text-left text-sm ring-1 ring-inset transition-all disabled:cursor-not-allowed"
					:class="
						q.selected_option === o
							? 'bg-indigo-50/80 ring-2 ring-action-500 shadow-xs'
							: 'bg-white ring-slate-200 enabled:hover:bg-slate-50 enabled:hover:ring-slate-300'
					"
					@click="choose(o)"
				>
					<span
						class="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-xs font-bold transition-colors"
						:class="q.selected_option === o ? 'bg-gradient-to-r from-indigo-600 to-violet-600 text-white shadow-xs' : 'bg-slate-100 text-slate-600 group-hover:bg-slate-200'"
					>
						<Check v-if="q.selected_option === o" class="h-4 w-4" /><template v-else>{{ o }}</template>
					</span>
					<span class="flex-1 font-medium text-facade-800">{{ q.options[o] }}</span>
				</button>
			</div>

			<p class="mt-3.5 h-4 text-2xs font-bold text-action-600" aria-live="polite">
				{{ saving ? "Saving response..." : q.selected_option ? "✓ Answer saved" : "" }}
			</p>
		</section>

		<div class="flex items-center gap-3">
			<AppButton variant="secondary" :disabled="q.seq <= 1" @click="show(q.seq - 1)">Previous</AppButton>
			<AppButton v-if="q.seq < total" variant="secondary" @click="show(q.seq + 1)">Next</AppButton>
			<AppButton class="ml-auto" :disabled="!canSubmit" :title="canSubmit ? undefined : 'Answer every question to submit'" @click="submit()">Submit Test</AppButton>
		</div>
		<p v-if="!canSubmit" class="text-right text-2xs font-semibold text-facade-500">
			Answer all questions to submit • {{ pending.length }} left
		</p>
	</div>
</template>
