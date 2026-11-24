<script setup lang="ts">
import { CheckCheck } from "lucide-vue-next"
import { useRouter } from "vue-router"

import { inbox, markRead } from "@/api/epms"
import type { Notice } from "@/api/types"
import AppButton from "@/components/ui/AppButton.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import { relative } from "@/lib/format"
import { useLoad } from "@/lib/useLoad"
import { useSession } from "@/stores/session"
import { useToast } from "@/stores/toast"

const router = useRouter()
const session = useSession()
const toast = useToast()
const { data, loading, error, load } = useLoad(inbox)

async function open(n: Notice) {
	if (!n.read) {
		try {
			session.setUnread((await markRead(n.name)).unread)
		} catch {
			/* opening still works */
		}
	}
	router.push(n.link)
}
async function readAll() {
	try {
		session.setUnread((await markRead()).unread)
		await load()
	} catch (e) {
		toast.error(e)
	}
}
</script>

<template>
	<div class="space-y-5">
		<div class="flex items-center justify-between gap-3">
			<div>
				<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Notifications</h1>
				<p class="mt-0.5 text-xs text-facade-500 sm:text-sm">Activity alerts, meeting notices, test reminders, and worklist reviews.</p>
			</div>
			<AppButton v-if="data?.unread" variant="ghost" size="sm" class="ml-auto" @click="readAll">
				<CheckCheck class="h-4 w-4" /> Mark all read
			</AppButton>
		</div>

		<ErrorState v-if="error" :message="error" @retry="load" />
		<div v-else-if="loading && !data" class="space-y-2.5"><SkeletonBlock v-for="i in 5" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="data && !data.rows.length" class="panel">
			<EmptyState title="All caught up!" body="You have no unread notifications or new activity alerts." />
		</div>
		<ul v-else-if="data" class="panel divide-y divide-slate-100 overflow-hidden shadow-sm">
			<li v-for="n in data.rows" :key="n.name">
				<button
					type="button"
					class="group flex w-full items-start gap-3.5 px-4 py-3.5 text-left transition-colors hover:bg-slate-50"
					:class="n.read ? 'opacity-80' : 'bg-indigo-50/20'"
					@click="open(n)"
				>
					<span
						class="mt-1 h-2.5 w-2.5 shrink-0 rounded-full transition-transform group-hover:scale-125"
						:class="n.read ? 'bg-transparent' : 'bg-action-500 ring-4 ring-indigo-100'"
						aria-hidden="true"
					/>
					<span class="min-w-0 flex-1">
						<span
							class="block text-sm group-hover:text-action-600 transition-colors"
							:class="n.read ? 'text-facade-600 font-medium' : 'font-bold text-facade-800'"
						>
							{{ n.subject }}
						</span>
						<span class="mt-0.5 block text-2xs text-slate-400">{{ relative(n.creation) }}</span>
					</span>
					<span v-if="!n.read" class="sr-only">Unread</span>
				</button>
			</li>
		</ul>
	</div>
</template>
