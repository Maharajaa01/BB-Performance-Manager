<script setup lang="ts">
import { computed } from "vue"

/**
 * 12-hour time picker (hour : minute AM/PM). The native <input type="time"> follows the
 * device locale and often shows a 24-hour clock; this always shows 12-hour.
 * v-model stays "HH:MM" in 24-hour form, which is what the server expects.
 */
const model = defineModel<string>({ default: "" })
defineProps<{ id?: string }>()

const pad = (n: number) => String(n).padStart(2, "0")
const HOURS = Array.from({ length: 12 }, (_, i) => i + 1)
const MINUTES = Array.from({ length: 60 }, (_, i) => pad(i))

const parts = computed(() => {
	const [h = 0, m = 0] = (model.value || "00:00").split(":").map(Number)
	return { hour: h % 12 || 12, minute: pad(m || 0), pm: h >= 12 }
})

function set(change: Partial<{ hour: number; minute: string; pm: boolean }>) {
	const p = { ...parts.value, ...change }
	model.value = `${pad((p.hour % 12) + (p.pm ? 12 : 0))}:${p.minute}`
}

const bare = "cursor-pointer appearance-none border-0 bg-transparent p-0 text-center font-semibold focus:outline-none"
</script>

<template>
	<div class="field flex items-center gap-1 px-2.5 focus-within:ring-2 focus-within:ring-action-500">
		<select :id="id" :value="parts.hour" :class="bare" aria-label="Hour" @change="set({ hour: Number(($event.target as HTMLSelectElement).value) })">
			<option v-for="h in HOURS" :key="h" :value="h">{{ h }}</option>
		</select>
		<span class="text-facade-400">:</span>
		<select :value="parts.minute" :class="bare" aria-label="Minute" @change="set({ minute: ($event.target as HTMLSelectElement).value })">
			<option v-for="m in MINUTES" :key="m" :value="m">{{ m }}</option>
		</select>
		<select :value="parts.pm ? 'PM' : 'AM'" :class="[bare, 'ml-auto text-action-600']" aria-label="AM or PM" @change="set({ pm: ($event.target as HTMLSelectElement).value === 'PM' })">
			<option value="AM">AM</option>
			<option value="PM">PM</option>
		</select>
	</div>
</template>
