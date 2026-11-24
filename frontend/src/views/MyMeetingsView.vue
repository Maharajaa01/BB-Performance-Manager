<script setup lang="ts">
import { myMeetings } from "@/api/epms"
import MeetingRow from "@/components/meetings/MeetingRow.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErrorState from "@/components/ui/ErrorState.vue"
import SkeletonBlock from "@/components/ui/SkeletonBlock.vue"
import { useLoad } from "@/lib/useLoad"

const { data, error, load } = useLoad(myMeetings)
</script>

<template>
	<div class="space-y-5">
		<header>
			<h1 class="text-xl font-bold tracking-tight text-facade-800 lg:text-2xl">Performance Review Meetings</h1>
			<p class="mt-1 text-sm text-facade-500">Scheduled 1-on-1 reviews, coaching discussions, and employee commitments.</p>
		</header>
		<ErrorState v-if="error" :message="error" @retry="load" />
		<div v-else-if="!data" class="space-y-2.5"><SkeletonBlock v-for="i in 3" :key="i" class="h-16 rounded-xl" /></div>
		<div v-else-if="!data.rows.length" class="panel"><EmptyState title="No meetings scheduled" body="You have no meetings scheduled about mistakes or performance reviews." /></div>
		<ul v-else class="panel divide-y divide-slate-100 overflow-hidden"><li v-for="m in data.rows" :key="m.name"><MeetingRow :m="m" /></li></ul>
	</div>
</template>
