import { defineStore } from "pinia"

export interface ConfirmOptions {
	title: string
	message?: string
	confirmLabel?: string
	cancelLabel?: string
	tone?: "default" | "danger"
}

/** One promise-based confirmation dialog for the whole app (rendered by ConfirmHost). */
export const useConfirm = defineStore("confirm", {
	state: () => ({ open: false, options: null as ConfirmOptions | null, resolve: null as ((ok: boolean) => void) | null }),
	actions: {
		ask(options: ConfirmOptions): Promise<boolean> {
			this.resolve?.(false)
			this.options = options
			this.open = true
			return new Promise((resolve) => {
				this.resolve = resolve
			})
		},
		answer(ok: boolean) {
			this.resolve?.(ok)
			this.resolve = null
			this.open = false
		},
	},
})
