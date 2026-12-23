<script setup lang="ts">
import { Plus, RotateCcw, Search } from "lucide-vue-next"
import { computed, onBeforeUnmount, ref, watch } from "vue"

import { allocateTest, allocations, mistakeOptions, papers } from "@/api/epms"
import type { ExamListRow, MistakeOptions } from "@/api/types"
import RetestDialog from "@/components/exams/RetestDialog.vue"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import SheetDialog from "@/components/ui/SheetDialog.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import TimeField from "@/components/ui/TimeField.vue"
import { dateTime, points as fmtPoints } from "@/lib/format"
import { useToast } from "@/stores/toast"

const toast = useToast()

// ---------------------------------------------------------------- list
const RETEST_DUE = "Retest Due"
const status = ref("")
const rows = ref<ExamListRow[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref("")
async function load(append = false) {
	loading.value = true
	error.value = ""
	try {
		const due = status.value === RETEST_DUE
		const res = await allocations({
			status: due ? undefined : status.value || undefined,
			retest_due: due ? 1 : undefined,
			start: append ? rows.value.length : 0,
		})
		rows.value = append ? [...rows.value, ...res.rows] : res.rows
		total.value = res.total
	} catch (e) {
		error.value = (e as Error).message
	} finally {
		loading.value = false
	}
}
watch(status, () => load(), { immediate: true })

// ---------------------------------------------------------------- retest
const retestFor = ref<ExamListRow | null>(null)

// ---------------------------------------------------------------- allocate
const open = ref(false)
const paperList = ref<Awaited<ReturnType<typeof papers>>>([])
const people = ref<MistakeOptions["employees"]>([])
const who = ref("")
const busy = ref(false)
const result = ref<Awaited<ReturnType<typeof allocateTest>> | null>(null)
const pad = (n: number) => String(n).padStart(2, "0")
const d = new Date()
const form = ref({
	paper: "",
	employees: [] as string[],
	date: `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`,
	start: "10:00",
	end: "11:00",
	duration: 30,
	questionSeconds: 0,
	passing: 0,
	randomize: true,
	open24h: false,
})
const paper = computed(() => paperList.value.find((p) => p.name === form.value.paper))

// 24-hour preview: opens now, closes 24 hours later. Ticks each minute so it stays right while the dialog is open.
const now = ref(new Date())
const clock = setInterval(() => (now.value = new Date()), 30_000)
onBeforeUnmount(() => clearInterval(clock))
const stamp = (t: Date) =>
	`${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())} ${pad(t.getHours())}:${pad(t.getMinutes())}:00`
const preview24 = computed(() => {
	const s = new Date(now.value)
	s.setSeconds(0, 0)
	return { start: stamp(s), end: stamp(new Date(s.getTime() + 24 * 3600 * 1000)) }
})
watch(paper, (p) => {
	if (p?.default_duration_minutes) form.value.duration = p.default_duration_minutes
})

function startAllocate() {
	result.value = null
	open.value = true
	papers()
		.then((p) => (paperList.value = p))
		.catch((e) => toast.error(e))
	mistakeOptions()
		.then((o) => (people.value = o.employees))
		.catch((e) => toast.error(e))
}
const shown = computed(() => {
	const q = who.value.trim().toLowerCase()
	return q ? people.value.filter((e) => e.employee_name.toLowerCase().includes(q) || e.name.toLowerCase().includes(q)) : people.value
})
function toggleAll() {
	const s = shown.value.map((e) => e.name)
	const all = s.every((id) => form.value.employees.includes(id))
	form.value.employees = all ? form.value.employees.filter((id) => !s.includes(id)) : Array.from(new Set([...form.value.employees, ...s]))
}
const ready = computed(
	() => form.value.paper && form.value.employees.length && (form.value.open24h || (form.value.date && form.value.start && form.value.end)),
)
async function allocate() {
	if (!ready.value) return
	busy.value = true
	try {
		const f = form.value
		result.value = await allocateTest({
			paper: f.paper,
			employees: f.employees,
			test_date: f.date,
			start_time: f.start,
			end_time: f.end,
			duration_minutes: f.duration,
			question_seconds: f.questionSeconds || 0,
			passing_marks: f.passing,
			randomize: f.randomize ? 1 : 0,
			open_24_hours: f.open24h ? 1 : 0,
		})
		toast.success(`Allocated to ${result.value.created.length} employees.`)
		form.value.employees = []
		load()
	} catch (e) {
		toast.error(e)
	} finally {
		busy.value = false
	}
}
</script>

<template>
	<div class="space-y-5">
		<header class="flex flex-wrap items-center justify-between gap-4">
			<div>
				<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">GK Test Allocations</h1>
				<p class="mt-1 text-sm text-facade-500">Schedule assessments, allocate question papers, and view employee scores.</p>
			</div>
			<AppButton class="ml-auto" @click="startAllocate"><Plus class="h-4 w-4" /> Allocate Test</AppButton>
		</header>

		<label class="block max-w-xs">
			<span class="sr-only">Status</span>
			<select v-model="status" class="field py-1.5 text-xs font-semibold">
				<option value="">All statuses</option>
				<option>Scheduled</option>
				<option>In Progress</option>
				<option>Submitted</option>
				<option>Missed</option>
				<option>Cancelled</option>
				<option :value="RETEST_DUE">Retest due</option>
			</select>
		</label>

		<ErrorState v-if="error" :message="error" @retry="load()" />
		<div v-else-if="loading && !rows.length" class="space-y-2.5"><SkeletonBlock v-for="i in 4" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="!rows.length" class="panel">
			<EmptyState title="No test allocations found" body="Create questions and papers in the ERP, then allocate here." />
		</div>
		<template v-else>
			<ul class="panel divide-y divide-slate-100 overflow-hidden shadow-sm">
				<li v-for="t in rows" :key="t.name" class="flex items-center">
					<RouterLink :to="t.status === 'Submitted' ? `/exams/${t.name}` : ''" class="group flex min-w-0 flex-1 items-center gap-3.5 p-4 transition-colors" :class="t.status === 'Submitted' ? 'hover:bg-slate-50' : 'cursor-default'">
						<span class="min-w-0 flex-1">
							<span class="block truncate text-sm font-bold text-facade-800" :class="t.status === 'Submitted' ? 'group-hover:text-action-600 transition-colors' : ''">
								{{ t.employee_name }}: {{ t.paper }}
							</span>
							<span class="block truncate text-2xs text-facade-500">
								<span v-if="t.attempt_no > 1" class="font-bold text-amber-700">Retest {{ t.attempt_no - 1 }} • </span>{{ dateTime(t.window_start) }} to {{ dateTime(t.window_end) }}
							</span>
						</span>
						<span v-if="t.status === 'Submitted'" class="text-xs font-bold text-facade-700">
							<span class="figure text-sm text-action-600">{{ fmtPoints(t.marks_obtained) }}</span>/{{ fmtPoints(t.total_marks) }}
						</span>
						<StatusPill :status="t.status === 'Submitted' ? t.result : t.status" />
					</RouterLink>
					<div v-if="t.retest_due" class="pr-4">
						<AppButton size="sm" variant="secondary" @click="retestFor = t"><RotateCcw class="h-3.5 w-3.5" /> Retest</AppButton>
					</div>
				</li>
			</ul>
			<div v-if="rows.length < total" class="text-center pt-2"><AppButton variant="ghost" size="sm" :loading="loading" @click="load(true)">Show more</AppButton></div>
		</template>

		<RetestDialog :open="!!retestFor" :test="retestFor" @close="retestFor = null" @scheduled="load()" />

		<!-- Allocate Dialog -->
		<SheetDialog :open="open" title="Allocate GK Test to Staff" @close="open = false">
			<div v-if="result" class="mb-5 rounded-xl bg-slate-50 p-4 text-xs font-medium text-facade-700 ring-1 ring-slate-200">
				<p class="font-bold text-facade-800">{{ result.created.length }} allocated successfully, {{ result.skipped.length }} skipped.</p>
				<p v-if="result.created.length" class="mt-2 rounded-lg bg-white px-3 py-2 ring-1 ring-slate-200">
					Tell your staff: the test is open from <strong class="text-facade-800">{{ dateTime(result.window_start) }}</strong>
					and closes at <strong class="text-facade-800">{{ dateTime(result.window_end) }}</strong>.
				</p>
				<ul v-if="result.skipped.length" class="mt-2 space-y-1 text-slate-500">
					<li v-for="s in result.skipped" :key="s.employee">{{ result.names[s.employee] || s.employee }}: {{ s.reason }}</li>
				</ul>
			</div>
			<div class="space-y-4">
				<div>
					<label class="label" for="al-p">Question Paper</label>
					<select id="al-p" v-model="form.paper" class="field">
						<option value="" disabled>Choose a paper</option>
						<option v-for="p in paperList" :key="p.name" :value="p.name">{{ p.name }} ({{ p.total_questions }} questions, {{ fmtPoints(p.total_marks) }} marks)</option>
					</select>
					<p v-if="!paperList.length" class="mt-1 text-2xs text-facade-500">No active papers found. <a href="/app/gk-question-paper/new" class="link">Create one in ERP</a>.</p>
				</div>
				<div>
					<div class="mb-1.5 flex items-center justify-between">
						<p class="label mb-0">Select Staff ({{ form.employees.length }} chosen)</p>
						<button type="button" class="text-xs font-bold text-action-600 hover:underline" @click="toggleAll">{{ shown.every((e) => form.employees.includes(e.name)) ? "Clear all" : "Select all shown" }}</button>
					</div>
					<label class="relative block">
						<span class="sr-only">Search employees</span>
						<Search class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
						<input v-model="who" type="search" class="field pl-9 text-xs" placeholder="Search staff by name or ID..." />
					</label>
					<ul class="mt-2 max-h-52 divide-y divide-slate-100 overflow-y-auto rounded-xl bg-white shadow-xs ring-1 ring-inset ring-slate-200">
						<li v-for="e in shown" :key="e.name">
							<label class="flex cursor-pointer items-center gap-3 px-3.5 py-2 hover:bg-slate-50 transition-colors">
								<input v-model="form.employees" type="checkbox" :value="e.name" class="h-4 w-4 rounded accent-action-500" />
								<PersonPhoto :src="e.image" :name="e.employee_name" :size="28" />
								<span class="min-w-0 flex-1 truncate text-xs font-semibold text-facade-800">{{ e.employee_name }}</span>
							</label>
						</li>
					</ul>
				</div>
				<label class="flex items-center gap-2 text-xs font-semibold text-facade-700 cursor-pointer">
					<input v-model="form.open24h" type="checkbox" class="h-4 w-4 rounded accent-action-500" /> Open for 24 hours from allocation
				</label>
				<div v-if="form.open24h" class="-mt-2 rounded-xl bg-slate-50 px-3.5 py-2.5 text-xs text-facade-700 ring-1 ring-slate-200">
					<p>Opens: <strong class="text-facade-800">{{ dateTime(preview24.start) }}</strong> (as soon as you allocate)</p>
					<p class="mt-0.5">Closes: <strong class="text-facade-800">{{ dateTime(preview24.end) }}</strong></p>
					<p class="mt-1 text-2xs text-facade-500">Let your staff know this window. The exact times are confirmed after you allocate.</p>
				</div>
				<div v-else class="grid grid-cols-2 gap-3 sm:grid-cols-3">
					<div class="col-span-2 sm:col-span-1"><label class="label" for="al-d">Date</label><input id="al-d" v-model="form.date" type="date" class="field text-xs" /></div>
					<div><label class="label" for="al-s">Opens At</label><TimeField id="al-s" v-model="form.start" class="text-xs" /></div>
					<div><label class="label" for="al-e">Closes At</label><TimeField id="al-e" v-model="form.end" class="text-xs" /></div>
				</div>
				<div class="grid grid-cols-3 gap-3">
					<div><label class="label" for="al-du">Duration (min)</label><input id="al-du" v-model.number="form.duration" type="number" min="1" class="field text-xs" /></div>
					<div><label class="label" for="al-q">Secs / Question</label><input id="al-q" v-model.number="form.questionSeconds" type="number" min="0" class="field text-xs" /></div>
					<div><label class="label" for="al-pm">Pass Marks</label><input id="al-pm" v-model.number="form.passing" type="number" min="0" step="0.5" class="field text-xs" /></div>
				</div>
				<label class="flex items-center gap-2 text-xs font-semibold text-facade-700 cursor-pointer">
					<input v-model="form.randomize" type="checkbox" class="h-4 w-4 rounded accent-action-500" /> Randomize question order per employee
				</label>
			</div>
			<template #footer><AppButton block :loading="busy" :disabled="!ready" @click="allocate">Allocate to {{ form.employees.length || "" }} {{ form.employees.length === 1 ? "Employee" : "Employees" }}</AppButton></template>
		</SheetDialog>
	</div>
</template>
