/**
 * Service worker registration, install prompt and update flow.
 *
 * The worker lives at /performance_sw.js (site root) so it can control /performance and /performance/*.
 * The scope is "/performance" (no trailing slash): Frappe redirects /performance/ to /performance, so a
 * "/performance/" scope would leave the home page out and installed apps would show a browser bar.
 * A new worker never takes over silently; it waits for the user to tap "Update".
 */
import { ref } from "vue"

type InstallPrompt = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> }

export const updateReady = ref(false)
export const canInstall = ref(false)
export const online = ref(typeof navigator === "undefined" ? true : navigator.onLine)
let waiting: ServiceWorker | null = null
let deferredPrompt: InstallPrompt | null = null

export function registerServiceWorker(): void {
	if (!("serviceWorker" in navigator) || import.meta.env.DEV) return
	window.addEventListener("load", async () => {
		try {
			// reuse an existing registration of our worker instead of registering it again
			const existing = await navigator.serviceWorker.getRegistration("/performance")
			const current = existing && (existing.active || existing.waiting || existing.installing)
			const ours = !!current && new URL(current.scriptURL).pathname === "/performance_sw.js"
			const reg = ours && existing ? existing : await navigator.serviceWorker.register("/performance_sw.js", { scope: "/performance" })
			if (ours) reg.update().catch(() => undefined)
			const track = (w: ServiceWorker | null) => {
				w?.addEventListener("statechange", () => {
					if (w.state === "installed" && navigator.serviceWorker.controller) {
						waiting = w
						updateReady.value = true
					}
				})
			}
			if (reg.waiting && navigator.serviceWorker.controller) {
				waiting = reg.waiting
				updateReady.value = true
			}
			reg.addEventListener("updatefound", () => track(reg.installing))
			// look for a new build every 30 minutes while the app stays open
			setInterval(() => reg.update().catch(() => undefined), 30 * 60 * 1000)
		} catch (e) {
			console.warn("BB Performance: service worker registration failed", e)
		}
	})
	// Reload only when the user asked for the update. The very first install also fires
	// "controllerchange" (clients.claim()); reloading then would wipe whatever the user
	// was typing a second after the page opened.
	navigator.serviceWorker.addEventListener("controllerchange", () => {
		if (!updateRequested || reloading) return
		reloading = true
		window.location.reload()
	})
}

let updateRequested = false
let reloading = false

export function applyUpdate(): void {
	updateRequested = true
	if (waiting) waiting.postMessage({ type: "SKIP_WAITING" })
	else window.location.reload()
}

if (typeof window !== "undefined") {
	window.addEventListener("beforeinstallprompt", (e) => {
		e.preventDefault()
		deferredPrompt = e as InstallPrompt
		canInstall.value = true
	})
	window.addEventListener("appinstalled", () => {
		canInstall.value = false
		deferredPrompt = null
	})
	window.addEventListener("online", () => (online.value = true))
	window.addEventListener("offline", () => (online.value = false))
}

export async function promptInstall(): Promise<boolean> {
	if (!deferredPrompt) return false
	await deferredPrompt.prompt()
	const choice = await deferredPrompt.userChoice
	deferredPrompt = null
	canInstall.value = false
	return choice.outcome === "accepted"
}

export function isStandalone(): boolean {
	return (
		window.matchMedia?.("(display-mode: standalone)").matches ||
		(navigator as Navigator & { standalone?: boolean }).standalone === true
	)
}

/** iPhone/iPad Safari has no install prompt; users add the app from the Share menu. */
export function isIOS(): boolean {
	const ua = navigator.userAgent
	return /iPad|iPhone|iPod/.test(ua) || (ua.includes("Macintosh") && navigator.maxTouchPoints > 1)
}

/** Small per-device preferences (e.g. a dismissed install card). Never throws. */
export const prefs = {
	get(key: string): string | null {
		try {
			return window.localStorage.getItem(`bbperf:${key}`)
		} catch {
			return null
		}
	},
	set(key: string, value: string): void {
		try {
			window.localStorage.setItem(`bbperf:${key}`, value)
		} catch {
			/* private mode / storage blocked: fine */
		}
	},
}

/** App icon from public/icons (served under the build base). */
export const APP_ICON = `${import.meta.env.BASE_URL}icons/icon-192.png`
