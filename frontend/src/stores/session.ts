import { defineStore } from "pinia"

import { getBoot } from "@/api/epms"
import type { Boot } from "@/api/types"

/** First real name word, skipping initials ("S PREETHI" -> "Preethi", "Priya Raman" -> "Priya"). */
export function greetingName(full: string): string {
	const words = full.trim().split(/\s+/).filter(Boolean)
	const word = words.find((w) => w.replace(/\./g, "").length > 2) ?? words[0] ?? ""
	return word ? word[0]!.toUpperCase() + word.slice(1).toLowerCase() : ""
}

let inflight: Promise<void> | null = null

export const useSession = defineStore("session", {
	state: () => ({ boot: null as Boot | null, error: "" }),
	getters: {
		roles: (s) =>
			s.boot?.roles ?? {
				employee: false,
				manager: false,
				senior_manager: false,
				md: false,
				management: false,
				level: 0,
				referral_reviewer: false,
			},
		isEmployee(): boolean {
			return !!this.boot?.employee
		},
		isManagement(): boolean {
			return this.roles.management
		},
		firstName: (s) => greetingName(s.boot?.employee?.employee_name || s.boot?.full_name || ""),
		displayName: (s) => (s.boot?.employee?.employee_name || s.boot?.full_name || s.boot?.user || "").trim(),
		roleLabel(): string {
			const r = this.roles
			if (r.md) return "Managing Director"
			if (r.senior_manager) return "Senior Manager"
			if (r.manager) return "Manager"
			return "Staff"
		},
	},
	actions: {
		/** Concurrent callers (App.vue and the router guard) share one request. */
		load() {
			if (inflight) return inflight
			this.error = ""
			inflight = getBoot()
				.then((boot) => {
					this.boot = boot
				})
				.catch((e) => {
					this.error = (e as Error).message
				})
				.finally(() => {
					inflight = null
				})
			return inflight
		},
		setUnread(n: number) {
			if (this.boot) this.boot.unread_notifications = n
		},
	},
})
