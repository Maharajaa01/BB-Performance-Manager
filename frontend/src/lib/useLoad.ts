import { ref, shallowRef } from "vue"

/** Load data with loading / error / retry state. A newer load wins over an older one still running. */
export function useLoad<T>(fn: () => Promise<T>, { immediate = true } = {}) {
	const data = shallowRef<T | null>(null)
	const loading = ref(false)
	const error = ref("")
	let seq = 0

	async function load() {
		const mine = ++seq
		loading.value = true
		error.value = ""
		try {
			const result = await fn()
			if (mine === seq) data.value = result
		} catch (e) {
			if (mine === seq) error.value = (e as Error).message
		} finally {
			if (mine === seq) loading.value = false
		}
	}
	if (immediate) void load()
	return { data, loading, error, load }
}

/** A stable random id per submission so a retried request is recognised by the server. */
export function requestId(): string {
	const bytes = new Uint8Array(12)
	crypto.getRandomValues(bytes)
	return "pm-" + Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")
}
