<script setup lang="ts">
import { X } from "lucide-vue-next"
import { nextTick, onBeforeUnmount, ref, watch } from "vue"

/** A dialog that is a bottom sheet on phones and a centred panel on larger screens. */
const props = defineProps<{ open: boolean; title: string }>()
const emit = defineEmits<{ close: [] }>()
const panel = ref<HTMLElement | null>(null)
let lastFocus: HTMLElement | null = null

function onKey(e: KeyboardEvent) {
	if (e.key === "Escape") emit("close")
}
watch(
	() => props.open,
	async (open) => {
		if (open) {
			lastFocus = document.activeElement as HTMLElement | null
			document.addEventListener("keydown", onKey)
			document.body.style.overflow = "hidden"
			await nextTick()
			panel.value?.querySelector<HTMLElement>("input,textarea,select,button:not([data-close])")?.focus()
		} else {
			document.removeEventListener("keydown", onKey)
			document.body.style.overflow = ""
			lastFocus?.focus?.()
		}
	},
)
onBeforeUnmount(() => {
	document.removeEventListener("keydown", onKey)
	document.body.style.overflow = ""
})
</script>

<template>
	<Teleport to="body">
		<div v-if="open" class="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-6">
			<div class="absolute inset-0 bg-slate-900/40 backdrop-blur-xs transition-opacity" @click="emit('close')" />
			<div
				ref="panel"
				role="dialog"
				aria-modal="true"
				:aria-label="title"
				class="relative max-h-[92dvh] w-full animate-sheet-up overflow-y-auto rounded-t-panel bg-white pb-[env(safe-area-inset-bottom)] shadow-pop ring-1 ring-slate-200/80 sm:max-w-lg sm:animate-none sm:rounded-panel"
			>
				<div class="sticky top-0 z-10 flex items-center justify-between border-b border-slate-100 bg-white/95 px-5 py-4 backdrop-blur">
					<h2 class="text-base font-bold text-facade-800">{{ title }}</h2>
					<button data-close type="button" class="-mr-2 rounded-control p-2 text-facade-400 hover:bg-slate-100 hover:text-facade-600" aria-label="Close" @click="emit('close')">
						<X class="h-5 w-5" />
					</button>
				</div>
				<div class="px-5 py-5"><slot /></div>
				<div v-if="$slots.footer" class="sticky bottom-0 flex gap-2.5 border-t border-slate-100 bg-white px-5 py-3.5"><slot name="footer" /></div>
			</div>
		</div>
	</Teleport>
</template>
