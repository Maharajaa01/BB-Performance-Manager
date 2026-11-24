<script setup lang="ts">
import { ChevronRight, LogOut, Trophy } from "lucide-vue-next"
import { computed } from "vue"

import { logout } from "@/api/client"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import { navFor } from "@/layouts/navigation"
import { useConfirm } from "@/stores/confirm"
import { useSession } from "@/stores/session"

const session = useSession()
const confirm = useConfirm()
const groups = computed(() => navFor(session.roles, session.isEmployee))

async function signOut() {
	if (!(await confirm.ask({ title: "Sign out of BB Performance?", confirmLabel: "Sign out" }))) return
	await logout()
	window.location.replace("/performance/login")
}
</script>

<template>
	<div class="space-y-6">
		<!-- Profile Summary Card -->
		<RouterLink v-if="session.isEmployee" to="/me/history" class="panel-interactive flex items-center gap-4 p-5 shadow-sm">
			<PersonPhoto :src="session.boot?.employee?.image" :name="session.displayName" :size="56" ring="ring-3 ring-indigo-100" />
			<div class="min-w-0 flex-1">
				<p class="truncate text-base font-bold text-facade-800">{{ session.displayName }}</p>
				<p class="truncate text-xs text-facade-500">{{ session.boot?.employee?.designation || session.roleLabel }}</p>
				<p class="mt-1.5 inline-flex items-center gap-1 text-xs font-bold text-action-600">
					<Trophy class="h-3.5 w-3.5 text-amber-500" /> View personal wins & history →
				</p>
			</div>
			<ChevronRight class="h-5 w-5 text-slate-300" />
		</RouterLink>

		<!-- Navigation Groups -->
		<section v-for="g in groups" :key="g.title">
			<h2 class="mb-2 px-1 text-2xs font-bold uppercase tracking-wider text-slate-400">{{ g.title }}</h2>
			<div class="panel divide-y divide-slate-100 overflow-hidden shadow-sm">
				<RouterLink
					v-for="item in g.items"
					:key="item.key"
					:to="item.to"
					class="group flex min-h-12 items-center gap-3.5 px-4 py-3 text-sm font-semibold text-facade-700 transition-colors hover:bg-slate-50 hover:text-action-600"
				>
					<component :is="item.icon" class="h-5 w-5 text-slate-400 group-hover:text-action-500 transition-colors" />
					<span class="flex-1">{{ item.label }}</span>
					<ChevronRight class="h-4 w-4 text-slate-300 group-hover:text-action-500 group-hover:translate-x-1 transition-all" />
				</RouterLink>
			</div>
		</section>

		<!-- Sign Out Button -->
		<button
			type="button"
			class="panel flex min-h-12 w-full items-center justify-center gap-2 px-4 text-sm font-bold text-rose-600 shadow-sm hover:bg-rose-50 transition-colors"
			@click="signOut"
		>
			<LogOut class="h-4 w-4" /> Sign out of BB Performance
		</button>
	</div>
</template>
