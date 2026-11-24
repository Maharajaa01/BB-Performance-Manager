import { describe, expect, it } from "vitest"

import { clock, date, deadline, initials, ordinal, parse, plural, points, relative } from "@/lib/format"
import { greetingName } from "@/stores/session"

describe("format", () => {
	it("parses site-local times without shifting them", () => {
		const d = parse("2026-11-14 18:05:30")!
		expect([d.getFullYear(), d.getMonth(), d.getDate(), d.getHours(), d.getMinutes()]).toEqual([2026, 10, 14, 18, 5])
		expect(parse(null)).toBeNull()
	})
	it("formats dates the academy way", () => {
		expect(date("2026-11-04")).toBe("4 Nov 2026")
	})
	it("reads midnight deadlines as the end of the previous day", () => {
		expect(deadline("2026-11-16 00:00:00")).toBe("end of 15 Nov 2026")
		expect(deadline("2027-01-01 00:00:00")).toBe("end of 31 Dec 2026")
		expect(deadline("2026-11-16 23:59:00")).toBe("16 Nov 2026, 11:59 pm")
	})
	it("ordinals", () => {
		expect([1, 2, 3, 4, 11, 12, 13, 21, 22, 101].map(ordinal)).toEqual(["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "101st"])
		expect(ordinal(null)).toBe("-")
	})
	it("points keep whole numbers whole", () => {
		expect(points(3)).toBe("3")
		expect(points(0.5)).toBe("0.5")
		expect(points(null)).toBe("0")
	})
	it("plurals and countdowns", () => {
		expect(plural(1, "mistake")).toBe("1 mistake")
		expect(plural(2, "mistake")).toBe("2 mistakes")
		expect(clock(65)).toBe("1:05")
		expect(clock(3725)).toBe("1:02:05")
		expect(clock(-3)).toBe("0:00")
	})
	it("relative times", () => {
		const now = new Date(2026, 10, 14, 12, 0, 0)
		expect(relative("2026-11-14 15:00:00", now)).toBe("in 3 hours")
		expect(relative("2026-11-12 12:00:00", now)).toBe("2 days ago")
	})
	it("initials skip single-letter initials in Tamil-style names", () => {
		expect(initials("S PREETHI")).toBe("P")
		expect(initials("Arun Kumar")).toBe("AK")
		expect(greetingName("S PREETHI")).toBe("Preethi")
		expect(greetingName("Priya Raman")).toBe("Priya")
	})
})
