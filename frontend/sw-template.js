/**
 * BB Performance service worker.
 *
 * Source of truth: frontend/sw-template.js. Built into bb_performance_manager/www/performance_sw.js
 * by frontend/scripts/make-page.mjs, which stamps CACHE_VERSION and the PRECACHE list on every
 * build. Never edit www/performance_sw.js by hand.
 *
 * Rules, most important first:
 *   1. Performance data is never cached. /api/, /private/, /files/ and anything that is not a
 *      static build asset go straight to the network: mistakes, exam answers, resumes and
 *      evidence are never stored on the phone by this worker. Offline, nothing can be
 *      submitted, so no action can bypass the server's checks.
 *   2. Pages under /performance are network-only (the page carries a session CSRF token).
 *      Offline, a small built-in notice is shown instead.
 *   3. Hashed build assets are precached and served cache-first; their names change whenever
 *      their content does, so the app opens instantly on a slow connection.
 *   4. A new worker waits until the user taps "Update", so nobody loses a half-finished exam
 *      answer or form to a background reload.
 */

const CACHE_VERSION = "__CACHE_VERSION__"
const PRECACHE = __PRECACHE__
const CACHE = `bbperf-static-${CACHE_VERSION}`
const ASSET_PATH = "/assets/bb_performance_manager/performance/"
const APP_SCOPE = "/performance"

const OFFLINE_HTML = `<!doctype html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#E9ECE8"><title>Offline - BB Performance</title>
<style>
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#E9ECE8;color:#262A30;font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.c{max-width:22rem;padding:2rem}
img{width:3.5rem;height:3.5rem;border-radius:.75rem;margin:0 0 1.25rem;display:block}
h1{font-size:1.3rem;margin:0 0 .5rem}p{color:#4A5059;margin:0 0 1.5rem}
button{min-height:3rem;padding:0 1.5rem;border:0;border-radius:.6rem;background:#1F5BD8;color:#fff;font:inherit;font-weight:600;cursor:pointer}
</style></head><body><main class="c"><img src="${ASSET_PATH}icons/icon-192.png" alt="">
<h1>You're offline</h1>
<p>BB Performance needs a connection to load rankings and save your work. Nothing you submitted has been lost.</p>
<button onclick="location.reload()">Try again</button></main></body></html>`

self.addEventListener("install", (event) => {
	event.waitUntil(
		caches
			.open(CACHE)
			.then((cache) => cache.addAll(PRECACHE))
			.catch(() => undefined),
	)
})

self.addEventListener("activate", (event) => {
	event.waitUntil(
		caches
			.keys()
			.then((keys) => Promise.all(keys.filter((k) => k.startsWith("bbperf-") && k !== CACHE).map((k) => caches.delete(k))))
			.then(() => self.clients.claim()),
	)
})

self.addEventListener("message", (event) => {
	if (event.data && event.data.type === "SKIP_WAITING") self.skipWaiting()
})

self.addEventListener("fetch", (event) => {
	const req = event.request
	if (req.method !== "GET") return
	const url = new URL(req.url)
	if (url.origin !== self.location.origin) return

	// pages: network only, offline notice as fallback, never cached
	if (req.mode === "navigate" && (url.pathname === APP_SCOPE || url.pathname.startsWith(APP_SCOPE + "/"))) {
		event.respondWith(
			fetch(req).catch(
				() =>
					new Response(OFFLINE_HTML, {
						status: 503,
						headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
					}),
			),
		)
		return
	}

	// only our own static build output is ever cached
	if (!url.pathname.startsWith(ASSET_PATH)) return

	event.respondWith(
		caches.open(CACHE).then(async (cache) => {
			const key = url.pathname // manifest/icons carry ?v=<hash>; the path is the cache key
			const hit = await cache.match(key)
			const hashed = url.pathname.startsWith(ASSET_PATH + "assets/")
			if (hit && hashed) return hit
			const network = fetch(req)
				.then((res) => {
					if (res.ok && res.type === "basic") cache.put(key, res.clone())
					return res
				})
				.catch(() => hit || Response.error())
			return hit || network
		}),
	)
})
