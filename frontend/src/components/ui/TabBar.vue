<script setup lang="ts">
/** Segmented tabs. Counts appear after the label when given. */
defineProps<{ tabs: { key: string; label: string; count?: number }[]; modelValue: string }>()
defineEmits<{ "update:modelValue": [value: string] }>()
</script>

<template>
	<div role="tablist" class="flex gap-1 overflow-x-auto rounded-control bg-slate-100/90 p-1 border border-slate-200/60 shadow-xs [scrollbar-width:none]">
		<button
			v-for="t in tabs"
			:key="t.key"
			role="tab"
			type="button"
			:aria-selected="modelValue === t.key"
			class="min-h-9 shrink-0 rounded-[9px] px-3.5 text-xs font-semibold transition-all duration-150"
			:class="modelValue === t.key ? 'bg-white text-action-600 shadow-sm ring-1 ring-slate-200/60 font-bold' : 'text-facade-500 hover:text-facade-700'"
			@click="$emit('update:modelValue', t.key)"
		>
			{{ t.label }}<span v-if="t.count !== undefined" class="ml-1.5 rounded-full bg-slate-200/70 px-1.5 py-0.5 text-2xs font-bold tabular-nums text-facade-700">{{ t.count }}</span>
		</button>
	</div>
</template>
