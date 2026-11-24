<script setup lang="ts">
import { Camera, X } from "lucide-vue-next"
import { onBeforeUnmount, ref, watch } from "vue"

import CameraCapture from "@/components/ui/CameraCapture.vue"
import { useToast } from "@/stores/toast"

/** A required photo taken with the camera, held locally (v-model) until the form is saved. */
const props = withDefaults(defineProps<{ label: string; hint?: string; facing?: "environment" | "user"; maxBytes?: number }>(), {
	hint: "",
	facing: "environment",
	maxBytes: 5 * 1024 * 1024,
})
const photo = defineModel<File | null>({ default: null })
const toast = useToast()
const cameraOpen = ref(false)
const preview = ref("")

watch(
	photo,
	(f) => {
		if (preview.value) URL.revokeObjectURL(preview.value)
		preview.value = f ? URL.createObjectURL(f) : ""
	},
	{ immediate: true },
)
onBeforeUnmount(() => preview.value && URL.revokeObjectURL(preview.value))

function onCaptured(f: File) {
	cameraOpen.value = false
	if (!/^image\/(jpeg|png|webp)$/.test(f.type)) return toast.error("Take the photo as JPG, PNG or WebP.")
	if (f.size > props.maxBytes) return toast.error("The photo is larger than 5 MB.")
	photo.value = f
}
</script>

<template>
	<div>
		<p class="label">{{ label }}</p>
		<p v-if="hint" class="-mt-0.5 mb-2 text-xs text-facade-500">{{ hint }}</p>
		<div v-if="preview" class="relative inline-block">
			<img :src="preview" :alt="label" class="h-32 w-auto max-w-full rounded-xl object-cover ring-1 ring-slate-200" />
			<button type="button" class="absolute -right-2 -top-2 rounded-full bg-white p-1 text-slate-600 shadow ring-1 ring-slate-200 hover:text-rose-600" :aria-label="`Remove ${label.toLowerCase()}`" @click="photo = null">
				<X class="h-4 w-4" />
			</button>
		</div>
		<CameraCapture v-else-if="cameraOpen" :facing="facing" @captured="onCaptured" @cancel="cameraOpen = false" />
		<template v-else>
			<button type="button" class="inline-flex items-center gap-2 rounded-xl bg-white px-3.5 py-2.5 text-sm font-semibold text-facade-700 ring-1 ring-inset ring-slate-200 transition-colors hover:bg-slate-50" @click="cameraOpen = true">
				<Camera class="h-4 w-4" /> {{ facing === "user" ? "Take a selfie" : "Take a photo" }}
			</button>
			<p class="mt-1 text-2xs text-facade-500">Up to 5 MB. The employee will see it.</p>
		</template>
	</div>
</template>
