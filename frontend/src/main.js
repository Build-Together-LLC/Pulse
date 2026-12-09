import { createApp } from 'vue'
import {
  FrappeUI,
  Button,
  setConfig,
  frappeRequest,
  resourcesPlugin,
} from 'frappe-ui'
import router from './router'
import App from './App.vue'
import './index.css'
import './theme'

// Route all resource fetches through Frappe's request layer (session auth, CSRF).
setConfig('resourceFetcher', frappeRequest)

const app = createApp(App)
app.use(router)
app.use(resourcesPlugin)
// Board.vue opens its own per-site socket. frappe-ui's default one targets
// `window.site_name` (never set) on :9000; on a dev box where another bench
// owns :9000, its reply resets the shared host cookie and logs the user out.
app.use(FrappeUI, { socketio: false })
app.component('Button', Button)
app.mount('#app')
