<script setup lang="ts">
import { computed, ref } from "vue"

import EmployeeHome from "@/components/home/EmployeeHome.vue"
import ManagementHome from "@/components/home/ManagementHome.vue"
import TabBar from "@/components/ui/TabBar.vue"
import { prefs } from "@/lib/pwa"
import { useSession } from "@/stores/session"

/** Management sees the team dashboard; people who are also employees can switch to their own. */
const session = useSession()
const both = computed(() => session.isManagement && session.isEmployee)
const view = ref<string>(prefs.get("home-view") || "team")
function setView(v: string) {
	view.value = v
	prefs.set("home-view", v)
}
</script>

<template>
	<div>
		<div v-if="both" class="mb-6">
			<TabBar
				class="w-max"
				:tabs="[
					{ key: 'team', label: 'Team Dashboard' },
					{ key: 'me', label: 'My Performance' },
				]"
				:model-value="view"
				@update:model-value="setView"
			/>
		</div>
		<ManagementHome v-if="session.isManagement && (!both || view === 'team')" />
		<EmployeeHome v-else-if="session.isEmployee" />
	</div>
</template>
