/**
 * Keeps the app from getting stuck.
 *
 * 1. Every server call has a time limit. Without one, a call that loses its connection
 *    half way (weak signal, phone waking up) leaves the screen loading for ever.
 * 2. After an update the old build's screen files are gone, so an app left open cannot
 *    load its next screen and taps do nothing. The wanted page is then opened afresh.
 */
import type { Router } from "vue-router"

const READ_LIMIT = 30_000
const SAVE_LIMIT = 60_000
const UPLOAD_LIMIT = 5 * 60_000
const SLOW = "The server is taking too long to respond. Check your connection and try again."
const SLOW_SAVE = SLOW + " If you were saving, check first whether it was saved."
const READS = /\.(get|list|search|load|fetch|find|count|dashboard|boot|bootstrap|summary|report)[a-z_]*$/

export function installNetGuard(): void {
	const plainFetch = window.fetch.bind(window)
	window.fetch = async (input: RequestInfo | URL, init: RequestInit = {}) => {
		const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url
		const url = new URL(raw, window.location.href)
		if (url.origin !== window.location.origin || !url.pathname.startsWith("/api/")) return plainFetch(input, init)

		const method = (init.method || (input instanceof Request ? input.method : "GET")).toUpperCase()
		const read = method === "GET" || READS.test(url.pathname)
		const limit = init.body instanceof FormData ? UPLOAD_LIMIT : read ? READ_LIMIT : SAVE_LIMIT
		const controller = new AbortController()
		const timer = setTimeout(() => controller.abort(new TypeError(read ? SLOW : SLOW_SAVE)), limit)
		const outer = init.signal
		const cancel = () => controller.abort(outer!.reason)
		if (outer?.aborted) cancel()
		else outer?.addEventListener("abort", cancel, { once: true })
		try {
			const res = await plainFetch(input, { ...init, signal: controller.signal })
			// the limit covers the whole reply, not only its first byte
			const body = await res.arrayBuffer()
			const empty = [204, 205, 304].includes(res.status)
			return new Response(empty ? null : body, { status: res.status, statusText: res.statusText, headers: res.headers })
		} finally {
			clearTimeout(timer)
			outer?.removeEventListener("abort", cancel)
		}
	}
}

const FILE_GONE =
	/Failed to fetch dynamically imported module|error loading dynamically imported module|Importing a module script failed|Unable to preload CSS/i

export function recoverMissingScreens(router: Router, key: string): void {
	router.onError((error, to) => {
		if (!FILE_GONE.test(String((error as Error)?.message ?? error))) return
		const target = router.resolve(to).href
		// once per page, so a real outage cannot reload for ever
		if (sessionStorage.getItem(key) === target) return
		sessionStorage.setItem(key, target)
		window.location.assign(target)
	})
	router.afterEach((_to, _from, failure) => {
		if (!failure) sessionStorage.removeItem(key)
	})
}
