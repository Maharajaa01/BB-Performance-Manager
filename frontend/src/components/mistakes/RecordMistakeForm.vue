<script setup lang="ts">
import { ChevronRight, Search } from "lucide-vue-next"
import { computed, ref } from "vue"

import { mistakeOptions, recordMistake } from "@/api/epms"
import type { Mistake, MistakeOptions } from "@/api/types"
import AppButton from "@/components/ui/AppButton.vue"
import AudioField from "@/components/ui/AudioField.vue"
import MistakeTypePicker from "@/components/mistakes/MistakeTypePicker.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import PhotoField from "@/components/ui/PhotoField.vue"
import TimeField from "@/components/ui/TimeField.vue"
import { ACK_MAX_SECONDS, EXPLANATION_MAX_SECONDS } from "@/lib/acknowledgement"
import { points as fmtPoints } from "@/lib/format"
import { requestId } from "@/lib/useLoad"
import { useToast } from "@/stores/toast"

import { splitDescription } from "./mistakeLabel"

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
const explanationAudio = ref<File | null>(null)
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
const pickerOpen = ref(false)
const master = computed(() => opts.value?.mistakes.find((m) => m.name === form.value.mistake))
const masterLabel = computed(() => splitDescription(master.value?.description))

function selectMistake(m: NonNullable<MistakeOptions>["mistakes"][number]) {
	form.value.mistake = m.name
	category.value = m.category
}

function clearMistake() {
	form.value.mistake = ""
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
	if (!explanationAudio.value) p.push("Record the mistake explanation audio.")
	if (!ackAudio.value) p.push("Record the staff member's acknowledgement audio.")
	return p
})

async function save() {
	if (problems.value.length || !explanationAudio.value || !ackAudio.value) return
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
			explanationAudio.value,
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
			<p id="rm-mistake-label" class="label">Mistake Type</p>
			<button
				type="button"
				aria-labelledby="rm-mistake-label"
				class="flex w-full items-center gap-3.5 rounded-xl p-3 text-left ring-1 ring-inset transition-colors"
				:class="master ? 'bg-slate-50 ring-slate-200 hover:bg-slate-100' : 'bg-white ring-slate-300 hover:bg-slate-50'"
				:disabled="!opts"
				@click="pickerOpen = true"
			>
				<template v-if="master">
					<span class="flex h-7 w-9 shrink-0 items-center justify-center self-start rounded-md bg-white text-xs font-bold tabular-nums text-facade-700 ring-1 ring-slate-200">
						{{ masterLabel.no ?? "–" }}
					</span>
					<span class="min-w-0 flex-1">
						<span v-if="masterLabel.label" class="block break-words text-sm font-bold leading-7 text-facade-800">{{ masterLabel.label }}</span>
						<span class="block whitespace-normal break-words text-sm leading-relaxed text-facade-600">{{ master.mistake_name || master.name }}</span>
						<span class="mt-1.5 inline-flex items-center rounded-md bg-rose-50 px-2 py-0.5 text-2xs font-bold text-rose-700 ring-1 ring-rose-200">
							{{ fmtPoints(master.default_points) }} {{ master.default_points === 1 ? "pt" : "pts" }}
						</span>
					</span>
				</template>
				<span v-else class="flex min-w-0 flex-1 items-center gap-2 text-sm text-slate-400">
					<Search class="h-4 w-4 shrink-0" />
					{{ opts ? "Tap to select mistake type..." : "Loading mistake types..." }}
				</span>
				<span v-if="master" class="shrink-0 self-start pt-1 text-xs font-semibold text-facade-600">Change</span>
				<ChevronRight v-else class="h-4 w-4 shrink-0 text-slate-400" />
			</button>
			<MistakeTypePicker
				v-model:category="category"
				:open="pickerOpen"
				:mistakes="opts?.mistakes ?? []"
				:categories="opts?.categories ?? []"
				:selected="form.mistake"
				@select="selectMistake"
				@close="pickerOpen = false"
			/>
		</div>

		<div class="grid grid-cols-2 gap-4">
			<div><label class="label" for="rm-d">Date of Occurrence</label><input id="rm-d" v-model="form.date" type="date" class="field" :max="iso(today)" required /></div>
			<div><label class="label" for="rm-t">Time</label><TimeField id="rm-t" v-model="form.time" /></div>
		</div>

		<div>
			<label class="label" for="rm-idby">Identified by</label>
			<select id="rm-idby" v-model="form.identifiedBy" class="field" :disabled="!opts?.identifiers.length" required>
				<option value="" disabled>Select who identified it</option>
				<option v-for="e in opts?.identifiers ?? []" :key="e.name" :value="e.name">{{ e.employee_name }}{{ e.designation ? ` (${e.designation})` : "" }}</option>
			</select>
			<p v-if="opts && !opts.identifiers.length" class="mt-1 text-xs text-amber-700">No staff to choose yet. Pick the Posting Staff designations in Performance Management Settings.</p>
		</div>

		<PhotoField v-model="photo" label="Photo Proof (optional)" />
		<AudioField v-model="explanationAudio" :max-seconds="EXPLANATION_MAX_SECONDS" label="Mistake Explanation Audio" hint="Explain what happened in your own voice." />
		<AudioField v-model="ackAudio" :max-seconds="ACK_MAX_SECONDS" label="Acknowledgement Audio" hint="Record the staff member who made the mistake accepting it in their own voice." />

		<div v-if="master" class="rounded-xl bg-slate-50 p-4 ring-1 ring-slate-200">
			<p class="text-xs text-facade-700">Standard penalty: <span class="font-bold text-facade-900">{{ fmtPoints(master.default_points) }}</span> {{ master.default_points === 1 ? "point" : "points" }}.</p>
		</div>

		<ul v-if="problems.length && (form.employee || form.mistake)" class="space-y-1 rounded-xl bg-amber-50 p-3 text-xs font-medium text-amber-800">
			<li v-for="p in problems" :key="p">• {{ p }}</li>
		</ul>
		<AppButton type="submit" block size="lg" :loading="busy" :disabled="problems.length > 0">Record Mistake</AppButton>
	</form>
</template>
