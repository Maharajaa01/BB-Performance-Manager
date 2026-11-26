import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import type { MistakeOptions } from "@/api/types"
import RecordMistakeForm from "@/components/mistakes/RecordMistakeForm.vue"

const mockOptions: MistakeOptions = {
	categories: [
		{ name: "Attendance", description: "Attendance and punctuality" },
		{ name: "Discipline", description: "Workplace conduct" },
		{ name: "Cleanliness", description: "Hygiene and order" },
	],
	mistakes: [
		{
			name: "MIS-001",
			mistake_name: "Late Arrival",
			category: "Attendance",
			default_points: 1,
			description: "Arriving after grace period",
		},
		{
			name: "MIS-002",
			mistake_name: "Missing Uniform",
			category: "Discipline",
			default_points: 2,
			description: "Improper dress code",
		},
		{
			name: "MIS-003",
			mistake_name: "Unclean Workstation",
			category: "Cleanliness",
			default_points: 0.5,
			description: "Desk not cleaned before shift end",
		},
	],
	employees: [
		{
			name: "EMP-001",
			employee_name: "John Doe",
			image: null,
			department: "Support",
			designation: "Agent",
		},
	],
	identifiers: [
		{
			name: "EMP-002",
			employee_name: "Jane Supervisor",
			image: null,
			department: "Support",
			designation: "Lead",
		},
	],
	allow_points_override: false,
}

vi.mock("@/api/epms", () => ({
	mistakeOptions: vi.fn(() => Promise.resolve(mockOptions)),
	recordMistake: vi.fn(),
}))

vi.mock("@/lib/useLoad", () => ({
	requestId: () => "mock-request-id",
}))

describe("RecordMistakeForm - Searchable Mistake Type", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
	})

	it("keeps the mistake list closed until the search box is focused", async () => {
		const wrapper = mount(RecordMistakeForm)
		await nextTick()
		await nextTick()

		const searchInput = wrapper.find<HTMLInputElement>('input[placeholder*="Search mistake type"]')
		expect(searchInput.exists()).toBe(true)
		expect(wrapper.text()).not.toContain("Late Arrival")

		await searchInput.trigger("focus")

		const buttons = wrapper.findAll("button")
		const mistakeButtons = buttons.filter((b) => b.text().includes("Late Arrival") || b.text().includes("Missing Uniform"))
		expect(mistakeButtons.length).toBe(2)
	})

	it("filters mistake types by search query matching mistake name", async () => {
		const wrapper = mount(RecordMistakeForm)
		await nextTick()
		await nextTick()

		const searchInput = wrapper.find<HTMLInputElement>('input[placeholder*="Search mistake type"]')
		await searchInput.setValue("uniform")

		const mistakeButtons = wrapper.findAll("button").filter((b) => b.text().includes("Missing Uniform"))
		expect(mistakeButtons.length).toBe(1)
		expect(wrapper.text()).not.toContain("Late Arrival")
	})

	it("filters mistake types by description", async () => {
		const wrapper = mount(RecordMistakeForm)
		await nextTick()
		await nextTick()

		const searchInput = wrapper.find<HTMLInputElement>('input[placeholder*="Search mistake type"]')
		await searchInput.setValue("grace period")

		expect(wrapper.text()).toContain("Late Arrival")
		expect(wrapper.text()).not.toContain("Missing Uniform")
	})

	it("selects a mistake when clicked and shows the selected card with Change button", async () => {
		const wrapper = mount(RecordMistakeForm)
		await nextTick()
		await nextTick()

		await wrapper.find('input[placeholder*="Search mistake type"]').trigger("focus")
		const lateBtn = wrapper.findAll("button").find((b) => b.text().includes("Late Arrival"))
		expect(lateBtn).toBeDefined()
		await lateBtn!.trigger("click")

		expect(wrapper.text()).toContain("Late Arrival")
		expect(wrapper.find('input[placeholder*="Search mistake type"]').exists()).toBe(false)

		const changeBtn = wrapper.findAll("button").find((b) => b.text() === "Change")
		expect(changeBtn).toBeDefined()

		await changeBtn!.trigger("click")
		expect(wrapper.find('input[placeholder*="Search mistake type"]').exists()).toBe(true)
	})
})
