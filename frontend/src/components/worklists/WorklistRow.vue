<script setup lang="ts">
import { ChevronRight } from "lucide-vue-next"

import type { WorklistEntry } from "@/api/types"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import { date, dateTime, relative } from "@/lib/format"

defineProps<{ w: WorklistEntry; showEmployee?: boolean }>()
</script>

<template>
	<RouterLink :to="`/worklists/${w.name}`" class="group flex items-center gap-3.5 px-4 py-3.5 transition-colors hover:bg-slate-50">
		<PersonPhoto v-if="showEmployee" :src="w.employee_image" :name="w.employee_name" :size="36" />
		<span class="min-w-0 flex-1">
			<span class="block truncate text-sm font-bold text-facade-800 group-hover:text-action-600 transition-colors">
				<template v-if="showEmployee">{{ w.employee_name }}: </template>{{ w.worklist }}
			</span>
			<span class="block truncate text-2xs text-facade-500">
				<span class="font-medium text-slate-600">{{ w.frequency }}</span> •
				<template v-if="w.status === 'Pending'">due {{ dateTime(w.deadline) }} ({{ relative(w.deadline) }})</template>
				<template v-else-if="w.submitted_on">submitted {{ dateTime(w.submitted_on) }}</template>
				<template v-else>{{ w.frequency === "Daily" ? date(w.period_start) : `${date(w.period_start)} to ${date(w.period_end)}` }}</template>
			</span>
		</span>
		<StatusPill :status="w.sent_back ? w.verification_status : w.status === 'Submitted' ? 'Pending Verification' : w.status" />
		<ChevronRight class="h-4 w-4 shrink-0 text-slate-300 group-hover:text-action-500 group-hover:translate-x-1 transition-all" />
	</RouterLink>
</template>
