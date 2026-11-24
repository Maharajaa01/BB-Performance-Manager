<script setup lang="ts">
import { Award, Crown, Medal, Trophy } from "lucide-vue-next"
import { computed, onMounted, ref, watch } from "vue"

import type { Standing } from "@/api/types"
import PersonPhoto from "@/components/ui/PersonPhoto.vue"
import { ordinal, plural, points as fmtPoints } from "@/lib/format"

/**
 * The top three as Olympic-style celebratory pedestals: 2nd, 1st, 3rd from the left.
 * Heights and styles correspond to ranks:
 * 1st: Gold gradient pedestal, crown badge, and golden avatar ring.
 * 2nd: Silver gradient pedestal, silver medal badge.
 * 3rd: Bronze gradient pedestal, bronze medal badge.
 */
const props = defineProps<{ podium: Standing[]; winnersCount: number; replayKey?: string }>()
const emit = defineEmits<{ open: [employee: string] }>()

const HEIGHT: Record<number, number> = { 1: 110, 2: 82, 3: 64 }

const wide = ref(typeof window !== "undefined" && window.matchMedia?.("(min-width: 640px)").matches)
const geo = computed(() => (wide.value ? { unit: 1.85, lobby: 48 } : { unit: 1.4, lobby: 38 }))

function towerPx(rank: number | null | undefined) {
	return (HEIGHT[rank ?? 3] ?? 58) * geo.value.unit
}

const slots = computed(() => {
	const [first, second, third] = props.podium
	return [
		{
			who: second,
			place: 2,
			delay: 100,
			label: "Silver",
			ring: "ring-4 ring-slate-300 ring-offset-2 ring-offset-white shadow-md",
			gradient: "from-slate-300 via-slate-200 to-slate-400 border-t-2 border-white",
			badgeBg: "bg-slate-700 text-white shadow-xs",
			textColor: "text-slate-800",
		},
		{
			who: first,
			place: 1,
			delay: 200,
			label: "Gold",
			ring: "ring-4 ring-amber-400 ring-offset-2 ring-offset-white shadow-glow-gold",
			gradient: "from-amber-400 via-yellow-400 to-amber-500 border-t-2 border-yellow-200 shadow-lg shadow-amber-500/20",
			badgeBg: "bg-amber-600 text-white shadow-xs",
			textColor: "text-amber-900",
		},
		{
			who: third,
			place: 3,
			delay: 0,
			label: "Bronze",
			ring: "ring-4 ring-orange-300 ring-offset-2 ring-offset-white shadow-md",
			gradient: "from-orange-400 via-amber-600 to-orange-600 border-t-2 border-orange-200",
			badgeBg: "bg-orange-800 text-white shadow-xs",
			textColor: "text-orange-950",
		},
	]
})

const risen = ref(false)
function replay() {
	risen.value = false
	requestAnimationFrame(() => requestAnimationFrame(() => (risen.value = true)))
}
onMounted(() => {
	replay()
	window.matchMedia?.("(min-width: 640px)").addEventListener?.("change", (e) => (wide.value = e.matches))
})
watch(() => props.replayKey, replay)

const extraWinners = computed(() => Math.max(0, props.winnersCount - props.podium.filter((p) => p.rank === 1).length))
</script>

<template>
	<div class="py-2">
		<div class="grid grid-cols-3 items-end gap-2.5 sm:gap-5" role="list" aria-label="Top three">
			<div v-for="slot in slots" :key="slot.place" role="listitem" class="flex min-w-0 flex-col items-center">
				<template v-if="slot.who">
					<button
						type="button"
						class="group flex w-full min-w-0 flex-col items-center rounded-control px-1 pb-3 text-center transition-all duration-500 hover:-translate-y-1"
						:class="risen ? 'opacity-100 scale-100' : 'opacity-0 scale-90'"
						:style="{ transitionDelay: `${slot.delay + 300}ms` }"
						:aria-label="`${ordinal(slot.who.rank)}: ${slot.who.employee_name}, ${fmtPoints(slot.who.points)} points, ${plural(slot.who.mistakes, 'mistake')}`"
						@click="emit('open', slot.who.employee)"
					>
						<div class="relative">
							<!-- 1st place crown badge -->
							<div
								v-if="slot.place === 1"
								class="absolute -top-4 left-1/2 -translate-x-1/2 z-10 flex h-7 w-7 items-center justify-center rounded-full bg-gradient-to-r from-amber-400 to-yellow-500 text-amber-950 shadow-md animate-bounce"
								style="animation-duration: 2s;"
							>
								<Crown class="h-4 w-4 fill-amber-950" />
							</div>
							<PersonPhoto
								:src="slot.who.image"
								:name="slot.who.employee_name"
								:size="slot.who.rank === 1 ? 68 : 54"
								:ring="slot.ring"
							/>
						</div>
						<span class="mt-2.5 line-clamp-2 w-full break-words text-xs font-bold leading-tight text-facade-800 group-hover:text-action-500 transition-colors sm:text-sm">
							{{ slot.who.employee_name }}
						</span>
						<span class="mt-0.5 flex items-center gap-1 text-2xs text-facade-500">
							<span class="figure text-xs font-bold text-facade-800">{{ fmtPoints(slot.who.points) }}</span>
							{{ slot.who.points === 1 ? "pt" : "pts" }}
						</span>
					</button>

					<!-- Modern Celebratory Pedestal -->
					<div
						class="relative flex w-full max-w-[9.5rem] origin-bottom flex-col justify-between overflow-hidden rounded-t-xl bg-gradient-to-b transition-transform duration-700 ease-[cubic-bezier(.2,.8,.2,1)]"
						:class="[slot.gradient, risen ? 'scale-y-100' : 'scale-y-0']"
						:style="{ height: `${towerPx(slot.who.rank)}px`, transitionDelay: `${slot.delay}ms` }"
						aria-hidden="true"
					>
						<!-- Subtle Top Light Reflection -->
						<div class="h-2 w-full bg-white/30" />

						<!-- Center Medallion Icon -->
						<div class="flex flex-1 items-center justify-center py-2 opacity-30">
							<Trophy v-if="slot.place === 1" class="h-10 w-10 text-white" />
							<Medal v-else-if="slot.place === 2" class="h-8 w-8 text-white" />
							<Award v-else class="h-7 w-7 text-white" />
						</div>

						<!-- Rank Numeral Badge -->
						<div
							class="figure flex items-center justify-center border-t border-white/20 bg-black/10 text-2xl font-black text-white sm:text-3xl"
							:style="{ height: `${geo.lobby}px` }"
						>
							{{ slot.who.rank }}
						</div>
					</div>
				</template>
				<template v-else>
					<div class="flex w-full max-w-[9.5rem] flex-col items-center">
						<span class="mb-2 text-center text-2xs font-medium text-slate-400">Not assigned</span>
						<div
							class="w-full rounded-t-xl border-2 border-dashed border-slate-200 bg-slate-50/60"
							:style="{ height: `${towerPx(slot.place)}px` }"
							aria-hidden="true"
						/>
					</div>
				</template>
			</div>
		</div>

		<!-- Platform Base -->
		<div class="h-2 rounded-full bg-gradient-to-r from-slate-200 via-indigo-200 to-slate-200 shadow-inner" aria-hidden="true" />
		<p v-if="extraWinners" class="mt-3.5 text-center text-xs font-medium text-facade-600">
			✨ {{ plural(extraWinners, "more employee") }} {{ extraWinners === 1 ? "shares" : "share" }} first place!
		</p>
	</div>
</template>
