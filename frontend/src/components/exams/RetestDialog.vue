<script setup lang="ts">
import { ref, watch } from "vue"

import { papers, scheduleRetest } from "@/api/epms"
import AppButton from "@/components/ui/AppButton.vue"
import SheetDialog from "@/components/ui/SheetDialog.vue"
import TimeField from "@/components/ui/TimeField.vue"
import { points as fmtPoints } from "@/lib/format"
import { useToast } from "@/stores/toast"

/** Schedule the retest for one failed test. Empty fields repeat the failed test's settings. */
const props = defineProps<{
	open: boolean
	test: { name: string; paper: string; employee_name: string; duration_minutes?: number; passing_marks?: number } | null
}>()
const emit = defineEmits<{ close: []; scheduled: [name: string] }>()
const toast = useToast()

const pad = (n: number) => String(n).padStart(2, "0")
function tomorrow() {
	const d = new Date()
	d.setDate(d.getDate() + 1)
	return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
const blank = () => ({ paper: "", date: tomorrow(), start: "10:00", end: "11:00", duration: null as number | null, passing: null as number | null })
const form = ref(blank())
const paperList = ref<Awaited<ReturnType<typeof papers>>>([])
const busy = ref(false)

watch(
	() => props.open,
	(open) => {
		if (!open) return
		form.value = blank()
		if (!paperList.value.length)
			papers()
				.then((p) => (paperList.value = p))
				.catch((e) => toast.error(e))
	},
)

async function save() {
	if (!props.test) return
	busy.value = true
	try {
		const f = form.value
		const res = await scheduleRetest({
			name: props.test.name,
			test_date: f.date,
			start_time: f.start,
			end_time: f.end,
			duration_minutes: f.duration || undefined,
			passing_marks: f.passing || undefined,
			paper: f.paper || undefined,
		})
		toast.success(`Retest scheduled for ${props.test.employee_name}.`)
		emit("scheduled", res.name)
		emit("close")
	} catch (e) {
		toast.error(e)
	} finally {
		busy.value = false
	}
}
</script>

<template>
	<SheetDialog :open="open" title="Schedule Retest" @close="emit('close')">
		<div v-if="test" class="space-y-4">
			<p class="rounded-xl bg-rose-50 p-3 text-xs font-medium text-rose-800 ring-1 ring-rose-200">
				{{ test.employee_name }} failed <strong>{{ test.paper }}</strong> and must take a retest. Question order is shuffled.
			</p>
			<div>
				<label class="label" for="rt-p">Question Paper</label>
				<select id="rt-p" v-model="form.paper" class="field">
					<option value="">Same paper ({{ test.paper }})</option>
					<option v-for="p in paperList.filter((x) => x.name !== test?.paper)" :key="p.name" :value="p.name">
						{{ p.name }} ({{ p.total_questions }} questions, {{ fmtPoints(p.total_marks) }} marks)
					</option>
				</select>
			</div>
			<div class="grid grid-cols-2 gap-3 sm:grid-cols-3">
				<div class="col-span-2 sm:col-span-1"><label class="label" for="rt-d">Date</label><input id="rt-d" v-model="form.date" type="date" class="field text-xs" /></div>
				<div><label class="label" for="rt-s">Opens At</label><TimeField id="rt-s" v-model="form.start" class="text-xs" /></div>
				<div><label class="label" for="rt-e">Closes At</label><TimeField id="rt-e" v-model="form.end" class="text-xs" /></div>
			</div>
			<div class="grid grid-cols-2 gap-3">
				<div>
					<label class="label" for="rt-du">Duration (min)</label>
					<input id="rt-du" v-model.number="form.duration" type="number" min="1" class="field text-xs" :placeholder="test.duration_minutes ? `${test.duration_minutes} (same)` : 'Same as before'" />
				</div>
				<div>
					<label class="label" for="rt-pm">Pass Marks</label>
					<input
						id="rt-pm"
						v-model.number="form.passing"
						type="number"
						min="0"
						step="0.5"
						class="field text-xs"
						:placeholder="form.paper ? 'Required for a new paper' : test.passing_marks ? `${fmtPoints(test.passing_marks)} (same)` : 'Same as before'"
					/>
				</div>
			</div>
		</div>
		<template #footer><AppButton block :loading="busy" :disabled="!form.date || !form.start || !form.end" @click="save">Schedule Retest</AppButton></template>
	</SheetDialog>
</template>
