<script setup lang="ts">
import { Home } from "lucide-vue-next"
import EmptyState from "@/components/ui/EmptyState.vue"
</script>

<template>
	<div class="panel mx-auto max-w-lg mt-12 p-6 text-center shadow-card">
		<EmptyState title="Page Not Found" body="The page you requested may have moved, or you may not have access to view it.">
			<RouterLink to="/" class="inline-flex items-center gap-2 rounded-control bg-gradient-to-r from-indigo-600 to-violet-600 px-5 py-2.5 text-sm font-bold text-white shadow-sm hover:from-indigo-500 hover:to-violet-500 transition-all">
				<Home class="h-4 w-4" /> Return to Dashboard
			</RouterLink>
		</EmptyState>
	</div>
</template>
