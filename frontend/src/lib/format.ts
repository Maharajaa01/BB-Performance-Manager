/** Formatting in the site's conventions (dd-mm-yyyy, India). Server values are site-local times. */

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

/** "2026-11-14 18:05:00" (site time, no zone) -> Date in the browser's clock, same wall time. */
export function parse(value: string | null | undefined): Date | null {
	if (!value) return null
	const [d, t = "00:00:00"] = value.split(/[ T]/)
	const [y, m, day] = d!.split("-").map(Number)
	const [hh, mm, ss] = t.split(":").map((x) => Number.parseFloat(x))
	if (!y || !m || !day) return null
	return new Date(y, m - 1, day, hh || 0, mm || 0, Math.floor(ss || 0))
}

export function date(value: string | null | undefined): string {
	const d = parse(value)
	return d ? `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}` : ""
}

export function shortDate(value: string | null | undefined): string {
	const d = parse(value)
	return d ? `${d.getDate()} ${MONTHS[d.getMonth()]}` : ""
}

export function time(value: string | null | undefined): string {
	const d = parse(value)
	if (!d) return ""
	const h = d.getHours()
	const m = String(d.getMinutes()).padStart(2, "0")
	return `${h % 12 || 12}:${m} ${h < 12 ? "am" : "pm"}`
}

export function dateTime(value: string | null | undefined): string {
	return value ? `${date(value)}, ${time(value)}` : ""
}

/** Deadlines at midnight read as "end of 15 Nov 2026" (the last day you have), not "16 Nov, 12:00 am". */
export function deadline(value: string | null | undefined): string {
	const d = parse(value)
	if (!d) return ""
	if (d.getHours() === 0 && d.getMinutes() === 0) {
		const prev = new Date(d.getFullYear(), d.getMonth(), d.getDate() - 1)
		return `end of ${prev.getDate()} ${MONTHS[prev.getMonth()]} ${prev.getFullYear()}`
	}
	return dateTime(value)
}

/** Points never need more than one decimal; whole numbers stay whole. */
export function points(n: number | null | undefined): string {
	const v = Number(n ?? 0)
	return Number.isInteger(v) ? String(v) : v.toFixed(1)
}

export function plural(n: number, one: string, many = `${one}s`): string {
	return `${n} ${n === 1 ? one : many}`
}

/** 1 -> "1st", 2 -> "2nd", 11 -> "11th". */
export function ordinal(n: number | null | undefined): string {
	if (!n) return "-"
	const s = ["th", "st", "nd", "rd"]
	const v = n % 100
	return n + (s[(v - 20) % 10] || s[v] || s[0])
}

/** Relative wording for deadlines: "in 3 hours", "2 days ago". */
export function relative(value: string | null | undefined, now = new Date()): string {
	const d = parse(value)
	if (!d) return ""
	const diff = Math.round((d.getTime() - now.getTime()) / 60000)
	const abs = Math.abs(diff)
	const unit = abs < 60 ? plural(abs, "minute") : abs < 1440 ? plural(Math.round(abs / 60), "hour") : plural(Math.round(abs / 1440), "day")
	if (abs < 1) return "now"
	return diff > 0 ? `in ${unit}` : `${unit} ago`
}

/** mm:ss or h:mm:ss for countdowns. */
export function clock(seconds: number): string {
	const s = Math.max(0, Math.floor(seconds))
	const h = Math.floor(s / 3600)
	const m = Math.floor((s % 3600) / 60)
	const r = String(s % 60).padStart(2, "0")
	return h ? `${h}:${String(m).padStart(2, "0")}:${r}` : `${m}:${r}`
}

export function initials(name: string | null | undefined): string {
	const words = (name || "").trim().split(/\s+/).filter((w) => w.replace(/\./g, "").length > 1)
	const pick = words.length ? words : (name || "").trim().split(/\s+/)
	return pick
		.slice(0, 2)
		.map((w) => w[0]!.toUpperCase())
		.join("")
}
