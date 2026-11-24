<script setup lang="ts">
import { Plus, Search } from "lucide-vue-next"
import { ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"

import { teamMistakes } from "@/api/epms"
import type { Mistake } from "@/api/types"
import MistakeRow from "@/components/mistakes/MistakeRow.vue"
import RecordMistakeForm from "@/components/mistakes/RecordMistakeForm.vue"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SheetDialog from "@/components/ui/SheetDialog.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"

const route = useRoute()
const router = useRouter()
const filters = ref({
	employee: String(route.query.employee || ""),
	ack: String(route.query.ack || ""),
	from: String(route.query.from || ""),
	to: String(route.query.to || ""),
	cancelled: false,
})
const rows = ref<Mistake[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref("")
const search = ref("")
let seq = 0
const recording = ref(route.query.record === "1")

async function load(append = false) {
	const req = ++seq
	loading.value = true
	error.value = ""
	const f = filters.value
	try {
		const res = await teamMistakes({
			employee: f.employee || undefined,
			acknowledgement_status: f.ack || undefined,
			from_date: f.from || undefined,
			to_date: f.to || undefined,
			include_cancelled: f.cancelled ? 1 : 0,
			search: search.value.trim() || undefined, start: append ? rows.value.length : 0,
		})
		if (req !== seq) return
		rows.value = append ? [...rows.value, ...res.rows] : res.rows
		total.value = res.total
	} catch (e) {
		if (req === seq) error.value = (e as Error).message
	} finally {
		if (req === seq) loading.value = false
	}
}
watch(
	filters,
	(f) => {
		router.replace({ query: { employee: f.employee || undefined, ack: f.ack || undefined, from: f.from || undefined, to: f.to || undefined } })
		load()
	},
	{ deep: true, immediate: true },
)
function saved() {
	recording.value = false
	load()
}
let searchTimer = 0
watch(search, () => {
	window.clearTimeout(searchTimer)
	searchTimer = window.setTimeout(() => load(), 250)
})
</script>

<template>
	<div class="space-y-5">
		<header class="flex flex-wrap items-center justify-between gap-4">
			<div>
				<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Team Mistake Management</h1>
				<p class="mt-1 text-sm text-facade-500">Record, filter, and monitor performance incidents across academy departments.</p>
			</div>
			<AppButton class="ml-auto" @click="recording = true"><Plus class="h-4 w-4" /> Record Mistake</AppButton>
		</header>

		<!-- Filters Bar -->
		<div class="panel flex flex-wrap items-end gap-3 p-4 shadow-sm bg-slate-50/50">
			<label class="min-w-[10rem]">
				<span class="label">Status</span>
				<select v-model="filters.ack" class="field py-1.5 text-xs">
					<option value="">All statuses</option>
					<option>Pending</option>
					<option>Agreed</option>
					<option>Disputed</option>
					<option>Auto-Acknowledged</option>
				</select>
			</label>
			<label><span class="label">From Date</span><input v-model="filters.from" type="date" class="field py-1.5 text-xs" /></label>
			<label><span class="label">To Date</span><input v-model="filters.to" type="date" class="field py-1.5 text-xs" /></label>
			<label class="flex min-h-10 items-center gap-2 px-2 text-xs font-semibold text-facade-700 cursor-pointer">
				<input v-model="filters.cancelled" type="checkbox" class="h-4 w-4 rounded accent-action-500" /> Include cancelled
			</label>
			<AppButton v-if="filters.employee" variant="ghost" size="sm" @click="filters.employee = ''">Clear Employee Filter</AppButton>
		</div>

		<label class="relative block max-w-sm">
			<span class="sr-only">Search mistakes</span>
			<Search class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
			<input v-model="search" type="search" class="field pl-9 text-xs" placeholder="Search by employee, title, category, or description..." />
		</label>

		<ErrorState v-if="error" :message="error" @retry="load()" />
		<div v-else-if="loading && !rows.length" class="space-y-2.5"><SkeletonBlock v-for="i in 5" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="!rows.length" class="panel">
			<EmptyState title="No mistake records found" body="Adjust filter settings or record a new mistake incident.">
				<AppButton variant="secondary" @click="recording = true">Record Mistake</AppButton>
			</EmptyState>
		</div>
		<template v-else>
			<div class="flex items-center justify-between px-1">
				<p class="text-xs font-semibold text-facade-500">{{ total }} {{ total === 1 ? "record found" : "records found" }}</p>
			</div>
			<ul class="space-y-2.5">
				<li v-for="(m, i) in rows" :key="m.name"><MistakeRow :m="m" :sno="i + 1" show-employee /></li>
			</ul>
			<div v-if="rows.length < total" class="text-center pt-2">
				<AppButton variant="ghost" size="sm" :loading="loading" @click="load(true)">Show more</AppButton>
			</div>
		</template>

		<SheetDialog :open="recording" title="Record Performance Mistake" @close="recording = false">
			<RecordMistakeForm :employee="filters.employee || undefined" @saved="saved" />
		</SheetDialog>
	</div>
</template>
