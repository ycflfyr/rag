import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './layouts/Workspace.vue'
import router from './router'
import './assets/base.css'

createApp(App).use(createPinia()).use(router).mount('#app')
