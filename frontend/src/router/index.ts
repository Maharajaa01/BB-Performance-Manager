import { createRouter, createWebHistory } from "vue-router"

import { useSession } from "@/stores/session"

declare module "vue-router" {
	interface RouteMeta {
		title?: string
		/** sign-in page: no app shell, no boot data */
		public?: boolean
		/** detail pages: phones show a back button and hide the tab bar */
		sub?: boolean
		backTo?: string
		/** sidebar/tab item this page belongs to */
		nav?: string
		/** needs a management role (the server enforces it; this only avoids a dead end) */
		management?: boolean
		/** needs to be an employee (own mistakes, worklists, tests...) */
		employee?: boolean
		reviewer?: boolean
	}
}

const v = (name: string) => () => import(`../views/${name}.vue`)

export const router = createRouter({
	history: createWebHistory("/performance/"),
	scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 },
	routes: [
		{ path: "/login", name: "login", component: v("LoginView"), meta: { title: "Sign in", public: true } },
		{ path: "/", name: "home", component: v("HomeView"), meta: { title: "Home" } },
		{ path: "/leaderboard", name: "leaderboard", component: v("LeaderboardView"), meta: { title: "Leaderboard" } },
		{
			path: "/people/:employee",
			name: "person",
			component: v("PersonView"),
			props: true,
			meta: { title: "Performance history", sub: true, backTo: "/leaderboard", nav: "leaderboard" },
		},
		{ path: "/me/history", name: "my-history", component: v("PersonView"), meta: { title: "My history", sub: true, backTo: "/", nav: "home" } },

		{ path: "/mistakes", name: "mistakes", component: v("MyMistakesView"), meta: { title: "My mistakes", employee: true } },
		{
			path: "/mistakes/:name",
			name: "mistake",
			component: v("MistakeDetailView"),
			props: true,
			meta: { title: "Mistake", sub: true, backTo: "/mistakes", nav: "mistakes" },
		},
		{ path: "/worklists", name: "worklists", component: v("MyWorklistsView"), meta: { title: "My worklists", employee: true } },
		{
			path: "/worklists/:name",
			name: "worklist",
			component: v("WorklistDetailView"),
			props: true,
			meta: { title: "Worklist", sub: true, backTo: "/worklists", nav: "worklists" },
		},
		{ path: "/exams", name: "exams", component: v("MyExamsView"), meta: { title: "GK tests", employee: true } },
		{
			path: "/exams/:name/take",
			name: "exam-take",
			component: v("ExamTakeView"),
			props: true,
			meta: { title: "GK test", sub: true, backTo: "/exams", nav: "exams", employee: true },
		},
		{
			path: "/exams/:name",
			name: "exam",
			component: v("ExamResultView"),
			props: true,
			meta: { title: "Test result", sub: true, backTo: "/exams", nav: "exams" },
		},
		{ path: "/meetings", name: "meetings", component: v("MyMeetingsView"), meta: { title: "My meetings", employee: true } },
		{
			path: "/meetings/:name",
			name: "meeting",
			component: v("MeetingDetailView"),
			props: true,
			meta: { title: "Meeting", sub: true, backTo: "/meetings", nav: "meetings" },
		},
		{ path: "/referrals", name: "referrals", component: v("MyReferralsView"), meta: { title: "Refer a candidate", employee: true } },
		{
			path: "/referrals/:name",
			name: "referral",
			component: v("ReferralDetailView"),
			props: true,
			meta: { title: "Referral", sub: true, backTo: "/referrals", nav: "referrals" },
		},
		{ path: "/notifications", name: "notifications", component: v("NotificationsView"), meta: { title: "Notifications" } },
		{ path: "/more", name: "more", component: v("MoreView"), meta: { title: "More" } },

		{ path: "/team/mistakes", name: "team-mistakes", component: v("TeamMistakesView"), meta: { title: "Team mistakes", management: true } },
		{ path: "/team/disputes", name: "team-disputes", component: v("DisputesView"), meta: { title: "Disputes", management: true } },
		{ path: "/team/meetings", name: "team-meetings", component: v("TeamMeetingsView"), meta: { title: "Meetings", management: true } },
		{ path: "/team/verify", name: "team-verify", component: v("VerifyWorklistsView"), meta: { title: "Verify worklists", management: true } },
		{ path: "/team/exams", name: "team-exams", component: v("TeamExamsView"), meta: { title: "GK tests", management: true } },
		{ path: "/team/failed-tests", name: "team-failed-tests", component: v("FailedTestsView"), meta: { title: "Failed tests", management: true } },
		{ path: "/team/questions", name: "team-questions", component: v("QuestionImportView"), meta: { title: "Question import", management: true } },
		{ path: "/team/referrals", name: "team-referrals", component: v("ReviewReferralsView"), meta: { title: "Referrals", reviewer: true } },

		{ path: "/:pathMatch(.*)*", name: "not-found", component: v("NotFoundView"), meta: { title: "Not found" } },
	],
})

const isGuest = () => window.bbperf_guest === 1

router.beforeEach(async (to) => {
	if (isGuest() && !to.meta.public) {
		return { name: "login", query: to.fullPath !== "/" ? { redirect: to.fullPath } : {} }
	}
	if (to.meta.public) return true
	const session = useSession()
	if (!session.boot && !session.error) await session.load()
	if (!session.boot) return true // App.vue shows the error with a retry
	if (to.meta.management && !session.roles.management) return { name: "home" }
	if (to.meta.reviewer && !session.roles.referral_reviewer) return { name: "home" }
	if (to.meta.employee && !session.isEmployee) return { name: "home" }
	return true
})

router.afterEach((to) => {
	document.title = to.meta.title ? `${to.meta.title} - BB Performance` : "BB Performance"
})
