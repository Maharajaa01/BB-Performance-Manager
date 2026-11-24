<script setup lang="ts">
import { ChevronRight } from "lucide-vue-next"

import type { Meeting } from "@/api/types"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import StatusPill from "@/components/ui/StatusPill.vue"
import { date, plural } from "@/lib/format"

defineProps<{ m: Meeting; showEmployee?: boolean }>()
</script>

<template>
	<RouterLink :to="`/meetings/${m.name}`" class="group flex items-center gap-3.5 px-4 py-3.5 transition-colors hover:bg-slate-50">
		<PersonPhoto v-if="showEmployee" :src="m.employee_image" :name="m.employee_name" :size="36" />
		<span class="min-w-0 flex-1">
			<span class="block truncate text-sm font-bold text-facade-800 group-hover:text-action-600 transition-colors">
				<template v-if="showEmployee">{{ m.employee_name }}: </template>{{ m.escalation_level }} Meeting
			</span>
			<span class="block truncate text-2xs text-facade-500">
				{{ plural(m.mistake_count, "mistake") }} ({{ m.window_type.toLowerCase() }}) • due {{ date(m.required_by) }}
			</span>
		</span>
		<span class="flex shrink-0 flex-col items-end gap-1">
			<StatusPill :status="m.overdue ? 'Overdue' : m.status" />
			<StatusPill v-if="m.verification_status" :status="m.verification_status" />
			<StatusPill v-else-if="m.needs_acknowledgement" status="Pending" />
		</span>
		<ChevronRight class="h-4 w-4 shrink-0 text-slate-300 group-hover:text-action-500 group-hover:translate-x-1 transition-all" />
	</RouterLink>
</template>
