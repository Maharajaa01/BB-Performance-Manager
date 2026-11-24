<script setup lang="ts">
import { ref, watch } from "vue"

import { teamMeetings } from "@/api/epms"
import type { Meeting } from "@/api/types"
import MeetingRow from "@/components/meetings/MeetingRow.vue"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import TabBar from "@/components/ui/TabBar.vue"

const view = ref("pending")
const level = ref("")
const mine = ref(true)
const rows = ref<Meeting[]>([])
const total = ref(0)
const counts = ref({ pending: 0, overdue: 0, unverified: 0 })
const loading = ref(true)
const error = ref("")

async function load(append = false) {
	loading.value = true
	error.value = ""
	try {
		const res = await teamMeetings({
			view: view.value === "all" ? undefined : view.value,
			escalation_level: level.value || undefined,
			responsible: mine.value ? "me" : undefined,
			start: append ? rows.value.length : 0,
		})
		rows.value = append ? [...rows.value, ...res.rows] : res.rows
		total.value = res.total
		counts.value = res.counts
	} catch (e) {
		error.value = (e as Error).message
	} finally {
		loading.value = false
	}
}
watch([view, level, mine], () => load(), { immediate: true })
</script>

<template>
	<div class="space-y-5">
		<header>
			<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Staff Performance Meetings</h1>
			<p class="mt-1 text-sm text-facade-500">Monitor and conduct escalation and coaching meetings for team members.</p>
		</header>

		<TabBar
			v-model="view"
			:tabs="[
				{ key: 'pending', label: 'Not held yet', count: counts.pending },
				{ key: 'overdue', label: 'Overdue', count: counts.overdue },
				{ key: 'unverified', label: 'To verify', count: counts.unverified },
				{ key: 'completed', label: 'Held' },
				{ key: 'all', label: 'All' },
			]"
		/>

		<div class="flex flex-wrap items-center gap-3">
			<label>
				<span class="sr-only">Level</span>
				<select v-model="level" class="field w-auto py-1.5 pr-8 text-xs font-semibold">
					<option value="">All escalation levels</option>
					<option>First-level</option>
					<option>Second-level</option>
					<option>Third-level</option>
				</select>
			</label>
			<label class="flex min-h-10 items-center gap-2 px-2 text-xs font-semibold text-facade-700 cursor-pointer">
				<input v-model="mine" type="checkbox" class="h-4 w-4 rounded accent-action-500" /> Only my responsibility
			</label>
		</div>

		<ErrorState v-if="error" :message="error" @retry="load()" />
		<div v-else-if="loading && !rows.length" class="space-y-2.5"><SkeletonBlock v-for="i in 4" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="!rows.length" class="panel"><EmptyState title="No meetings match your criteria" /></div>
		<template v-else>
			<ul class="panel divide-y divide-slate-100 overflow-hidden shadow-sm"><li v-for="m in rows" :key="m.name"><MeetingRow :m="m" show-employee /></li></ul>
			<div v-if="rows.length < total" class="text-center pt-2"><AppButton variant="ghost" size="sm" :loading="loading" @click="load(true)">Show more</AppButton></div>
		</template>
	</div>
</template>
