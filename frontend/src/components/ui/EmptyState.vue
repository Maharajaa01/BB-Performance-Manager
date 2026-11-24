<script setup lang="ts">
import { Sparkles } from "lucide-vue-next"

defineProps<{ title: string; body?: string }>()
</script>

<template>
	<div class="flex flex-col items-center justify-center px-6 py-12 text-center">
		<div class="mb-3.5 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-50 to-violet-100 text-action-500 shadow-xs ring-1 ring-indigo-200/50">
			<Sparkles class="h-6 w-6" />
		</div>
		<p class="text-base font-bold text-facade-800">{{ title }}</p>
		<p v-if="body" class="mx-auto mt-1.5 max-w-sm text-sm text-facade-500">{{ body }}</p>
		<div v-if="$slots.default" class="mt-5"><slot /></div>
	</div>
</template>
