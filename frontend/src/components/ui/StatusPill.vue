<script setup lang="ts">
import { computed } from "vue"

/** Modern color language for every status:
 * emerald = done/verified/clean,
 * amber = waiting/caution,
 * indigo = in progress/scheduled/action,
 * rose = rejected/disputed/mistakes/penalty,
 * slate = neutral/cancelled.
 */
const props = defineProps<{ status: string | null | undefined; tone?: string }>()

const TONES: Record<string, string> = {
	// waiting on the employee / someone
	Pending: "caution",
	"Pending Verification": "caution",
	Submitted: "action",
	Scheduled: "action",
	"In Progress": "action",
	"Under Review": "action",
	Contacted: "action",
	Shortlisted: "action",
	Live: "action",
	Provisional: "caution",
	// against
	Disputed: "penalty",
	Missed: "penalty",
	Rejected: "penalty",
	"Rework Required": "penalty",
	"Employee Not Available": "penalty",
	"Follow-up Required": "penalty",
	"Not Verified": "penalty",
	Fail: "penalty",
	"Retest Due": "penalty",
	Overdue: "penalty",
	// done
	Agreed: "clean",
	Completed: "clean",
	Verified: "clean",
	Hired: "clean",
	Pass: "clean",
	Final: "clean",
	Upheld: "neutral",
	// closed / neutral
	"Auto-Acknowledged": "neutral",
	Cancelled: "neutral",
	Withdrawn: "neutral",
	"Points Reduced": "neutral",
	Excused: "neutral",
	"Not Required": "neutral",
}
const CLASSES: Record<string, string> = {
	caution: "bg-amber-50 text-amber-700 ring-1 ring-amber-200/80",
	action: "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200/80",
	penalty: "bg-rose-50 text-rose-700 ring-1 ring-rose-200/80",
	clean: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200/80",
	neutral: "bg-slate-100 text-slate-600 ring-1 ring-slate-200/80",
	brass: "bg-amber-100 text-amber-800 ring-1 ring-amber-300 font-bold",
}
const cls = computed(() => CLASSES[props.tone || TONES[props.status || ""] || "neutral"])
</script>

<template>
	<span v-if="status" class="inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-2xs font-semibold shadow-xs" :class="cls">
		{{ status }}
	</span>
</template>
