<script setup lang="ts">
import { computed, ref, watch } from "vue"

import { initials } from "@/lib/format"

/** Employee photo from HRMS, or initials on a colorful gradient tile when there is none (or it fails to load). */
const props = withDefaults(defineProps<{ src?: string | null; name?: string | null; size?: number; ring?: string }>(), {
	size: 40,
})
const failed = ref(false)
watch(
	() => props.src,
	() => (failed.value = false),
)
/** Staff photos are private files that colleagues may not open directly, so the server sends them. */
const url = computed(() =>
	props.src?.startsWith("/private/files/")
		? `/api/method/bb_performance_manager.api.session.photo?src=${encodeURIComponent(props.src)}`
		: props.src,
)
const show = computed(() => !!props.src && !failed.value)
const style = computed(() => ({ width: `${props.size}px`, height: `${props.size}px`, fontSize: `${Math.max(11, props.size * 0.36)}px` }))

const GRADIENTS = [
	"from-indigo-500 to-violet-600",
	"from-blue-500 to-indigo-600",
	"from-emerald-500 to-teal-600",
	"from-rose-500 to-pink-600",
	"from-amber-500 to-orange-600",
	"from-purple-500 to-fuchsia-600",
	"from-sky-500 to-blue-600",
]

const gradientClass = computed(() => {
	if (!props.name) return "from-indigo-500 to-violet-600"
	let hash = 0
	for (let i = 0; i < props.name.length; i++) {
		hash = (hash << 5) - hash + props.name.charCodeAt(i)
		hash |= 0
	}
	const index = Math.abs(hash) % GRADIENTS.length
	return GRADIENTS[index]
})
</script>

<template>
	<span
		class="relative inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full font-bold text-white shadow-xs transition-transform duration-200"
		:class="[show ? 'bg-slate-100' : `bg-gradient-to-br ${gradientClass}`, ring]"
		:style="style"
	>
		<img v-if="show" :src="url!" :alt="name || ''" class="h-full w-full object-cover" loading="lazy" @error="failed = true" />
		<span v-else aria-hidden="true" class="condensed text-white drop-shadow-xs">{{ initials(name) }}</span>
		<span v-if="!show" class="sr-only">{{ name }}</span>
	</span>
</template>
