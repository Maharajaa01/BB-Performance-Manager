<script setup lang="ts">
import { ChevronRight } from "lucide-vue-next"

import type { Mistake } from "@/api/types"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import { date, points as fmtPoints } from "@/lib/format"

defineProps<{ m: Mistake; showEmployee?: boolean; sno?: number }>()
</script>

<template>
	<RouterLink
		:to="`/mistakes/${m.name}`"
		class="group flex items-center gap-3.5 rounded-xl border border-slate-200 bg-white px-4 py-3.5 shadow-sm transition-colors hover:border-action-300 hover:bg-slate-50"
	>
		<span v-if="sno" class="figure w-7 shrink-0 text-center text-xs font-bold text-facade-400" :aria-label="`S.No ${sno}`">{{ sno }}</span>
		<PersonPhoto v-if="showEmployee" :src="m.employee_image" :name="m.employee_name" :size="36" />
		<span class="min-w-0 flex-1">
			<span class="block truncate text-sm font-bold text-facade-800 group-hover:text-action-600 transition-colors" :class="m.record_status === 'Cancelled' ? 'text-slate-400 line-through' : ''">
				<template v-if="showEmployee">{{ m.employee_name }}: </template>{{ m.mistake_title || m.mistake }}
			</span>
			<span class="block truncate text-2xs text-facade-500">
				{{ m.category }} • {{ date(m.mistake_date) }}<template v-if="m.source_type !== 'Manual'"> • System automated</template>
			</span>
			<span v-if="m.description" class="mt-0.5 block truncate text-2xs italic text-facade-400">{{ m.description }}</span>
		</span>
		<span class="flex shrink-0 flex-col items-end gap-1">
			<span class="text-xs font-semibold text-facade-500"><span class="figure text-sm font-bold text-facade-800">{{ fmtPoints(m.points) }}</span> pts</span>
			<StatusPill :status="m.record_status === 'Cancelled' ? 'Cancelled' : m.resolution_status || m.acknowledgement_status" />
		</span>
		<ChevronRight class="h-4 w-4 shrink-0 text-slate-300 group-hover:text-action-500 group-hover:translate-x-1 transition-all" />
	</RouterLink>
</template>
