import { defineStore } from "pinia"

export type ToastTone = "success" | "error" | "info"
export interface Toast {
	id: number
	message: string
	tone: ToastTone
}

let seq = 0

/** Short confirmations ("Saved", "Submitted"). Errors stay longer so they can be read. */
export const useToast = defineStore("toast", {
	state: () => ({ items: [] as Toast[] }),
	actions: {
		show(message: string, tone: ToastTone = "success") {
			const id = ++seq
			this.items.push({ id, message, tone })
			window.setTimeout(() => this.dismiss(id), tone === "error" ? 6000 : 3000)
		},
		success(message: string) {
			this.show(message, "success")
		},
		error(e: unknown) {
			this.show(e instanceof Error ? e.message : String(e), "error")
		},
		dismiss(id: number) {
			this.items = this.items.filter((t) => t.id !== id)
		},
	},
})
