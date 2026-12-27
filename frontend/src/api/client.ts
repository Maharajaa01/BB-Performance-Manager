/**
 * Thin wrapper over Frappe whitelisted methods under bb_performance_manager.api.*
 * Callers name endpoints as "mistakes.get" rather than the full module path.
 */


const PREFIX = "/api/method/bb_performance_manager.api."

export class ApiError extends Error {
	status: number
	excType: string

	constructor(message: string, status = 0, excType = "") {
		super(message)
		this.name = "ApiError"
		this.status = status
		this.excType = excType
	}

	get isNetwork(): boolean {
		return this.status === 0
	}
	get isPermission(): boolean {
		return this.status === 403 || /PermissionError/.test(this.excType)
	}
	get isNotFound(): boolean {
		return this.status === 404 || /DoesNotExistError/.test(this.excType)
	}
}

function csrfToken(): string | null {
	const t = window.csrf_token
	return t && t !== "None" && !t.startsWith("{{") ? t : null
}

function htmlToText(html: string): string {
	const div = document.createElement("div")
	div.innerHTML = html.replace(/<br\s*\/?>/gi, "\n")
	return (div.textContent || "").trim()
}

/** Frappe sends user-facing errors as JSON strings inside `_server_messages`. */
export function parseServerMessages(raw: unknown): string[] {
	if (typeof raw !== "string" || !raw) return []
	try {
		return (JSON.parse(raw) as unknown[])
			.map((entry) => {
				const parsed = (typeof entry === "string" ? JSON.parse(entry) : entry) as { message?: string }
				return htmlToText(String(parsed.message ?? ""))
			})
			.filter(Boolean)
	} catch {
		return []
	}
}

export function errorFromPayload(status: number, payload: Record<string, unknown> | null): ApiError {
	const messages = parseServerMessages(payload?._server_messages)
	let message = messages[messages.length - 1]
	if (!message) {
		if (status === 403) message = "You do not have permission to do that."
		else if (status === 404) message = "That record could not be found."
		else if (status === 413) message = "This file is too large."
		else if (status >= 500) message = "The server ran into a problem. Please try again shortly."
		else message = "Something went wrong. Please try again."
	}
	return new ApiError(message, status, String(payload?.exc_type ?? ""))
}

/** In-app path ("/mistakes/MIS-26-00001") for the current location, used as the post-login target. */
export function currentAppPath(): string {
	const path = window.location.pathname.replace(/^\/performance/, "") || "/"
	return path + window.location.search
}

export function loginUrl(redirect = currentAppPath()): string {
	return redirect && redirect !== "/" && !redirect.startsWith("/login")
		? `/performance/login?redirect=${encodeURIComponent(redirect)}`
		: "/performance/login"
}

function handleSessionExpiry(status: number, payload: Record<string, unknown> | null) {
	const text = String(payload?.exception ?? "") + String(payload?.session_expired ?? "")
	if (status === 403 && /Login to access|session_expired|SessionExpired/i.test(text)) {
		if (!window.location.pathname.startsWith("/performance/login")) window.location.replace(loginUrl())
	}
}

function parse(text: string): Record<string, unknown> | null {
	if (!text) return null
	try {
		return JSON.parse(text)
	} catch {
		return null
	}
}

export async function call<T>(
	name: string,
	args: Record<string, unknown> = {},
	opts: { method?: "GET" | "POST"; signal?: AbortSignal } = {},
): Promise<T> {
	const method = opts.method ?? "GET"
	const headers: Record<string, string> = { Accept: "application/json", "X-Requested-With": "XMLHttpRequest" }
	let url = PREFIX + name
	const init: RequestInit = { method, headers, credentials: "same-origin", signal: opts.signal, cache: "no-store" }

	if (method === "GET") {
		const params = new URLSearchParams()
		for (const [k, v] of Object.entries(args)) {
			if (v !== undefined && v !== null && v !== "") params.set(k, String(v))
		}
		const qs = params.toString()
		if (qs) url += `?${qs}`
	} else {
		headers["Content-Type"] = "application/json"
		const token = csrfToken()
		if (token) headers["X-Frappe-CSRF-Token"] = token
		init.body = JSON.stringify(args)
	}

	let response: Response
	try {
		response = await fetch(url, init)
	} catch (e) {
		if ((e as Error).name === "AbortError") throw e
		if (/taking too long/.test((e as Error).message)) throw new ApiError((e as Error).message)
		throw new ApiError("Cannot reach the server. Check your connection and try again.")
	}
	const payload = parse(await response.text())
	if (!response.ok) {
		handleSessionExpiry(response.status, payload)
		throw errorFromPayload(response.status, payload)
	}
	return (payload?.message ?? null) as T
}

/** Multipart upload with progress (fetch has no upload progress, so this uses XHR). */
export function upload<T>(
	name: string,
	file: Blob | null,
	fileName: string,
	fields: Record<string, string | { file: Blob; name: string }>,
	onProgress?: (fraction: number) => void,
): { promise: Promise<T>; abort: () => void } {
	const xhr = new XMLHttpRequest()
	const promise = new Promise<T>((resolve, reject) => {
		const form = new FormData()
		for (const [k, v] of Object.entries(fields)) {
			if (typeof v === "string") form.append(k, v)
			else form.append(k, v.file, v.name)
		}
		if (file) form.append("file", file, fileName)

		xhr.open("POST", PREFIX + name)
		xhr.withCredentials = true
		xhr.setRequestHeader("Accept", "application/json")
		xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest")
		const token = csrfToken()
		if (token) xhr.setRequestHeader("X-Frappe-CSRF-Token", token)

		xhr.upload.onprogress = (e) => {
			if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total)
		}
		xhr.timeout = 5 * 60_000
		xhr.ontimeout = () => reject(new ApiError("The upload is taking too long. Check your connection and try again."))
		xhr.onerror = () => reject(new ApiError("Upload failed. Check your connection and try again."))
		xhr.onabort = () => reject(new ApiError("Upload cancelled."))
		xhr.onload = () => {
			const payload = parse(xhr.responseText)
			if (xhr.status >= 200 && xhr.status < 300) resolve((payload?.message ?? null) as T)
			else {
				handleSessionExpiry(xhr.status, payload)
				reject(errorFromPayload(xhr.status, payload))
			}
		}
		xhr.send(form)
	})
	return { promise, abort: () => xhr.abort() }
}

/** Sign in through Frappe's standard login endpoint (same users, passwords and sessions as the ERP). */
export async function login(usr: string, pwd: string): Promise<void> {
	let response: Response
	try {
		response = await fetch("/api/method/login", {
			method: "POST",
			credentials: "same-origin",
			headers: { "Content-Type": "application/json", Accept: "application/json" },
			body: JSON.stringify({ usr, pwd }),
		})
	} catch {
		throw new ApiError("Cannot reach the server. Check your connection and try again.")
	}
	const payload = parse(await response.text())
	if (!response.ok) {
		if (response.status === 401) throw new ApiError("Incorrect email, username or password.", 401)
		throw errorFromPayload(response.status, payload)
	}
	if (payload && (payload as { verification?: unknown }).verification) {
		throw new ApiError("Your account uses two-step sign-in. Please sign in from the main ERP login page.", 400)
	}
}

/** Only allow in-app paths after login (no open redirects). */
export function safeRedirect(raw: unknown): string {
	const value = typeof raw === "string" ? raw : ""
	if (!value.startsWith("/") || value.startsWith("//") || value.startsWith("/login")) return "/performance"
	return "/performance" + value
}

export async function logout(): Promise<void> {
	const token = csrfToken()
	await fetch("/api/method/logout", {
		method: "POST",
		credentials: "same-origin",
		headers: token ? { "X-Frappe-CSRF-Token": token } : {},
	}).catch(() => undefined)
}

/** Frappe's standard "forgot password" email. Always answers the same way (no account probing). */
export async function requestPasswordReset(user: string): Promise<void> {
	let response: Response
	try {
		response = await fetch("/api/method/frappe.core.doctype.user.user.reset_password", {
			method: "POST",
			credentials: "same-origin",
			headers: { "Content-Type": "application/json", Accept: "application/json" },
			body: JSON.stringify({ user }),
		})
	} catch {
		throw new ApiError("Cannot reach the server. Check your connection and try again.")
	}
	if (!response.ok) {
		if (response.status === 429) throw new ApiError("Too many requests. Please try again in an hour.", 429)
		throw errorFromPayload(response.status, parse(await response.text()))
	}
}
