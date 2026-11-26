<script setup lang="ts">
import { Search } from "lucide-vue-next"
import { computed, ref } from "vue"

import { mistakeOptions, recordMistake } from "@/api/epms"
import type { Mistake, MistakeOptions } from "@/api/types"
import AppButton from "@/components/ui/AppButton.vue"
import AudioField from "@/components/ui/AudioField.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import PhotoField from "@/components/ui/PhotoField.vue"
import { points as fmtPoints } from "@/lib/format"
import { requestId } from "@/lib/useLoad"
import { useToast } from "@/stores/toast"

const props = defineProps<{ employee?: string }>()
const emit = defineEmits<{ saved: [m: Mistake] }>()
const toast = useToast()

const opts = ref<MistakeOptions | null>(null)
const loadError = ref("")
mistakeOptions()
	.then((o) => (opts.value = o))
	.catch((e) => (loadError.value = (e as Error).message))

const today = new Date()
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
const hhmm = (d: Date) => `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`
const form = ref({
	employee: props.employee || "",
	mistake: "",
	date: iso(today),
	time: hhmm(today),
	identifiedBy: "",
})
const who = ref("")
const photo = ref<File | null>(null)
const ackAudio = ref<File | null>(null)
const busy = ref(false)
let rid = requestId()

const people = computed(() => {
	const q = who.value.trim().toLowerCase()
	const list = opts.value?.employees ?? []
	return q ? list.filter((e) => e.employee_name.toLowerCase().includes(q) || e.name.toLowerCase().includes(q)) : list
})

const chosen = computed(() => opts.value?.employees.find((e) => e.name === form.value.employee))
const category = ref("")
function onCategoryChange() {
	if (master.value && category.value && master.value.category !== category.value) clearMistake()
}
const mistakeQuery = ref("")
const mistakeOpen = ref(false)
let mistakeBlurTimer: ReturnType<typeof setTimeout> | undefined
function openMistakes() {
	clearTimeout(mistakeBlurTimer)
	mistakeOpen.value = true
}
function closeMistakesSoon() {
	mistakeBlurTimer = setTimeout(() => (mistakeOpen.value = false), 150)
}
const filteredMistakes = computed(() => {
	const q = mistakeQuery.value.trim().toLowerCase()
	const all = opts.value?.mistakes ?? []
	const list = category.value ? all.filter((m) => m.category === category.value) : all
	return q
		? list.filter(
				(m) =>
					(m.mistake_name && m.mistake_name.toLowerCase().includes(q)) ||
					m.name.toLowerCase().includes(q) ||
					(m.description && m.description.toLowerCase().includes(q)),
			)
		: list
})
const master = computed(() => opts.value?.mistakes.find((m) => m.name === form.value.mistake))

function selectMistake(m: NonNullable<MistakeOptions>["mistakes"][number]) {
	form.value.mistake = m.name
	category.value = m.category
	mistakeQuery.value = ""
	mistakeOpen.value = false
}

function clearMistake() {
	form.value.mistake = ""
	mistakeQuery.value = ""
}

function onMistakeSearchEnter() {
	if (filteredMistakes.value.length === 1) {
		selectMistake(filteredMistakes.value[0])
	}
}

function onStaffSearchEnter() {
	if (people.value.length === 1) {
		form.value.employee = people.value[0].name
		who.value = ""
	}
}

const problems = computed(() => {
	const f = form.value
	const p: string[] = []
	if (!f.employee) p.push("Choose the employee.")
	if (!f.mistake) p.push("Choose the mistake type.")
	if (!f.date) p.push("Enter the occurrence date.")
	if (!f.time) p.push("Enter the time.")
	if (!f.identifiedBy) p.push("Choose who identified the mistake.")
	if (!photo.value) p.push("Take a photo as proof.")
	if (!ackAudio.value) p.push("Record the staff member's acknowledgement audio.")
	return p
})

async function save() {
	if (problems.value.length || !photo.value || !ackAudio.value) return
	busy.value = true
	const f = form.value
	try {
		const m = await recordMistake(
			{
				employee: f.employee,
				mistake: f.mistake,
				mistake_date: f.date,
				mistake_time: f.time,
				identified_by: f.identifiedBy,
				request_id: rid,
			},
			photo.value,
			ackAudio.value,
		).promise
		rid = requestId()
		toast.success(`Recorded against ${m.employee_name}.`)
		emit("saved", m)
	} catch (e) {
		toast.error(e)
	} finally {
		busy.value = false
	}
}
</script>

<template>
	<p v-if="loadError" role="alert" class="rounded-xl bg-rose-50 p-4 text-sm font-semibold text-rose-700 ring-1 ring-rose-200">{{ loadError }}</p>
	<form v-else class="space-y-5" @submit.prevent="save">
		<div>
			<p class="label">Staff Member</p>
			<div v-if="chosen" class="flex items-center gap-3.5 rounded-xl bg-slate-50 p-3 ring-1 ring-inset ring-slate-200">
				<PersonPhoto :src="chosen.image" :name="chosen.employee_name" :size="40" />
				<span class="min-w-0 flex-1">
					<span class="block truncate text-sm font-bold text-facade-800">{{ chosen.employee_name }}</span>
					<span class="block truncate text-2xs text-facade-500">{{ chosen.designation || chosen.department }}</span>
				</span>
				<AppButton v-if="!employee" variant="ghost" size="sm" type="button" @click="form.employee = ''; who = ''">Change</AppButton>
			</div>
			<template v-else>
				<label class="relative block">
					<span class="sr-only">Search employees</span>
					<Search class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
					<input v-model="who" type="search" class="field pl-9" placeholder="Search staff by name or ID..." @keydown.enter.prevent="onStaffSearchEnter" />
				</label>
				<ul class="mt-2 max-h-56 divide-y divide-slate-100 overflow-y-auto rounded-xl bg-white shadow-xs ring-1 ring-inset ring-slate-200">
					<li v-for="e in people" :key="e.name">
						<button type="button" class="flex w-full items-center gap-3 px-3.5 py-2.5 text-left transition-colors hover:bg-slate-50" @click="form.employee = e.name">
							<PersonPhoto :src="e.image" :name="e.employee_name" :size="32" />
							<span class="min-w-0 flex-1"><span class="block truncate text-sm font-semibold text-facade-800">{{ e.employee_name }}</span><span class="block truncate text-2xs text-facade-500">{{ e.name }} • {{ e.department || "No dept" }}</span></span>
						</button>
					</li>
					<li v-if="opts && !people.length" class="px-4 py-3 text-sm text-facade-500">No staff match your search.</li>
				</ul>
			</template>
		</div>

		<div>
			<label class="label" for="rm-cat">Category</label>
			<select id="rm-cat" v-model="category" class="field" :disabled="!opts?.categories.length" @change="onCategoryChange">
				<option value="">All categories</option>
				<option v-for="c in opts?.categories ?? []" :key="c.name" :value="c.name">{{ c.name }}</option>
			</select>
		</div>

		<div>
			<label class="label" for="rm-mistake">Mistake Type</label>

			<div v-if="master" class="flex items-center gap-3.5 rounded-xl bg-slate-50 p-3 ring-1 ring-inset ring-slate-200">
				<div class="min-w-0 flex-1">
					<div class="flex items-center gap-2">
						<span class="block truncate text-sm font-bold text-facade-800">{{ master.mistake_name || master.name }}</span>
						<span class="inline-flex shrink-0 items-center rounded-md bg-rose-50 px-2 py-0.5 text-2xs font-bold text-rose-700 ring-1 ring-rose-200">
							{{ fmtPoints(master.default_points) }} {{ master.default_points === 1 ? "pt" : "pts" }}
						</span>
					</div>
					<span v-if="master.description" class="mt-0.5 block truncate text-2xs text-facade-500">{{ master.description }}</span>
				</div>
				<AppButton variant="ghost" size="sm" type="button" @click="clearMistake">Change</AppButton>
			</div>
			<template v-else>
				<div class="relative">
					<Search class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
					<input
						id="rm-mistake"
						v-model="mistakeQuery"
						type="search"
						class="field pl-9"
						placeholder="Search mistake type by name, code, or keyword..."
						@focus="openMistakes"
						@click="openMistakes"
						@input="openMistakes"
						@blur="closeMistakesSoon"
						@keydown.enter.prevent="onMistakeSearchEnter"
						@keydown.esc="mistakeOpen = false"
					/>
				</div>
				<ul v-if="mistakeOpen" @mousedown.prevent class="mt-2 max-h-52 divide-y divide-slate-100 overflow-y-auto rounded-xl bg-white shadow-xs ring-1 ring-inset ring-slate-200">
					<li v-for="m in filteredMistakes" :key="m.name">
						<button
							type="button"
							class="flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left transition-colors hover:bg-slate-50"
							@click="selectMistake(m)"
						>
							<div class="min-w-0 flex-1">
								<span class="block truncate text-sm font-semibold text-facade-800">{{ m.mistake_name || m.name }}</span>
								<span v-if="m.description" class="mt-0.5 block truncate text-2xs text-facade-500">{{ m.description }}</span>
							</div>
							<span class="shrink-0 rounded-md bg-rose-50 px-2 py-0.5 text-xs font-bold text-rose-700 ring-1 ring-rose-200">
								{{ fmtPoints(m.default_points) }} {{ m.default_points === 1 ? "pt" : "pts" }}
							</span>
						</button>
					</li>
					<li v-if="opts && !filteredMistakes.length" class="px-4 py-3 text-sm text-facade-500">
						{{ (opts?.mistakes.length ?? 0) === 0 ? "No mistake types exist yet. Configure them in ERP Mistake Master." : category && !mistakeQuery.trim() ? "No mistake types in this category." : "No mistake types match your search." }}
					</li>
				</ul>
			</template>
		</div>

		<div class="grid grid-cols-2 gap-4">
			<div><label class="label" for="rm-d">Date of Occurrence</label><input id="rm-d" v-model="form.date" type="date" class="field" :max="iso(today)" required /></div>
			<div><label class="label" for="rm-t">Time</label><input id="rm-t" v-model="form.time" type="time" class="field" required /></div>
		</div>

		<div>
			<label class="label" for="rm-idby">Identified by</label>
			<select id="rm-idby" v-model="form.identifiedBy" class="field" :disabled="!opts?.identifiers.length" required>
				<option value="" disabled>Select who identified it</option>
				<option v-for="e in opts?.identifiers ?? []" :key="e.name" :value="e.name">{{ e.employee_name }}{{ e.designation ? ` (${e.designation})` : "" }}</option>
			</select>
			<p v-if="opts && !opts.identifiers.length" class="mt-1 text-xs text-amber-700">No staff to choose yet. Pick the Posting Staff designations in Performance Management Settings.</p>
		</div>

		<PhotoField v-model="photo" label="Photo Proof" />
		<AudioField v-model="ackAudio" label="Acknowledgement Audio" hint="Record the staff member who made the mistake accepting it in their own voice." />

		<div v-if="master" class="rounded-xl bg-slate-50 p-4 ring-1 ring-slate-200">
			<p class="text-xs text-facade-700">Standard penalty: <span class="font-bold text-facade-900">{{ fmtPoints(master.default_points) }}</span> {{ master.default_points === 1 ? "point" : "points" }}.</p>
		</div>

		<ul v-if="problems.length && (form.employee || form.mistake)" class="space-y-1 rounded-xl bg-amber-50 p-3 text-xs font-medium text-amber-800">
			<li v-for="p in problems" :key="p">• {{ p }}</li>
		</ul>
		<AppButton type="submit" block size="lg" :loading="busy" :disabled="problems.length > 0">Record Mistake</AppButton>
	</form>
</template>
