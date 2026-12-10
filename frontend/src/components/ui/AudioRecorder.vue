<script setup lang="ts">
import { Mic, Square } from "lucide-vue-next"
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import AppButton from "@/components/ui/AppButton.vue"
import { ACK_STATEMENT } from "@/lib/acknowledgement"

/** Records one short voice clip with the microphone. Falls back to the device's recorder picker when the browser cannot record. */
const props = withDefaults(defineProps<{ maxSeconds?: number }>(), { maxSeconds: 60 })
const emit = defineEmits<{ captured: [file: File]; cancel: [] }>()

const fallbackInput = ref<HTMLInputElement | null>(null)
const canRecord =
	typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined" && window.isSecureContext
const recording = ref(false)
const starting = ref(false)
const seconds = ref(0)
const error = ref("")
let stream: MediaStream | null = null
let recorder: MediaRecorder | null = null
let chunks: Blob[] = []
let timer: number | undefined

// Chrome/Firefox/Android record WebM or OGG (Opus); Safari/iOS records MP4 (AAC).
const TYPES: [string, string][] = [
	["audio/webm;codecs=opus", "webm"],
	["audio/webm", "webm"],
	["audio/ogg;codecs=opus", "ogg"],
	["audio/mp4", "m4a"],
]
const chosen = TYPES.find(([t]) => typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported?.(t))

const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`
const clock = computed(() => `${mmss(seconds.value)} / ${mmss(props.maxSeconds)}`)

function release() {
	window.clearInterval(timer)
	stream?.getTracks().forEach((t) => t.stop())
	stream = null
}

async function start() {
	error.value = ""
	starting.value = true
	try {
		stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true }, video: false })
		chunks = []
		recorder = chosen ? new MediaRecorder(stream, { mimeType: chosen[0], audioBitsPerSecond: 64000 }) : new MediaRecorder(stream)
		recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data)
		recorder.onstop = () => {
			release()
			recording.value = false
			const type = (recorder?.mimeType || chosen?.[0] || "audio/webm").split(";")[0]
			const ext = TYPES.find(([t]) => t.split(";")[0] === type)?.[1] ?? "webm"
			const blob = new Blob(chunks, { type })
			if (!blob.size) {
				error.value = "Nothing was recorded. Try again."
				return
			}
			emit("captured", new File([blob], `acknowledgement-${Date.now()}.${ext}`, { type }))
		}
		recorder.start()
		recording.value = true
		seconds.value = 0
		timer = window.setInterval(() => {
			seconds.value++
			if (seconds.value >= props.maxSeconds) stop()
		}, 1000)
	} catch (e) {
		release()
		const name = (e as DOMException).name
		error.value =
			name === "NotAllowedError"
				? "Microphone access was blocked. Allow the microphone for this site in your browser settings, then try again."
				: name === "NotFoundError"
					? "No microphone was found on this device."
					: "The microphone could not be started. It may be in use by another app."
	} finally {
		starting.value = false
	}
}

function stop() {
	if (recorder && recorder.state !== "inactive") recorder.stop()
}

function cancel() {
	if (recorder) recorder.onstop = null
	stop()
	release()
	emit("cancel")
}

function onFallback(e: Event) {
	const f = (e.target as HTMLInputElement).files?.[0]
	if (fallbackInput.value) fallbackInput.value.value = ""
	if (f) emit("captured", f)
}

onMounted(() => {
	if (!canRecord) fallbackInput.value?.click()
})
onBeforeUnmount(() => {
	if (recorder) recorder.onstop = null
	stop()
	release()
})
</script>

<template>
	<div class="space-y-3">
		<div class="rounded-xl bg-indigo-50 p-4 ring-1 ring-indigo-200">
			<p class="text-2xs font-bold uppercase tracking-wider text-action-600">Ask the staff member to say</p>
			<p class="mt-1.5 text-base font-semibold leading-snug text-facade-800">“{{ ACK_STATEMENT }}”</p>
		</div>
		<template v-if="canRecord">
			<div v-if="recording" class="flex items-center gap-3 rounded-xl bg-rose-50 px-4 py-3 ring-1 ring-rose-200" role="status">
				<span class="relative flex h-3 w-3"><span class="absolute inline-flex h-full w-full animate-ping rounded-full bg-rose-400 opacity-75" /><span class="relative inline-flex h-3 w-3 rounded-full bg-rose-600" /></span>
				<span class="text-sm font-semibold text-rose-700">Recording… <span class="figure">{{ clock }}</span></span>
			</div>
			<p v-if="error" role="alert" class="rounded-xl bg-amber-50 p-3 text-xs font-medium text-amber-800">{{ error }}</p>
			<div class="flex gap-2.5">
				<AppButton variant="ghost" @click="cancel">Cancel</AppButton>
				<AppButton v-if="recording" class="flex-1" @click="stop"><Square class="h-4 w-4" /> Stop recording</AppButton>
				<AppButton v-else class="flex-1" :loading="starting" @click="start"><Mic class="h-4 w-4" /> Start recording</AppButton>
			</div>
		</template>
		<template v-else>
			<input ref="fallbackInput" type="file" accept="audio/*" capture="user" class="sr-only" @change="onFallback" />
			<div class="flex gap-2.5">
				<AppButton variant="ghost" @click="emit('cancel')">Cancel</AppButton>
				<AppButton class="flex-1" @click="fallbackInput?.click()"><Mic class="h-4 w-4" /> Open recorder</AppButton>
			</div>
		</template>
	</div>
</template>
