<script setup lang="ts">
import { ref, watch } from "vue"

import { verifyQueue } from "@/api/epms"
import type { WorklistEntry } from "@/api/types"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import WorklistRow from "@/components/worklists/WorklistRow.vue"

const frequency = ref("")
const rows = ref<WorklistEntry[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref("")
async function load(append = false) {
	loading.value = true
	error.value = ""
	try {
		const res = await verifyQueue({ frequency: frequency.value || undefined, start: append ? rows.value.length : 0 })
		rows.value = append ? [...rows.value, ...res.rows] : res.rows
		total.value = res.total
	} catch (e) {
		error.value = (e as Error).message
	} finally {
		loading.value = false
	}
}
watch(frequency, () => load(), { immediate: true })
</script>

<template>
	<div class="space-y-5">
		<header class="flex flex-wrap items-center justify-between gap-4">
			<div>
				<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Verify Staff Worklists</h1>
				<p class="mt-1 text-sm text-facade-500">Review task submissions and attached evidence from academy staff.</p>
			</div>
			<label class="ml-auto">
				<span class="sr-only">Frequency</span>
				<select v-model="frequency" class="field w-auto py-1.5 pr-8 text-xs font-semibold">
					<option value="">All frequencies</option>
					<option>Daily</option>
					<option>Weekly</option>
					<option>Monthly</option>
				</select>
			</label>
		</header>
		<p class="text-xs text-facade-500">💡 Oldest submissions first. One approval marks the worklist verified. Your own work never appears here.</p>
		<ErrorState v-if="error" :message="error" @retry="load()" />
		<div v-else-if="loading && !rows.length" class="space-y-2.5"><SkeletonBlock v-for="i in 4" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="!rows.length" class="panel"><EmptyState title="Nothing waiting for verification" body="Submitted work that needs management approval will appear here." /></div>
		<template v-else>
			<ul class="panel divide-y divide-slate-100 overflow-hidden shadow-sm"><li v-for="w in rows" :key="w.name"><WorklistRow :w="w" show-employee /></li></ul>
			<div v-if="rows.length < total" class="text-center pt-2"><AppButton variant="ghost" size="sm" :loading="loading" @click="load(true)">Show more</AppButton></div>
		</template>
	</div>
</template>
