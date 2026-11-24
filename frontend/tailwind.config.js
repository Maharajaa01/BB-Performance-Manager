/**
 * BB Performance design tokens - Modern SaaS & Colorful Accents Edition.
 *
 * Crisp porcelain white & slate background, rich slate typography, vibrant
 * indigo/violet primary actions, Olympic gold/silver/bronze for leaderboard podiums,
 * and vivid semantic status colors that motivate and reward employees.
 */
/** @type {import('tailwindcss').Config} */
export default {
	content: ["./index.html", "./src/**/*.{vue,ts}"],
	theme: {
		extend: {
			colors: {
				// Base surface & neutral scale (mapped to crisp slate for seamless backward-compatibility)
				concrete: {
					50: "#FFFFFF",
					100: "#F8FAFC",
					200: "#F1F5F9",
					300: "#E2E8F0",
					400: "#94A3B8",
				},
				// Deep slate for structural headings and high-contrast body text
				facade: {
					400: "#94A3B8",
					500: "#64748B",
					600: "#475569",
					700: "#334155",
					800: "#0F172A",
				},
				// Olympic Gold / Winner Accents
				brass: {
					50: "#FEFCE8",
					100: "#FEF08A",
					400: "#FACC15",
					500: "#EAB308",
					700: "#A16207",
				},
				// Primary Action: Vibrant Indigo / Violet
				action: {
					50: "#EEF2FF",
					100: "#E0E7FF",
					500: "#4F46E5",
					600: "#4338CA",
					700: "#3730A3",
				},
				// Semantic: Alert / Mistakes / Overdue
				penalty: {
					50: "#FFF1F2",
					100: "#FFE4E6",
					500: "#F43F5E",
					700: "#BE123C",
				},
				// Semantic: Success / Clean / Verified / On-Time
				clean: {
					50: "#ECFDF5",
					100: "#D1FAE5",
					500: "#10B981",
					700: "#047857",
				},
				// Semantic: Warning / Pending / Attention
				caution: {
					50: "#FFFBEB",
					100: "#FEF3C7",
					500: "#F59E0B",
					700: "#B45309",
				},
				// Data Hue for charts & statistics
				data: {
					100: "#E0F2FE",
					500: "#0284C7",
				},
				// Specialized Gamification & Module Palette
				gold: {
					50: "#FEFCE8",
					100: "#FEF9C3",
					300: "#FDE047",
					400: "#FACC15",
					500: "#EAB308",
					600: "#CA8A04",
					700: "#A16207",
				},
				silver: {
					50: "#F8FAFC",
					100: "#F1F5F9",
					200: "#E2E8F0",
					300: "#CBD5E1",
					400: "#94A3B8",
					500: "#64748B",
					600: "#475569",
				},
				bronze: {
					50: "#FFF7ED",
					100: "#FFEDD5",
					200: "#FED7AA",
					300: "#FDBA74",
					400: "#FB923C",
					500: "#F97316",
					600: "#EA580C",
					700: "#C2410C",
				},
				violet: {
					50: "#F5F3FF",
					100: "#EDE9FE",
					200: "#DDD6FE",
					500: "#8B5CF6",
					600: "#7C3AED",
					700: "#6D28D9",
				},
				sky: {
					50: "#F0F9FF",
					100: "#E0F2FE",
					500: "#0EA5E9",
					600: "#0284C7",
					700: "#0369A1",
				},
			},
			fontFamily: {
				sans: ['"Archivo Variable"', "Archivo", "-apple-system", "system-ui", '"Segoe UI"', "Roboto", "sans-serif"],
			},
			fontSize: {
				"2xs": ["0.75rem", { lineHeight: "1rem" }],
				xs: ["0.8125rem", { lineHeight: "1.15rem" }],
				sm: ["0.9375rem", { lineHeight: "1.4rem" }],
				base: ["1.0625rem", { lineHeight: "1.6rem" }],
				lg: ["1.3125rem", { lineHeight: "1.75rem" }],
				xl: ["1.75rem", { lineHeight: "2.1rem" }],
				"2xl": ["2.25rem", { lineHeight: "2.5rem" }],
				"3xl": ["3.75rem", { lineHeight: "1" }],
			},
			borderRadius: {
				panel: "16px",
				control: "12px",
			},
			boxShadow: {
				panel: "0 1px 3px 0 rgba(15, 23, 42, 0.05), 0 1px 2px -1px rgba(15, 23, 42, 0.05)",
				card: "0 4px 6px -1px rgba(15, 23, 42, 0.06), 0 2px 4px -2px rgba(15, 23, 42, 0.04)",
				"card-hover": "0 12px 24px -4px rgba(79, 70, 229, 0.12), 0 4px 6px -2px rgba(15, 23, 42, 0.04)",
				pop: "0 20px 25px -5px rgba(15, 23, 42, 0.14), 0 8px 10px -6px rgba(15, 23, 42, 0.06)",
				"glow-gold": "0 0 25px rgba(234, 179, 8, 0.35)",
				"glow-indigo": "0 0 25px rgba(79, 70, 229, 0.25)",
			},
			keyframes: {
				shimmer: { "100%": { transform: "translateX(100%)" } },
				rise: { from: { transform: "scaleY(0)" }, to: { transform: "scaleY(1)" } },
				"sheet-up": { from: { transform: "translateY(100%)" }, to: { transform: "none" } },
				"toast-in": { from: { opacity: "0", transform: "translateY(8px)" }, to: { opacity: "1", transform: "none" } },
				float: { "0%, 100%": { transform: "translateY(0)" }, "50%": { transform: "translateY(-4px)" } },
			},
			animation: {
				shimmer: "shimmer 1.4s infinite",
				"sheet-up": "sheet-up .24s cubic-bezier(.2,.8,.2,1) both",
				"toast-in": "toast-in .18s ease-out both",
				float: "float 3s ease-in-out infinite",
			},
		},
	},
	plugins: [],
}
