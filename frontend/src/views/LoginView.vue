<script setup lang="ts">
import { Eye, EyeOff } from "lucide-vue-next"
import { computed, onMounted, ref } from "vue"
import { useRoute } from "vue-router"

import { login, safeRedirect } from "@/api/client"
import AppButton from "@/components/ui/AppButton.vue"
import { APP_ICON, online } from "@/lib/pwa"

const route = useRoute()
const usr = ref("")
const pwd = ref("")
const show = ref(false)
const busy = ref(false)
const error = ref("")
const usrInput = ref<HTMLInputElement | null>(null)
const expired = computed(() => !!route.query.redirect)

async function submit() {
	error.value = ""
	if (!usr.value.trim() || !pwd.value) {
		error.value = "Enter your email or username and your password."
		return
	}
	busy.value = true
	try {
		await login(usr.value.trim(), pwd.value)
		// full load: the page is rendered again with the new session's CSRF token
		window.location.replace(safeRedirect(route.query.redirect))
	} catch (e) {
		error.value = (e as Error).message
		pwd.value = ""
		busy.value = false
	}
}
onMounted(() => usrInput.value?.focus())
</script>

<template>
	<main class="flex min-h-[100dvh] items-center justify-center bg-gradient-to-br from-slate-50 via-indigo-50/40 to-violet-50/50 px-4 py-10">
		<div class="w-full max-w-sm rounded-2xl bg-white p-7 shadow-pop ring-1 ring-slate-200/80 sm:p-8">
			<div class="flex items-center gap-3">
				<img :src="APP_ICON" alt="" class="h-12 w-12 rounded-xl shadow-xs ring-1 ring-slate-200/60" />
				<div>
					<p class="text-base font-bold text-facade-800">BB Performance</p>
					<p class="text-2xs font-semibold text-action-500">Black Building Academy</p>
				</div>
			</div>

			<h1 class="mt-6 text-xl font-bold tracking-tight text-facade-800">Sign in to your account</h1>
			<p class="mt-1 text-xs text-facade-500">Use the same account as the ERP and Academy HR portal.</p>

			<p v-if="expired" class="mt-4 rounded-xl bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-800 ring-1 ring-amber-200/70">
				Your session expired. Please sign in again to continue.
			</p>

			<form class="mt-6 space-y-4" novalidate @submit.prevent="submit">
				<div>
					<label for="usr" class="label">Email or username</label>
					<div class="relative">
						<input id="usr" ref="usrInput" v-model="usr" class="field pl-3.5" autocomplete="username" autocapitalize="none" inputmode="email" placeholder="e.g. employee@blackbuilding.in" />
					</div>
				</div>
				<div>
					<label for="pwd" class="label">Password</label>
					<div class="relative">
						<input id="pwd" v-model="pwd" :type="show ? 'text' : 'password'" class="field pr-11 pl-3.5" autocomplete="current-password" placeholder="••••••••" />
						<button
							type="button"
							class="absolute inset-y-0 right-0 flex w-11 items-center justify-center text-slate-400 hover:text-slate-600 transition-colors"
							:aria-label="show ? 'Hide password' : 'Show password'"
							@click="show = !show"
						>
							<component :is="show ? EyeOff : Eye" class="h-4 w-4" />
						</button>
					</div>
				</div>

				<p v-if="error" role="alert" class="rounded-xl bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-600 ring-1 ring-rose-200/70">{{ error }}</p>
				<p v-if="!online" class="text-xs text-amber-700">You're offline. Connect to the internet to sign in.</p>

				<AppButton type="submit" block size="lg" :loading="busy" class="mt-2">Sign In</AppButton>
			</form>

			<div class="mt-6 border-t border-slate-100 pt-4 text-center">
				<p class="text-2xs text-slate-400">Black Building Performance Management System</p>
			</div>
		</div>
	</main>
</template>
