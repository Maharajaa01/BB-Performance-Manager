<script setup lang="ts">
import { ref, watch } from "vue"

import { disputes } from "@/api/epms"
import type { Mistake } from "@/api/types"
import MistakeRow from "@/components/mistakes/MistakeRow.vue"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import TabBar from "@/components/ui/TabBar.vue"

const tab = ref("open")
const rows = ref<Mistake[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref("")
async function load(append = false) {
	loading.value = true
	error.value = ""
	try {
		const res = await disputes({ resolved: tab.value === "resolved" ? 1 : 0, start: append ? rows.value.length : 0 })
		rows.value = append ? [...rows.value, ...res.rows] : res.rows
		total.value = res.total
	} catch (e) {
		error.value = (e as Error).message
	} finally {
		loading.value = false
	}
}
watch(tab, () => load(), { immediate: true })
</script>

<template>
	<div class="space-y-5">
		<header class="flex flex-wrap items-center justify-between gap-4">
			<div>
				<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Dispute Review Queue</h1>
				<p class="mt-1 text-sm text-facade-500">Review employee challenges to mistake logs and make fair resolution decisions.</p>
			</div>
			<TabBar v-model="tab" :tabs="[{ key: 'open', label: 'Waiting Decision', count: tab === 'open' ? total : undefined }, { key: 'resolved', label: 'Resolved' }]" />
		</header>
		<p v-if="tab === 'open'" class="text-xs text-facade-500">
			💡 Listed oldest first. Open a dispute to read the staff member's explanation and uphold, reduce points, or dismiss.
		</p>
		<ErrorState v-if="error" :message="error" @retry="load()" />
		<div v-else-if="loading && !rows.length" class="space-y-2.5"><SkeletonBlock v-for="i in 4" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="!rows.length" class="panel"><EmptyState :title="tab === 'open' ? 'No pending disputes' : 'No resolved disputes yet'" /></div>
		<template v-else>
			<ul class="space-y-2.5"><li v-for="(m, i) in rows" :key="m.name"><MistakeRow :m="m" :sno="i + 1" show-employee /></li></ul>
			<div v-if="rows.length < total" class="text-center pt-2"><AppButton variant="ghost" size="sm" :loading="loading" @click="load(true)">Show more</AppButton></div>
		</template>
	</div>
</template>
