<script setup lang="ts">
import { useConfirm } from "@/stores/confirm"

import AppButton from "./AppButton.vue"
import SheetDialog from "./SheetDialog.vue"

const confirm = useConfirm()
</script>

<template>
	<SheetDialog :open="confirm.open" :title="confirm.options?.title || ''" @close="confirm.answer(false)">
		<p v-if="confirm.options?.message" class="text-sm text-facade-600">{{ confirm.options.message }}</p>
		<template #footer>
			<AppButton variant="secondary" class="flex-1" @click="confirm.answer(false)">{{ confirm.options?.cancelLabel || "Cancel" }}</AppButton>
			<AppButton :variant="confirm.options?.tone === 'danger' ? 'danger' : 'primary'" class="flex-1" @click="confirm.answer(true)">
				{{ confirm.options?.confirmLabel || "Confirm" }}
			</AppButton>
		</template>
	</SheetDialog>
</template>
