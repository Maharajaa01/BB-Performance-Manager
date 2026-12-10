<script setup lang="ts">
import { CheckCircle2, Download, FileSpreadsheet, Plus } from "lucide-vue-next"
import { computed, onMounted, ref } from "vue"

import { ApiError } from "@/api/client"
import { createTestName, importCommit, importPreview, importRevalidate, TEMPLATE_URL, testNames } from "@/api/epms"
import type { ImportPreview, TestName } from "@/api/types"
import AppButton from "@/components/ui/AppButton.vue"
import { useToast } from "@/stores/toast"

/**
 * Excel question import: choose (or create) the test name -> template -> preview with every
 * problem by row -> all-or-nothing import. Every row goes into the chosen test name; with
 * "Use the Test Name column" each row's own column is used instead.
 */
const FROM_FILE = ""
const NEW = "__new__"

const toast = useToast()
const preview = ref<ImportPreview | null>(null)
const done = ref<{ count: number; test: string | null; papers: { name: string; created: boolean; added: number }[] } | null>(null)
const busy = ref(false)
const fileName = ref("")
const input = ref<HTMLInputElement | null>(null)

const tests = ref<TestName[]>([])
const choice = ref(FROM_FILE)
const newName = ref("")
const creating = ref(false)
const category = computed(() => (choice.value === NEW ? FROM_FILE : choice.value))
const chosen = computed(() => tests.value.find((t) => t.name === category.value))

async function loadTests() {
	try {
		tests.value = await testNames()
	} catch (e) {
		toast.error(e)
	}
}
onMounted(loadTests)

/** Create a test name (from the form, or one the file asks for) and select it. */
async function addTest(name: string, select = true) {
	const n = name.trim()
	if (!n) return
	creating.value = true
	try {
		const res = await createTestName(n)
		await loadTests()
		toast.success(res.created ? `Test name "${res.name}" created.` : `"${res.name}" already exists, selected it.`)
		if (select) choice.value = res.name
		newName.value = ""
		await recheck()
	} catch (e) {
		toast.error(e instanceof ApiError ? e.message : e)
	} finally {
		creating.value = false
	}
}

async function createMissing() {
	for (const n of preview.value?.missing_test_names ?? []) await addTest(n, false)
}

/** The test name changed after uploading: check the same file again, nothing is uploaded twice. */
async function recheck() {
	if (choice.value === NEW || !preview.value?.token) return
	busy.value = true
	try {
		preview.value = await importRevalidate(preview.value.token, category.value)
	} catch (e) {
		toast.error(e instanceof ApiError ? e.message : e)
	} finally {
		busy.value = false
	}
}

async function pick(e: Event) {
	const f = (e.target as HTMLInputElement).files?.[0]
	if (!f) return
	fileName.value = f.name
	done.value = null
	preview.value = null
	busy.value = true
	try {
		preview.value = await importPreview(f, f.name, category.value)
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
		const res = await importCommit(preview.value.token, category.value)
		if (res.imported) {
			done.value = { count: res.imported, test: res.category ?? null, papers: res.papers ?? [] }
			preview.value = null
			toast.success(`${res.imported} questions imported successfully.`)
			loadTests()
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
				Choose the test name, fill in the template, preview validation checks, and import the questions into that test.
			</p>
		</header>

		<ol class="space-y-3.5">
			<!-- Step 0: test name -->
			<li class="panel space-y-3 p-5 shadow-xs">
				<div class="flex flex-wrap items-center gap-4">
					<span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-sm font-black text-action-600 ring-1 ring-indigo-200/50">1</span>
					<div class="min-w-0 flex-1">
						<label for="qi-t" class="text-sm font-bold text-facade-800">Choose Test Name</label>
						<p class="text-xs text-facade-500">All questions in the file go into this test. Not listed? Create it here.</p>
					</div>
				</div>
				<select id="qi-t" v-model="choice" class="field" :disabled="busy || creating" @change="recheck">
					<option :value="FROM_FILE">Use the Test Name column in the spreadsheet</option>
					<option v-for="t in tests" :key="t.name" :value="t.name">{{ t.name }} ({{ t.questions }} questions)</option>
					<option :value="NEW">+ Create a new test name…</option>
				</select>
				<form v-if="choice === NEW" class="flex flex-wrap gap-2" @submit.prevent="addTest(newName)">
					<label for="qi-n" class="sr-only">New test name</label>
					<input id="qi-n" v-model="newName" class="field min-w-0 flex-1" maxlength="140" placeholder="e.g. Teachers and Posting Staff Office culture fit" autofocus />
					<AppButton type="submit" :loading="creating" :disabled="!newName.trim()"><Plus class="h-4 w-4" /> Create</AppButton>
				</form>
				<p v-else-if="chosen" class="text-xs text-facade-500">
					Importing into <span class="font-bold text-facade-700">{{ chosen.name }}</span>. The Test Name column in the file can be left empty.
				</p>
			</li>

			<!-- Step 1 -->
			<li class="panel flex flex-wrap items-center gap-4 p-5 shadow-xs">
				<span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-sm font-black text-action-600 ring-1 ring-indigo-200/50">2</span>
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
				<span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-sm font-black text-action-600 ring-1 ring-indigo-200/50">3</span>
				<div class="min-w-0 flex-1">
					<p class="text-sm font-bold text-facade-800">Upload Filled Spreadsheet</p>
					<p class="text-xs text-facade-500">Upload .xlsx (up to 5 MB) to run automated row validation.</p>
				</div>
				<input id="qi-f" ref="input" type="file" accept=".xlsx" class="sr-only" :disabled="choice === NEW" @change="pick" />
				<label for="qi-f" :class="choice === NEW && 'pointer-events-none opacity-50'" class="inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-control bg-gradient-to-r from-indigo-600 to-violet-600 px-4 text-xs font-bold text-white shadow-sm hover:from-indigo-500 hover:to-violet-500 transition-all">
					<FileSpreadsheet class="h-4 w-4" /> {{ busy && !preview ? "Analyzing..." : "Choose File" }}
				</label>
			</li>

			<!-- Step 3 -->
			<li class="panel flex flex-wrap items-center gap-4 p-5 shadow-xs">
				<span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-sm font-black text-action-600 ring-1 ring-indigo-200/50">4</span>
				<div class="min-w-0 flex-1">
					<p class="text-sm font-bold text-facade-800">Commit Import</p>
					<p class="text-xs text-facade-500">Save all validated questions directly into the database.</p>
				</div>
				<AppButton :disabled="!preview?.can_import || choice === NEW" :loading="busy && !!preview" @click="runImport">
					Import {{ preview?.can_import ? `${preview.total} Questions` : "" }}
				</AppButton>
			</li>
		</ol>

		<div v-if="done !== null" role="status" class="flex items-center gap-3 rounded-2xl bg-emerald-50 p-5 text-sm font-semibold text-emerald-800 ring-1 ring-emerald-200 shadow-sm">
			<CheckCircle2 class="h-5 w-5 text-emerald-600 shrink-0" />
			<span>
				{{ done.count }} questions were successfully imported
				<template v-if="done.test"> into <span class="font-bold">{{ done.test }}</span></template><template v-else> into the question bank</template>.
				<template v-for="p in done.papers" :key="p.name">
					<br />{{ p.created ? "Created question paper" : "Added to question paper" }} <span class="font-bold">{{ p.name }}</span><template v-if="!p.created"> ({{ p.added }} new)</template>, ready to allocate.
				</template>
			</span>
		</div>

		<!-- Validation Preview -->
		<section v-if="preview" aria-labelledby="pv-title" class="space-y-3.5">
			<div class="flex flex-wrap items-center justify-between gap-3">
				<h2 id="pv-title" class="text-base font-bold text-facade-800">{{ fileName }}</h2>
				<span class="text-xs font-semibold text-facade-600">
					{{ preview.total }} total rows: <span class="font-bold text-emerald-600">{{ preview.valid }} valid</span>, <span class="font-bold text-rose-600">{{ preview.invalid }} errors</span>
				</span>
			</div>
			<div
				v-if="!preview.category && preview.missing_test_names?.length"
				class="flex flex-wrap items-center gap-3 rounded-xl bg-amber-50 p-3 text-xs text-amber-800 ring-1 ring-amber-200"
			>
				<p class="min-w-0 flex-1">
					The file uses test names that do not exist yet:
					<span class="font-bold">{{ preview.missing_test_names.join(", ") }}</span>.
				</p>
				<AppButton size="sm" :loading="creating" @click="createMissing">
					<Plus class="h-4 w-4" /> Create {{ preview.missing_test_names.length === 1 ? "this test name" : "these test names" }}
				</AppButton>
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
