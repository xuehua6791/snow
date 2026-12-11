import { createApp } from 'vue'
import App from './App.vue'
import { androidOffline } from './androidArchive'
import './style.css'

createApp(App).mount('#app')

if (!androidOffline && import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    void navigator.serviceWorker.register('/sw.js').catch(() => undefined)
  })
}
