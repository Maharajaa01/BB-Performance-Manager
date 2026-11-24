<script setup lang="ts">
import { AlertCircle, CheckCircle2 } from "lucide-vue-next"

import { useToast } from "@/stores/toast"

const toast = useToast()
</script>

<template>
	<div class="pointer-events-none fixed inset-x-0 bottom-[calc(5rem+env(safe-area-inset-bottom))] z-[60] flex flex-col items-center gap-2.5 px-4 lg:bottom-6" aria-live="polite">
		<div
			v-for="t in toast.items"
			:key="t.id"
			class="pointer-events-auto flex max-w-md items-center gap-2.5 animate-toast-in rounded-control px-4 py-3 text-sm font-medium shadow-pop backdrop-blur-md cursor-pointer transition-transform active:scale-95"
			:class="t.tone === 'error' ? 'bg-rose-600 text-white shadow-rose-500/20' : 'bg-slate-900/95 text-white ring-1 ring-white/10'"
			:role="t.tone === 'error' ? 'alert' : 'status'"
			@click="toast.dismiss(t.id)"
		>
			<AlertCircle v-if="t.tone === 'error'" class="h-4 w-4 shrink-0" />
			<CheckCircle2 v-else class="h-4 w-4 shrink-0 text-emerald-400" />
			<span>{{ t.message }}</span>
		</div>
	</div>
</template>
