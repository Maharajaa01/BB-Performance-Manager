<script setup lang="ts">
import { AlertCircle } from "lucide-vue-next"

import AppButton from "./AppButton.vue"

defineProps<{ message: string }>()
defineEmits<{ retry: [] }>()
</script>

<template>
	<div role="alert" class="panel flex flex-col items-center justify-center p-8 text-center shadow-sm">
		<div class="mb-3.5 flex h-12 w-12 items-center justify-center rounded-2xl bg-rose-50 text-rose-600 ring-1 ring-rose-200">
			<AlertCircle class="h-6 w-6" />
		</div>
		<p class="text-base font-bold text-facade-800">Unable to Load Data</p>
		<p class="mx-auto mt-1 max-w-sm text-xs font-medium text-facade-500">{{ message }}</p>
		<AppButton class="mt-4" variant="secondary" size="sm" @click="$emit('retry')">Try Again</AppButton>
	</div>
</template>
