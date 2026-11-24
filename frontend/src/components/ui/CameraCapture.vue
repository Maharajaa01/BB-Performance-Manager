<script setup lang="ts">
import { Camera, RefreshCw } from "lucide-vue-next"
import { onBeforeUnmount, onMounted, ref } from "vue"

import AppButton from "@/components/ui/AppButton.vue"

/** Live camera view that captures one JPEG. Falls back to the device's camera picker when the browser cannot stream. */
const props = withDefaults(defineProps<{ facing?: "environment" | "user" }>(), { facing: "environment" })
const emit = defineEmits<{ captured: [file: File]; cancel: [] }>()

const video = ref<HTMLVideoElement | null>(null)
const fallbackInput = ref<HTMLInputElement | null>(null)
const ready = ref(false)
const error = ref("")
const canStream = typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia && window.isSecureContext
let stream: MediaStream | null = null
const facing = ref<"environment" | "user">(props.facing)
const multipleCams = ref(false)

function stop() {
	stream?.getTracks().forEach((t) => t.stop())
	stream = null
	ready.value = false
}

async function start() {
	stop()
	error.value = ""
	try {
		stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: facing.value }, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false })
		if (video.value) {
			video.value.srcObject = stream
			await video.value.play()
		}
		ready.value = true
		const devices = await navigator.mediaDevices.enumerateDevices()
		multipleCams.value = devices.filter((d) => d.kind === "videoinput").length > 1
	} catch (e) {
		const name = (e as DOMException).name
		error.value =
			name === "NotAllowedError"
				? "Camera access was blocked. Allow the camera for this site in your browser settings, then try again."
				: name === "NotFoundError"
					? "No camera was found on this device."
					: "The camera could not be started. It may be in use by another app."
	}
}

function flip() {
	facing.value = facing.value === "environment" ? "user" : "environment"
	start()
}

function capture() {
	const v = video.value
	if (!v || !v.videoWidth) return
	const max = 1920
	const scale = Math.min(1, max / Math.max(v.videoWidth, v.videoHeight))
	const canvas = document.createElement("canvas")
	canvas.width = Math.round(v.videoWidth * scale)
	canvas.height = Math.round(v.videoHeight * scale)
	canvas.getContext("2d")?.drawImage(v, 0, 0, canvas.width, canvas.height)
	canvas.toBlob(
		(blob) => {
			if (!blob) return
			stop()
			emit("captured", new File([blob], `photo-${Date.now()}.jpg`, { type: "image/jpeg" }))
		},
		"image/jpeg",
		0.85,
	)
}

function onFallback(e: Event) {
	const f = (e.target as HTMLInputElement).files?.[0]
	if (fallbackInput.value) fallbackInput.value.value = ""
	if (f) emit("captured", f)
}

onMounted(() => {
	if (canStream) start()
	else fallbackInput.value?.click()
})
onBeforeUnmount(stop)
</script>

<template>
	<div class="space-y-3">
		<template v-if="canStream">
			<div class="relative overflow-hidden rounded-xl bg-slate-900 ring-1 ring-slate-200">
				<video ref="video" playsinline muted class="aspect-[4/3] w-full object-cover" :class="facing === 'user' && '-scale-x-100'" />
				<p v-if="!ready && !error" class="absolute inset-0 grid place-items-center text-sm font-semibold text-white/80">Starting camera…</p>
				<p v-if="error" role="alert" class="absolute inset-0 grid place-items-center p-4 text-center text-sm font-semibold text-white">{{ error }}</p>
				<button v-if="ready && multipleCams" type="button" class="absolute right-2 top-2 rounded-full bg-black/50 p-2 text-white hover:bg-black/70" aria-label="Switch camera" @click="flip">
					<RefreshCw class="h-4 w-4" />
				</button>
			</div>
			<div class="flex gap-2.5">
				<AppButton variant="ghost" @click="emit('cancel')">Cancel</AppButton>
				<AppButton v-if="error" variant="ghost" @click="start">Try again</AppButton>
				<AppButton class="flex-1" :disabled="!ready" @click="capture"><Camera class="h-4 w-4" /> Capture</AppButton>
			</div>
		</template>
		<template v-else>
			<input ref="fallbackInput" type="file" accept="image/*" :capture="facing" class="sr-only" @change="onFallback" />
			<div class="flex gap-2.5">
				<AppButton variant="ghost" @click="emit('cancel')">Cancel</AppButton>
				<AppButton class="flex-1" @click="fallbackInput?.click()"><Camera class="h-4 w-4" /> Open camera</AppButton>
			</div>
		</template>
	</div>
</template>
