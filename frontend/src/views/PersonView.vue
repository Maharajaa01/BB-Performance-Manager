<script setup lang="ts">
import { AlertTriangle, Crown, Trophy } from "lucide-vue-next"
import { computed, ref } from "vue"

import { employeeHistory } from "@/api/epms"
import type { HistoryBlock } from "@/api/types"
import MistakeRow from "@/components/mistakes/MistakeRow.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import TabBar from "@/components/ui/TabBar.vue"
import { ordinal, plural, points as fmtPoints } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"

const props = defineProps<{ employee?: string }>()
const { data, error, load } = useLoad(() => employeeHistory(props.employee))

const tab = ref<"kpi" | "star">("kpi")
const tabs = computed(() =>
	[data.value?.kpi && { key: "kpi", label: "Monthly KPI" }, data.value?.star && { key: "star", label: "Star Performer" }].filter(
		Boolean,
	) as { key: string; label: string }[],
)
const block = computed<HistoryBlock | null>(() => (data.value ? (data.value[tab.value] ?? data.value.kpi ?? data.value.star) : null))
const unit = computed(() => (tab.value === "kpi" ? "month" : "week"))
const maxTypePoints = computed(() => Math.max(1, ...(block.value?.mistake_types ?? []).map((t) => t.points)))
</script>

<template>
	<ErrorState v-if="error" :message="error" @retry="load" />
	<div v-else-if="!data" class="space-y-4" aria-busy="true">
		<SkeletonBlock class="h-24 rounded-2xl" />
		<SkeletonBlock class="h-48 rounded-2xl" />
	</div>
	<div v-else class="space-y-6">
		<header class="panel flex items-center gap-4 p-5 sm:p-6 shadow-sm">
			<PersonPhoto :src="data.employee.image" :name="data.employee.employee_name" :size="68" ring="ring-4 ring-indigo-100 shadow-sm" />
			<div class="min-w-0 flex-1">
				<h1 class="truncate text-xl font-bold tracking-tight text-facade-800 sm:text-2xl">{{ data.own ? "Your Performance History" : data.employee.employee_name }}</h1>
				<p class="truncate text-xs font-medium text-facade-500 sm:text-sm">
					{{ data.employee.name }}<template v-if="data.employee.designation"> • {{ data.employee.designation }}</template
					><template v-if="data.employee.department"> • {{ data.employee.department }}</template>
				</p>
			</div>
		</header>

		<TabBar v-if="tabs.length > 1" v-model="tab" :tabs="tabs" />

		<template v-if="block">
			<dl class="grid grid-cols-2 gap-3.5 sm:grid-cols-4">
				<div class="panel p-4">
					<dt class="text-xs font-semibold text-facade-500">This {{ unit }}</dt>
					<dd class="figure mt-1 text-2xl font-black text-facade-800">
						{{ block.current.rank ? ordinal(block.current.rank) : "-" }}
						<span class="text-xs font-semibold text-slate-400" style="font-stretch: 100%">of {{ block.current.of }}</span>
					</dd>
				</div>
				<div class="panel p-4">
					<dt class="text-xs font-semibold text-facade-500">Points this {{ unit }}</dt>
					<dd class="figure mt-1 text-2xl font-black text-action-600">{{ fmtPoints(block.current.points) }}</dd>
				</div>
				<div class="panel p-4">
					<dt class="text-xs font-semibold text-facade-500">Mistakes this {{ unit }}</dt>
					<dd class="figure mt-1 text-2xl font-black" :class="block.current.mistakes ? 'text-rose-600' : 'text-emerald-600'">
						{{ block.current.mistakes }}
					</dd>
				</div>
				<div class="panel p-4" :class="block.wins ? 'bg-gradient-to-br from-amber-500/10 to-yellow-500/5 ring-1 ring-amber-300' : ''">
					<dt class="text-xs font-semibold" :class="block.wins ? 'text-amber-800' : 'text-facade-500'">Total Wins</dt>
					<dd class="figure mt-1 flex items-center gap-1.5 text-2xl font-black" :class="block.wins ? 'text-amber-700' : 'text-facade-800'">
						<Trophy v-if="block.wins" class="h-5 w-5 text-amber-500 fill-amber-500" />
						{{ block.wins }}
					</dd>
				</div>
			</dl>

			<section aria-labelledby="mistakes-title">
				<div class="mb-3 flex items-center gap-2">
					<AlertTriangle class="h-4 w-4 text-rose-500" />
					<h2 id="mistakes-title" class="text-base font-bold text-facade-800">
						Mistakes this {{ unit }}
						<span class="text-xs font-semibold text-facade-500">• {{ block.current.period.label }}</span>
					</h2>
				</div>
				<div v-if="!block.mistake_list?.length" class="panel">
					<EmptyState :title="`No mistakes this ${unit}`" :body="`Nothing has been recorded against ${data.own ? 'you' : 'this employee'} so far this ${unit}.`" />
				</div>
				<template v-else>
					<ul class="panel mb-3 divide-y divide-slate-100 overflow-hidden" aria-label="Mistakes by type">
						<li v-for="t in block.mistake_types ?? []" :key="t.mistake" class="px-4 py-3">
							<div class="flex items-start gap-3">
								<span class="min-w-0 flex-1">
									<span class="block text-sm font-bold text-facade-800">{{ t.mistake }}</span>
									<span class="block text-2xs text-facade-500">
										{{ t.category }}<template v-if="t.source_type !== 'Manual'"> • System automated</template>
									</span>
								</span>
								<span class="shrink-0 text-right">
									<span class="figure block text-sm font-black text-rose-600">{{ t.count }}×</span>
									<span class="block text-2xs font-semibold text-facade-500">{{ fmtPoints(t.points) }} {{ t.points === 1 ? "point" : "points" }}</span>
								</span>
							</div>
							<div class="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
								<div class="h-full rounded-full bg-rose-400" :style="{ width: `${(t.points / maxTypePoints) * 100}%` }" />
							</div>
						</li>
					</ul>
					<ul class="space-y-2" aria-label="Mistake list">
						<li v-for="m in block.mistake_list" :key="m.name"><MistakeRow :m="m" /></li>
					</ul>
				</template>
			</section>

			<section v-if="block.periods_won.length" aria-labelledby="won-title">
				<div class="mb-3 flex items-center gap-2">
					<Crown class="h-4 w-4 text-amber-500" />
					<h2 id="won-title" class="text-base font-bold text-facade-800">{{ unit === "month" ? "Months Won" : "Weeks Won" }}</h2>
				</div>
				<ul class="flex flex-wrap gap-2">
					<li
						v-for="p in block.periods_won"
						:key="p.key"
						class="inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-amber-400 to-yellow-500 px-3.5 py-1 text-xs font-bold text-amber-950 shadow-xs"
					>
						🏆 {{ p.label }}
					</li>
				</ul>
			</section>

			<section aria-labelledby="past-title">
				<h2 id="past-title" class="mb-3 text-base font-bold text-facade-800">Past {{ unit === "month" ? "Months" : "Weeks" }}</h2>
				<div v-if="!block.history.length" class="panel">
					<EmptyState :title="`No finished ${unit}s yet`" :body="`Each ${unit} is saved here once its ranking becomes final.`" />
				</div>
				<ul v-else class="panel divide-y divide-slate-100 overflow-hidden">
					<li v-for="h in block.history" :key="h.period.key" class="flex items-center gap-4 px-4 py-3.5 transition-colors hover:bg-slate-50/70">
						<span
							class="figure flex h-8 w-8 shrink-0 items-center justify-center rounded-xl text-sm font-black shadow-xs"
							:class="
								h.is_winner
									? 'bg-gradient-to-br from-amber-400 to-yellow-500 text-amber-950 ring-1 ring-amber-300'
									: 'bg-slate-100 text-facade-700'
							"
						>
							{{ h.ranked ? h.rank : "-" }}
						</span>
						<span class="min-w-0 flex-1">
							<span class="block text-sm font-bold text-facade-800">{{ h.period.label }}</span>
							<span class="block text-2xs text-facade-500">
								{{ h.ranked ? `${ordinal(h.rank)} of ${h.of}` : "Not ranked" }} • {{ plural(h.mistakes, "mistake") }} •
								{{ fmtPoints(h.points) }} {{ h.points === 1 ? "point" : "points" }}
							</span>
						</span>
						<StatusPill v-if="h.is_winner" status="Winner" tone="brass" />
					</li>
				</ul>
			</section>
		</template>
	</div>
</template>
