<script setup lang="ts">
import { Search } from "lucide-vue-next"
import { ref, watch } from "vue"

import { myMistakes } from "@/api/epms"
import type { Mistake } from "@/api/types"
import MistakeRow from "@/components/mistakes/MistakeRow.vue"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import TabBar from "@/components/ui/TabBar.vue"

const tab = ref("Pending")
const rows = ref<Mistake[]>([])
const total = ref(0)
const pending = ref(0)
const loading = ref(true)
const error = ref("")
const search = ref("")
let seq = 0

async function load(append = false) {
	const req = ++seq
	loading.value = true
	error.value = ""
	try {
		const res = await myMistakes({ status: tab.value === "All" ? undefined : tab.value, search: search.value.trim() || undefined, start: append ? rows.value.length : 0 })
		if (req !== seq) return
		rows.value = append ? [...rows.value, ...res.rows] : res.rows
		total.value = res.total
		pending.value = res.pending
	} catch (e) {
		if (req === seq) error.value = (e as Error).message
	} finally {
		if (req === seq) loading.value = false
	}
}
watch(tab, () => load(), { immediate: true })
let searchTimer = 0
watch(search, () => {
	window.clearTimeout(searchTimer)
	searchTimer = window.setTimeout(() => load(), 250)
})
</script>

<template>
	<div class="space-y-5">
		<header class="flex flex-wrap items-center justify-between gap-3">
			<div>
				<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Mistake Logs & Responses</h1>
				<p class="mt-1 text-sm text-facade-500">Review, acknowledge, or raise disputes on recorded errors.</p>
			</div>
			<TabBar
				v-model="tab"
				:tabs="[
					{ key: 'Pending', label: 'To respond', count: pending },
					{ key: 'All', label: 'All' },
					{ key: 'Disputed', label: 'Disputed' },
					{ key: 'Cancelled', label: 'Cancelled' },
				]"
			/>
		</header>

		<p v-if="tab === 'Pending' && pending" class="text-xs text-facade-500">
			💡 Review each mistake before its response deadline. If you do not respond, it will be automatically acknowledged.
		</p>

		<label class="relative block max-w-sm">
			<span class="sr-only">Search mistakes</span>
			<Search class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
			<input v-model="search" type="search" class="field pl-9 text-xs" placeholder="Search by title, category, or description..." />
		</label>

		<ErrorState v-if="error" :message="error" @retry="load()" />
		<div v-else-if="loading && !rows.length" class="space-y-2.5"><SkeletonBlock v-for="i in 4" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="!rows.length" class="panel">
			<EmptyState :title="search.trim() ? 'No matching mistakes' : tab === 'Pending' ? 'All clear!' : 'No entries found'" :body="search.trim() ? 'Try a different search term.' : tab === 'Pending' ? 'You have no pending mistakes requiring your response.' : ''" />
		</div>
		<template v-else>
			<ul class="space-y-2.5">
				<li v-for="(m, i) in rows" :key="m.name"><MistakeRow :m="m" :sno="i + 1" /></li>
			</ul>
			<div v-if="rows.length < total" class="text-center pt-2">
				<AppButton variant="ghost" size="sm" :loading="loading" @click="load(true)">Show more</AppButton>
			</div>
		</template>
	</div>
</template>
