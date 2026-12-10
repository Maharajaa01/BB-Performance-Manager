/** Mistake Master descriptions start with a per-category number: "4.steal" -> { no: 4, label: "steal" }. */
export function splitDescription(description: string | null | undefined): { no: number | null; label: string } {
	const r = /^\s*(\d+)\s*[.)\-:]?\s*(.*)$/s.exec(description || "")
	return r ? { no: Number(r[1]), label: r[2].trim() } : { no: null, label: (description || "").trim() }
}
