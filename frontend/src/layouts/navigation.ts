import {
	AlertTriangle,
	Bell,
	BookOpenCheck,
	ClipboardCheck,
	ClipboardList,
	FileSpreadsheet,
	Gavel,
	Home,
	ListChecks,
	RotateCcw,
	MoreHorizontal,
	Trophy,
	UserPlus,
	Users,
} from "lucide-vue-next"
import type { Component } from "vue"
import type { RouteLocationNormalizedLoaded } from "vue-router"

import type { Boot } from "@/api/types"

export interface NavItem {
	key: string
	label: string
	to: string
	icon: Component
}
export interface NavGroup {
	title: string
	items: NavItem[]
}

type Roles = Boot["roles"]

/** Sidebar groups. "Mine" is everyone's own work; "Team" needs a management role. */
export function navFor(roles: Roles, isEmployee: boolean): NavGroup[] {
	const mine: NavItem[] = [
		{ key: "home", label: "Home", to: "/", icon: Home },
		{ key: "leaderboard", label: "Leaderboard", to: "/leaderboard", icon: Trophy },
	]
	if (isEmployee) {
		mine.push(
			{ key: "mistakes", label: "My mistakes", to: "/mistakes", icon: AlertTriangle },
			{ key: "worklists", label: "My worklists", to: "/worklists", icon: ListChecks },
			{ key: "exams", label: "GK tests", to: "/exams", icon: BookOpenCheck },
			{ key: "meetings", label: "My meetings", to: "/meetings", icon: Users },
			{ key: "referrals", label: "Refer a candidate", to: "/referrals", icon: UserPlus },
		)
	}
	mine.push({ key: "notifications", label: "Notifications", to: "/notifications", icon: Bell })
	const groups: NavGroup[] = [{ title: isEmployee ? "Mine" : "Overview", items: mine }]
	const team: NavItem[] = []
	if (roles.management) {
		team.push(
			{ key: "team-mistakes", label: "Mistakes", to: "/team/mistakes", icon: ClipboardList },
			{ key: "team-disputes", label: "Disputes", to: "/team/disputes", icon: Gavel },
			{ key: "team-meetings", label: "Meetings", to: "/team/meetings", icon: Users },
			{ key: "team-verify", label: "Verify worklists", to: "/team/verify", icon: ClipboardCheck },
			{ key: "team-exams", label: "GK tests", to: "/team/exams", icon: BookOpenCheck },
			{ key: "team-failed-tests", label: "Failed tests", to: "/team/failed-tests", icon: RotateCcw },
			{ key: "team-questions", label: "Question import", to: "/team/questions", icon: FileSpreadsheet },
		)
	}
	if (roles.referral_reviewer) team.push({ key: "team-referrals", label: "Referrals", to: "/team/referrals", icon: UserPlus })
	if (team.length) groups.push({ title: "Team", items: team })
	return groups
}

/** Bottom tab bar on phones: the most-used places, plus More. */
export function tabsFor(roles: Roles, isEmployee: boolean): NavItem[] {
	const tabs: NavItem[] = [
		{ key: "home", label: "Home", to: "/", icon: Home },
		{ key: "leaderboard", label: "Rankings", to: "/leaderboard", icon: Trophy },
	]
	if (isEmployee) {
		tabs.push(
			{ key: "worklists", label: "Worklists", to: "/worklists", icon: ListChecks },
			{ key: "exams", label: "GK Tests", to: "/exams", icon: BookOpenCheck },
		)
	}
	if (roles.management) tabs.push({ key: "team-mistakes", label: "Team", to: "/team/mistakes", icon: ClipboardList })
	else if (isEmployee) tabs.push({ key: "mistakes", label: "Mistakes", to: "/mistakes", icon: AlertTriangle })
	tabs.push({ key: "more", label: "More", to: "/more", icon: MoreHorizontal })
	return tabs
}

/** Which nav key a route belongs to (detail pages light up their list). */
export function activeKey(route: RouteLocationNormalizedLoaded): string {
	return (route.meta.nav as string | undefined) || String(route.name || "")
}
