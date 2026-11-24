<script setup lang="ts">
import { computed } from "vue"

/** Ranked horizontal bars: label, bar and figure on each row.
 * Uses vibrant gradient fills and sleek rounded pill tracks. */
const props = defineProps<{
	rows: { label: string; value: number; detail?: string }[]
	valueLabel: (v: number) => string
	caption: string
}>()
const max = computed(() => Math.max(1, ...props.rows.map((r) => r.value)))
</script>

<template>
	<figure>
		<figcaption class="sr-only">{{ caption }}</figcaption>
		<ul class="space-y-3.5">
			<li v-for="r in rows" :key="r.label" class="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 gap-y-1.5">
				<span class="truncate text-xs font-bold text-facade-800" :title="r.label">{{ r.label }}</span>
				<span class="text-xs tabular-nums text-facade-500">
					<span class="font-bold text-facade-800">{{ valueLabel(r.value) }}</span>
					<span v-if="r.detail" class="ml-1 font-normal text-slate-400">{{ r.detail }}</span>
				</span>
				<span class="col-span-2 h-2.5 overflow-hidden rounded-full bg-slate-100 ring-1 ring-inset ring-slate-200/50">
					<span
						class="block h-full rounded-full bg-gradient-to-r from-indigo-500 via-indigo-600 to-violet-500 transition-all duration-500"
						:style="{ width: `${Math.max(3, (r.value / max) * 100)}%` }"
					/>
				</span>
			</li>
		</ul>
	</figure>
</template>
