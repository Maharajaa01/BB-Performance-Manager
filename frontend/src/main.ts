import { createPinia } from "pinia"
import { createApp } from "vue"

import App from "./App.vue"
import { installNetGuard, recoverMissingScreens } from "./lib/keep-alive"
import { registerServiceWorker } from "./lib/pwa"
import { router } from "./router"
import "./style.css"

installNetGuard()
recoverMissingScreens(router, "bbperf-screen-reload")

const app = createApp(App).use(createPinia()).use(router)
router.isReady().then(() => app.mount("#app"))

registerServiceWorker()
