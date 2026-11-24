import { createPinia } from "pinia"
import { createApp } from "vue"

import App from "./App.vue"
import { registerServiceWorker } from "./lib/pwa"
import { router } from "./router"
import "./style.css"

const app = createApp(App).use(createPinia()).use(router)
router.isReady().then(() => app.mount("#app"))

registerServiceWorker()
