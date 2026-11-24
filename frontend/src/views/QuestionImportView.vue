<script setup lang="ts">
import { CheckCircle2, Download, FileSpreadsheet } from "lucide-vue-next"
import { ref } from "vue"

import { ApiError } from "@/api/client"
import { importCommit, importPreview, TEMPLATE_URL } from "@/api/epms"
import type { ImportPreview } from "@/api/types"
import AppButton from "@/components/ui/AppButton.vue"
import { useToast } from "@/stores/toast"

/** Excel question import: template -> preview with every problem by row -> all-or-nothing import. */
const toast = useToast()
const preview = ref<ImportPreview | null>(null)
const done = ref<number | null>(null)
const busy = ref(false)
const fileName = ref("")
const input = ref<HTMLInputElement | null>(null)

async function pick(e: Event) {
	const f = (e.target as HTMLInputElement).files?.[0]
	if (!f) return
	fileName.value = f.name
	done.value = null
	preview.value = null
	busy.value = true
	try {
		preview.value = await importPreview(f, f.name)
	} catch (err) {
		toast.error(err)
	} finally {
		busy.value = false
		if (input.value) input.value.value = ""
	}
}

async function runImport() {
	if (!preview.value?.token) return
	busy.value = true
	try {
		const res = await importCommit(preview.value.token)
		if (res.imported) {
			done.value = res.imported
			preview.value = null
			toast.success(`${res.imported} questions imported successfully.`)
		} else {
			preview.value = { ...res, token: undefined }
		}
	} catch (e) {
		toast.error(e instanceof ApiError ? e.message : e)
	} finally {
		busy.value = false
	}
}

function downloadErrors() {
	const rows = [["Row", "Column", "Problem"], ...(preview.value?.errors ?? []).map((e) => [e.row, e.column, e.message])]
	const csv = rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n")
	const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }))
	const a = Object.assign(document.createElement("a"), { href: url, download: "gk-import-problems.csv" })
	a.click()
	URL.revokeObjectURL(url)
}
</script>

<template>
	<div class="mx-auto max-w-3xl space-y-6">
		<header>
			<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Bulk Question Import</h1>
			<p class="mt-1 text-sm text-facade-500">
				Download the template, fill in your questions, preview validation checks, and import into the question bank.
			</p>
		</header>

		<ol class="space-y-3.5">
			<!-- Step 1 -->
			<li class="panel flex flex-wrap items-center gap-4 p-5 shadow-xs">
				<span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-sm font-black text-action-600 ring-1 ring-indigo-200/50">1</span>
				<div class="min-w-0 flex-1">
					<p class="text-sm font-bold text-facade-800">Download Spreadsheet Template</p>
					<p class="text-xs text-facade-500">The instructions sheet explains column headers and formatting.</p>
				</div>
				<a :href="TEMPLATE_URL" class="inline-flex min-h-10 items-center gap-2 rounded-control bg-white px-4 text-xs font-bold text-facade-700 ring-1 ring-slate-200 hover:bg-slate-50 transition-colors">
					<Download class="h-4 w-4 text-action-500" /> Download .xlsx
				</a>
			</li>

			<!-- Step 2 -->
			<li class="panel flex flex-wrap items-center gap-4 p-5 shadow-xs">
				<span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-sm font-black text-action-600 ring-1 ring-indigo-200/50">2</span>
				<div class="min-w-0 flex-1">
					<p class="text-sm font-bold text-facade-800">Upload Filled Spreadsheet</p>
					<p class="text-xs text-facade-500">Upload .xlsx (up to 5 MB) to run automated row validation.</p>
				</div>
				<input id="qi-f" ref="input" type="file" accept=".xlsx" class="sr-only" @change="pick" />
				<label for="qi-f" class="inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-control bg-gradient-to-r from-indigo-600 to-violet-600 px-4 text-xs font-bold text-white shadow-sm hover:from-indigo-500 hover:to-violet-500 transition-all">
					<FileSpreadsheet class="h-4 w-4" /> {{ busy && !preview ? "Analyzing..." : "Choose File" }}
				</label>
			</li>

			<!-- Step 3 -->
			<li class="panel flex flex-wrap items-center gap-4 p-5 shadow-xs">
				<span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-sm font-black text-action-600 ring-1 ring-indigo-200/50">3</span>
				<div class="min-w-0 flex-1">
					<p class="text-sm font-bold text-facade-800">Commit Import</p>
					<p class="text-xs text-facade-500">Save all validated questions directly into the database.</p>
				</div>
				<AppButton :disabled="!preview?.can_import" :loading="busy && !!preview" @click="runImport">
					Import {{ preview?.can_import ? `${preview.total} Questions` : "" }}
				</AppButton>
			</li>
		</ol>

		<div v-if="done !== null" role="status" class="flex items-center gap-3 rounded-2xl bg-emerald-50 p-5 text-sm font-semibold text-emerald-800 ring-1 ring-emerald-200 shadow-sm">
			<CheckCircle2 class="h-5 w-5 text-emerald-600 shrink-0" />
			<span>{{ done }} questions were successfully imported into the question bank.</span>
		</div>

		<!-- Validation Preview -->
		<section v-if="preview" aria-labelledby="pv-title" class="space-y-3.5">
			<div class="flex flex-wrap items-center justify-between gap-3">
				<h2 id="pv-title" class="text-base font-bold text-facade-800">{{ fileName }}</h2>
				<span class="text-xs font-semibold text-facade-600">
					{{ preview.total }} total rows: <span class="font-bold text-emerald-600">{{ preview.valid }} valid</span>, <span class="font-bold text-rose-600">{{ preview.invalid }} errors</span>
				</span>
			</div>
			<p v-if="preview.message" class="rounded-xl bg-rose-50 p-3 text-xs font-semibold text-rose-700 ring-1 ring-rose-200">{{ preview.message }}</p>
			<div v-if="preview.errors.length" class="panel overflow-hidden shadow-sm">
				<div class="flex items-center justify-between border-b border-slate-100 bg-rose-50/50 px-4 py-3">
					<p class="text-xs font-bold text-rose-700">Please fix these issues in the spreadsheet and re-upload:</p>
					<AppButton variant="ghost" size="sm" @click="downloadErrors"><Download class="h-4 w-4" /> Download Error CSV</AppButton>
				</div>
				<table class="w-full text-left text-xs">
					<thead class="bg-slate-50 text-2xs font-bold uppercase tracking-wider text-slate-400 border-b border-slate-100">
						<tr><th class="px-4 py-2.5">Row</th><th class="px-4 py-2.5">Column</th><th class="px-4 py-2.5">Issue Description</th></tr>
					</thead>
					<tbody class="divide-y divide-slate-100">
						<tr v-for="(e, i) in preview.errors" :key="i" class="hover:bg-slate-50/70">
							<td class="px-4 py-2.5 font-bold tabular-nums text-facade-800">{{ e.row }}</td>
							<td class="px-4 py-2.5 font-semibold text-action-600">{{ e.column }}</td>
							<td class="px-4 py-2.5 text-facade-700">{{ e.message }}</td>
						</tr>
					</tbody>
				</table>
			</div>
			<p v-else class="rounded-2xl bg-emerald-50 p-4 text-xs font-bold text-emerald-800 ring-1 ring-emerald-200 shadow-xs">
				✓ All rows passed validation checks and are ready for import.
			</p>
		</section>
	</div>
</template>
