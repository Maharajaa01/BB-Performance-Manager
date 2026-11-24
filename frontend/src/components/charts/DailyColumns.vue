<script setup lang="ts">
import { computed, ref } from "vue"

import { shortDate } from "@/lib/format"

/** Mistakes per day: columns with modern vibrant gradients, smooth rounded tops,
 * baseline, and interactive hover tooltip. */
const props = defineProps<{ points: { date: string; mistakes: number }[]; caption: string }>()
const H = 130
const max = computed(() => Math.max(1, ...props.points.map((p) => p.mistakes)))
const gridMax = computed(() => (max.value <= 4 ? max.value : Math.ceil(max.value / 2) * 2))
const active = ref<number | null>(null)
const tip = computed(() => (active.value === null ? null : props.points[active.value]))
</script>

<template>
	<figure class="relative pt-6">
		<figcaption class="sr-only">{{ caption }}</figcaption>
		<div class="flex items-end gap-[3px] sm:gap-1.5" :style="{ height: `${H}px` }" @mouseleave="active = null">
			<button
				v-for="(p, i) in points"
				:key="p.date"
				type="button"
				class="group relative flex h-full min-w-0 flex-1 items-end justify-center focus-visible:outline-offset-0"
				:aria-label="`${shortDate(p.date)}: ${p.mistakes} mistakes`"
				@mouseenter="active = i"
				@focus="active = i"
				@blur="active = null"
			>
				<span
					class="block w-full max-w-[24px] rounded-t-md transition-all duration-150"
					:class="[
						p.mistakes
							? 'bg-gradient-to-t from-indigo-600 to-violet-500 shadow-xs group-hover:from-indigo-500 group-hover:to-violet-400 group-hover:brightness-110'
							: 'bg-slate-200/70 group-hover:bg-slate-300',
						active === i ? 'scale-y-[1.03] ring-2 ring-indigo-400/50' : '',
					]"
					:style="{ height: p.mistakes ? `${Math.max(6, (p.mistakes / gridMax) * H)}px` : '3px' }"
				/>
			</button>
		</div>
		<div class="mt-2 flex justify-between border-t border-slate-200 pt-1.5 text-2xs font-semibold text-slate-400">
			<span>{{ shortDate(points[0]?.date) }}</span>
			<span>{{ shortDate(points[points.length - 1]?.date) }}</span>
		</div>
		<div
			v-if="tip"
			class="pointer-events-none absolute -top-3 left-1/2 -translate-x-1/2 -translate-y-full whitespace-nowrap rounded-xl bg-slate-900/95 px-3 py-1.5 text-2xs text-white shadow-pop backdrop-blur-md ring-1 ring-white/10"
		>
			<span class="font-bold text-indigo-300">{{ tip.mistakes }}</span> {{ tip.mistakes === 1 ? "mistake" : "mistakes" }} on <span class="font-medium text-slate-300">{{ shortDate(tip.date) }}</span>
		</div>
		<table class="sr-only">
			<caption>{{ caption }}</caption>
			<thead><tr><th>Date</th><th>Mistakes</th></tr></thead>
			<tbody><tr v-for="p in points" :key="p.date"><td>{{ p.date }}</td><td>{{ p.mistakes }}</td></tr></tbody>
		</table>
	</figure>
</template>
