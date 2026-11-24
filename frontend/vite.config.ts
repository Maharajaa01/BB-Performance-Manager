import { fileURLToPath, URL } from "node:url"

import vue from "@vitejs/plugin-vue"
import { defineConfig } from "vite"

const APP = "bb_performance_manager"
// dns_multitenant bench: the dev proxy must send the site name as Host
const SITE = process.env.BBPERF_SITE || "bbacademy-erp.dreamtechsolution.com"

export default defineConfig({
	plugins: [vue()],
	base: `/assets/${APP}/performance/`,
	resolve: {
		alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
	},
	build: {
		outDir: `../${APP}/public/performance`,
		emptyOutDir: true,
		target: "es2019",
		sourcemap: false,
		rollupOptions: {
			output: {
				entryFileNames: "assets/[name].[hash].js",
				chunkFileNames: "assets/[name].[hash].js",
				assetFileNames: "assets/[name].[hash].[ext]",
			},
		},
	},
	server: {
		port: 8083,
		proxy: {
			"^/(api|assets|files|private|login)": {
				target: process.env.BBPERF_BACKEND || "http://127.0.0.1:8000",
				changeOrigin: false,
				headers: { Host: SITE },
			},
		},
	},
	test: {
		environment: "jsdom",
	},
})
