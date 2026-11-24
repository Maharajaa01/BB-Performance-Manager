<script setup lang="ts">
import { computed } from "vue"

const props = withDefaults(
	defineProps<{
		variant?: "primary" | "secondary" | "ghost" | "danger" | "quiet-danger"
		size?: "sm" | "md" | "lg"
		type?: "button" | "submit"
		loading?: boolean
		disabled?: boolean
		block?: boolean
	}>(),
	{ variant: "primary", size: "md", type: "button" },
)

const cls = computed(() => [
	"inline-flex items-center justify-center gap-2 rounded-control font-semibold transition-all duration-150 disabled:cursor-not-allowed disabled:opacity-50",
	props.size === "sm" ? "min-h-9 px-3.5 text-xs" : props.size === "lg" ? "min-h-12 px-6 text-base" : "min-h-11 px-4 text-sm",
	props.block && "w-full",
	{
		primary: "bg-gradient-to-r from-indigo-600 to-violet-600 text-white shadow-sm hover:from-indigo-500 hover:to-violet-500 hover:shadow-card active:scale-[0.98]",
		secondary: "bg-white text-facade-700 ring-1 ring-inset ring-slate-200 hover:bg-slate-50 hover:text-facade-800 hover:ring-slate-300 shadow-xs active:scale-[0.98]",
		ghost: "text-facade-600 hover:bg-indigo-50/70 hover:text-indigo-600",
		danger: "bg-gradient-to-r from-rose-500 to-rose-600 text-white shadow-sm hover:from-rose-600 hover:to-rose-700 active:scale-[0.98]",
		"quiet-danger": "text-rose-600 hover:bg-rose-50",
	}[props.variant],
])
</script>

<template>
	<button :type="type" :class="cls" :disabled="disabled || loading" :aria-busy="loading || undefined">
		<span v-if="loading" class="h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent" aria-hidden="true" />
		<slot />
	</button>
</template>
