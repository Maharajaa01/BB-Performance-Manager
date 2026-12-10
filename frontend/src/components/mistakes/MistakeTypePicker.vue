<script setup lang="ts">
import { Check, Search, X } from "lucide-vue-next"
import { computed, nextTick, ref, watch } from "vue"

import type { MistakeOptions } from "@/api/types"
import { points as fmtPoints } from "@/lib/format"

import { splitDescription } from "./mistakeLabel"

type MistakeRow = MistakeOptions["mistakes"][number]

/**
 * Full-screen picker for mistake types. Shows the complete name and description
 * of every type (no truncation) and closes as soon as one is chosen.
 * Escape is handled here and stopped, so a parent SheetDialog stays open.
 */
const props = defineProps<{
	open: boolean
	mistakes: MistakeRow[]
	categories: MistakeOptions["categories"]
	selected?: string
}>()
const category = defineModel<string>("category", { default: "" })
const emit = defineEmits<{ close: []; select: [m: MistakeRow] }>()

const query = ref("")
const searchEl = ref<HTMLInputElement | null>(null)

watch(
	() => props.open,
	async (open) => {
		if (!open) return
		query.value = ""
		await nextTick()
		searchEl.value?.focus()
	},
)

const parse = (m: MistakeRow) => splitDescription(m.description)
const byNumber = (a: MistakeRow, b: MistakeRow) => {
	const x = parse(a).no ?? Number.MAX_SAFE_INTEGER
	const y = parse(b).no ?? Number.MAX_SAFE_INTEGER
	return x - y || (a.description || a.name).localeCompare(b.description || b.name)
}

/** Category sections (numbers restart per category), each sorted by its number. */
const groups = computed(() => {
	const q = query.value.trim().toLowerCase()
	const match = (m: MistakeRow) =>
		!q ||
		(m.mistake_name && m.mistake_name.toLowerCase().includes(q)) ||
		m.name.toLowerCase().includes(q) ||
		(m.description && m.description.toLowerCase().includes(q))
	const names = category.value ? [category.value] : props.categories.map((c) => c.name)
	return names
		.map((name) => ({ name, rows: props.mistakes.filter((m) => m.category === name && match(m)).sort(byNumber) }))
		.filter((g) => g.rows.length)
})
const filtered = computed(() => groups.value.flatMap((g) => g.rows))

function choose(m: MistakeRow) {
	emit("select", m)
	emit("close")
}

function onKey(e: KeyboardEvent) {
	if (e.key === "Escape") {
		e.stopPropagation()
		emit("close")
	}
}

function onEnter() {
	if (filtered.value.length === 1) choose(filtered.value[0])
}
</script>

<template>
	<Teleport to="body">
		<div v-if="open" class="fixed inset-0 z-[55] flex items-stretch justify-center sm:items-center sm:p-6" @keydown="onKey">
			<div class="absolute inset-0 hidden bg-slate-900/50 backdrop-blur-xs sm:block" @click="emit('close')" />
			<div
				role="dialog"
				aria-modal="true"
				aria-label="Select Mistake Type"
				class="relative flex h-dvh w-full flex-col overflow-hidden bg-white pb-[env(safe-area-inset-bottom)] shadow-pop sm:h-[88dvh] sm:max-w-3xl sm:rounded-panel sm:ring-1 sm:ring-slate-200/80"
			>
				<div class="shrink-0 space-y-3 border-b border-slate-100 px-5 pb-4 pt-[max(1rem,env(safe-area-inset-top))]">
					<div class="flex items-center justify-between">
						<h2 class="text-base font-bold text-facade-800">Select Mistake Type</h2>
						<button type="button" class="-mr-2 rounded-control p-2 text-facade-400 hover:bg-slate-100 hover:text-facade-600" aria-label="Close" @click="emit('close')">
							<X class="h-5 w-5" />
						</button>
					</div>
					<label class="relative block">
						<span class="sr-only">Search mistake types</span>
						<Search class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
						<input
							ref="searchEl"
							v-model="query"
							type="search"
							class="field pl-9"
							placeholder="Search by name, code, or keyword..."
							@keydown.enter.prevent="onEnter"
						/>
					</label>
					<div v-if="categories.length" class="flex flex-wrap gap-2">
						<button
							type="button"
							class="shrink-0 rounded-full px-3 py-1.5 text-xs font-semibold ring-1 transition-colors"
							:class="!category ? 'bg-facade-800 text-white ring-facade-800' : 'bg-white text-facade-600 ring-slate-200 hover:bg-slate-50'"
							@click="category = ''"
						>
							All
						</button>
						<button
							v-for="c in categories"
							:key="c.name"
							type="button"
							class="shrink-0 rounded-full px-3 py-1.5 text-xs font-semibold ring-1 transition-colors"
							:class="category === c.name ? 'bg-facade-800 text-white ring-facade-800' : 'bg-white text-facade-600 ring-slate-200 hover:bg-slate-50'"
							@click="category = c.name"
						>
							{{ c.name }}
						</button>
					</div>
				</div>

				<div class="min-h-0 flex-1 overflow-y-auto">
					<section v-for="g in groups" :key="g.name">
						<h3 class="sticky top-0 z-10 border-b border-slate-100 bg-slate-50/95 px-5 py-2 text-2xs font-bold uppercase tracking-wide text-facade-500 backdrop-blur">
							{{ g.name }} <span class="font-semibold text-facade-400">· {{ g.rows.length }}</span>
						</h3>
						<ul class="divide-y divide-slate-100">
							<li v-for="m in g.rows" :key="m.name">
								<button
									type="button"
									class="grid w-full grid-cols-[2.25rem_1fr_4.5rem] items-start gap-x-3 px-5 py-3.5 text-left transition-colors hover:bg-slate-50"
									:class="m.name === selected ? 'bg-emerald-50/60' : ''"
									@click="choose(m)"
								>
									<span class="flex h-7 w-9 items-center justify-center rounded-md bg-slate-100 text-xs font-bold tabular-nums text-facade-700">
										{{ parse(m).no ?? "–" }}
									</span>
									<span class="min-w-0">
										<span v-if="parse(m).label" class="block break-words text-sm font-bold leading-7 text-facade-800">{{ parse(m).label }}</span>
										<span class="block whitespace-normal break-words text-sm leading-relaxed text-facade-600">{{ m.mistake_name || m.name }}</span>
									</span>
									<span class="flex flex-col items-end gap-1.5 pt-0.5">
										<span class="w-full rounded-md bg-rose-50 py-0.5 text-center text-xs font-bold tabular-nums text-rose-700 ring-1 ring-rose-200">
											{{ fmtPoints(m.default_points) }} {{ m.default_points === 1 ? "pt" : "pts" }}
										</span>
										<Check v-if="m.name === selected" class="h-4 w-4 text-emerald-600" />
									</span>
								</button>
							</li>
						</ul>
					</section>
					<p v-if="!filtered.length" class="px-5 py-6 text-center text-sm text-facade-500">
						{{ mistakes.length === 0 ? "No mistake types exist yet. Configure them in ERP Mistake Master." : category && !query.trim() ? "No mistake types in this category." : "No mistake types match your search." }}
					</p>
				</div>
			</div>
		</div>
	</Teleport>
</template>
