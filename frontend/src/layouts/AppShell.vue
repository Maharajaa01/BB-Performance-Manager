<script setup lang="ts">
import { Bell, ChevronLeft, LogOut, Plus, WifiOff } from "lucide-vue-next"
import { computed, ref } from "vue"
import { useRoute, useRouter } from "vue-router"

import { logout } from "@/api/client"
import RecordMistakeForm from "@/components/mistakes/RecordMistakeForm.vue"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import SheetDialog from "@/components/ui/SheetDialog.vue"
import { APP_ICON, applyUpdate, online, updateReady } from "@/lib/pwa"
import { useConfirm } from "@/stores/confirm"
import { useSession } from "@/stores/session"

import { activeKey, navFor, tabsFor } from "./navigation"

const session = useSession()
const route = useRoute()
const router = useRouter()
const confirm = useConfirm()

const groups = computed(() => navFor(session.roles, session.isEmployee))
const tabs = computed(() => tabsFor(session.roles, session.isEmployee))
const active = computed(() => activeKey(route))
const sub = computed(() => !!route.meta.sub)
const quickRecord = ref(false)
const showQuickRecord = computed(() => !!session.roles?.management && !["team-mistakes", "login", "exam-take"].includes(route.name as string))
const unread = computed(() => session.boot?.unread_notifications ?? 0)

function goBack() {
	const state = window.history.state as { back?: string | null } | null
	if (state?.back) router.back()
	else router.push((route.meta.backTo as string) || "/")
}

async function signOut() {
	if (!(await confirm.ask({ title: "Sign out of BB Performance?", confirmLabel: "Sign out" }))) return
	await logout()
	window.location.replace("/performance/login")
}
</script>

<template>
	<div class="min-h-[100dvh] bg-slate-50">
		<div v-if="!online" class="sticky top-0 z-40 flex items-center justify-center gap-2 bg-slate-900 px-4 py-2 text-xs text-white shadow-sm" role="status">
			<WifiOff class="h-4 w-4 text-amber-400" /> You're offline. Changes can't be saved until you reconnect.
		</div>
		<div v-if="updateReady" class="sticky top-0 z-40 flex items-center justify-center gap-3 bg-gradient-to-r from-indigo-600 to-violet-600 px-4 py-2 text-xs text-white shadow-sm" role="status">
			A new version is ready.
			<button type="button" class="rounded-[6px] bg-white/20 px-2.5 py-1 font-semibold hover:bg-white/30" @click="applyUpdate">Update</button>
		</div>

		<!-- desktop sidebar -->
		<aside class="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-slate-200/80 bg-white lg:flex">
			<div class="flex h-16 items-center gap-3 border-b border-slate-100 px-5">
				<img :src="APP_ICON" alt="" class="h-9 w-9 rounded-xl shadow-xs ring-1 ring-slate-200/60" />
				<div class="leading-tight">
					<p class="text-[15px] font-bold text-facade-800">BB Performance</p>
					<p class="text-2xs font-medium text-action-500">Black Building Academy</p>
				</div>
			</div>
			<nav class="flex-1 space-y-6 overflow-y-auto px-3.5 py-4" aria-label="Main">
				<div v-for="group in groups" :key="group.title">
					<p class="px-3 pb-2 text-2xs font-bold uppercase tracking-wider text-slate-400">{{ group.title }}</p>
					<div class="space-y-1">
						<RouterLink
							v-for="item in group.items"
							:key="item.key"
							:to="item.to"
							class="flex min-h-10 items-center gap-3 rounded-control px-3 text-sm font-medium transition-all duration-150"
							:class="active === item.key ? 'bg-gradient-to-r from-indigo-600 to-violet-600 text-white font-semibold shadow-sm shadow-indigo-100' : 'text-facade-600 hover:bg-indigo-50/60 hover:text-action-600'"
							:aria-current="active === item.key ? 'page' : undefined"
						>
							<component :is="item.icon" class="h-[18px] w-[18px]" :class="active === item.key ? 'text-white' : 'text-facade-500'" />
							<span class="flex-1">{{ item.label }}</span>
							<span v-if="item.key === 'notifications' && unread" class="rounded-full bg-rose-500 px-1.5 py-0.2 text-2xs font-bold text-white shadow-xs">{{ unread }}</span>
						</RouterLink>
					</div>
				</div>
			</nav>
			<div class="flex items-center gap-3 border-t border-slate-100 bg-slate-50/50 px-4 py-3.5">
				<PersonPhoto :src="session.boot?.employee?.image" :name="session.displayName" :size="38" />
				<div class="min-w-0 flex-1 leading-tight">
					<p class="truncate text-sm font-bold text-facade-800">{{ session.displayName }}</p>
					<p class="truncate text-2xs text-facade-500">{{ session.roleLabel }}</p>
				</div>
				<button type="button" class="rounded-control p-2 text-facade-400 hover:bg-rose-50 hover:text-rose-600 transition-colors" aria-label="Sign out" @click="signOut">
					<LogOut class="h-[18px] w-[18px]" />
				</button>
			</div>
		</aside>

		<!-- mobile top bar -->
		<header class="sticky top-0 z-20 flex h-14 items-center gap-2 border-b border-slate-200/80 bg-white/90 px-3 backdrop-blur-md lg:hidden">
			<button v-if="sub" type="button" class="rounded-control p-2 text-facade-600 hover:bg-slate-100" aria-label="Back" @click="goBack">
				<ChevronLeft class="h-5 w-5" />
			</button>
			<img v-else :src="APP_ICON" alt="" class="ml-1 h-8 w-8 rounded-lg shadow-xs" />
			<p class="flex-1 truncate text-base font-bold text-facade-800">{{ route.meta.title }}</p>
			<RouterLink to="/notifications" class="relative rounded-control p-2 text-facade-600 hover:bg-slate-100" aria-label="Notifications">
				<Bell class="h-5 w-5" />
				<span v-if="unread" class="absolute right-1.5 top-1.5 h-2.5 w-2.5 rounded-full bg-rose-500 ring-2 ring-white" />
			</RouterLink>
		</header>

		<main class="pb-[calc(5.5rem+env(safe-area-inset-bottom))] lg:pb-12 lg:pl-64">
			<div class="mx-auto max-w-5xl px-4 pt-5 sm:px-6 lg:px-10 lg:pt-10">
				<RouterView v-slot="{ Component }">
					<component :is="Component" :key="route.path" />
				</RouterView>
			</div>
		</main>

		<!-- mobile tabs -->
		<nav v-if="!sub" class="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200/80 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-md lg:hidden" aria-label="Main">
			<div class="grid" :style="{ gridTemplateColumns: `repeat(${tabs.length}, minmax(0, 1fr))` }">
				<RouterLink
					v-for="t in tabs"
					:key="t.key"
					:to="t.to"
					class="flex min-h-16 flex-col items-center justify-center gap-1 text-2xs font-semibold transition-colors"
					:class="active === t.key ? 'text-action-500' : 'text-facade-400 hover:text-facade-600'"
					:aria-current="active === t.key ? 'page' : undefined"
				>
					<component :is="t.icon" class="h-[22px] w-[22px] transition-transform" :class="active === t.key ? 'scale-110 text-action-500' : ''" :stroke-width="active === t.key ? 2.4 : 1.8" />
					<span :class="active === t.key ? 'font-bold' : ''">{{ t.label }}</span>
				</RouterLink>
			</div>
		</nav>
		<!-- quick "record a mistake" shortcut for managers, on every page -->
		<button v-if="showQuickRecord" type="button" class="fixed right-4 z-30 flex items-center gap-2 rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 px-4 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-200 transition-transform hover:scale-105 bottom-[calc(5rem+env(safe-area-inset-bottom))] lg:bottom-8 lg:right-8" aria-label="Record a mistake" @click="quickRecord = true">
			<Plus class="h-5 w-5" /> <span>Record Mistake</span>
		</button>
		<SheetDialog :open="quickRecord" title="Record Performance Mistake" @close="quickRecord = false">
			<RecordMistakeForm v-if="quickRecord" @saved="quickRecord = false" />
		</SheetDialog>
	</div>
</template>
