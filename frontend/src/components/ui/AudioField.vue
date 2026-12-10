<script setup lang="ts">
import { Mic, X } from "lucide-vue-next"
import { onBeforeUnmount, ref, watch } from "vue"

import AudioRecorder from "@/components/ui/AudioRecorder.vue"
import { audioProblem } from "@/lib/acknowledgement"
import { useToast } from "@/stores/toast"

/** A required voice recording, held locally (v-model) until the form is saved. */
const props = withDefaults(defineProps<{ label: string; hint?: string; maxSeconds?: number }>(), { maxSeconds: 60 })
const limit = props.maxSeconds % 60 ? `${props.maxSeconds} seconds` : `${props.maxSeconds / 60} minute${props.maxSeconds === 60 ? "" : "s"}`
const audio = defineModel<File | null>({ default: null })
const toast = useToast()
const recorderOpen = ref(false)
const preview = ref("")

watch(
	audio,
	(f) => {
		if (preview.value) URL.revokeObjectURL(preview.value)
		preview.value = f ? URL.createObjectURL(f) : ""
	},
	{ immediate: true },
)
onBeforeUnmount(() => preview.value && URL.revokeObjectURL(preview.value))

function onCaptured(f: File) {
	recorderOpen.value = false
	const problem = audioProblem(f)
	if (problem) return toast.error(problem)
	audio.value = f
}
</script>

<template>
	<div>
		<p class="label">{{ label }}</p>
		<p v-if="hint" class="-mt-0.5 mb-2 text-xs text-facade-500">{{ hint }}</p>
		<div v-if="preview" class="flex items-center gap-2">
			<audio :src="preview" controls preload="metadata" class="h-10 w-full max-w-sm" />
			<button type="button" class="shrink-0 rounded-full bg-white p-1.5 text-slate-600 shadow ring-1 ring-slate-200 hover:text-rose-600" :aria-label="`Remove ${label.toLowerCase()}`" @click="audio = null">
				<X class="h-4 w-4" />
			</button>
		</div>
		<AudioRecorder v-else-if="recorderOpen" :max-seconds="maxSeconds" @captured="onCaptured" @cancel="recorderOpen = false" />
		<template v-else>
			<button type="button" class="inline-flex items-center gap-2 rounded-xl bg-white px-3.5 py-2.5 text-sm font-semibold text-facade-700 ring-1 ring-inset ring-slate-200 transition-colors hover:bg-slate-50" @click="recorderOpen = true">
				<Mic class="h-4 w-4" /> Record audio
			</button>
			<p class="mt-1 text-2xs text-facade-500">Up to {{ limit }}. Posting Staff Will Hear It.</p>
		</template>
	</div>
</template>
