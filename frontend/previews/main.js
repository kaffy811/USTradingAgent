import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import MonitoringPreview from './MonitoringPreview.vue'
import Watchlist from '../src/pages/Watchlist.vue'
import Alerts from '../src/pages/Alerts.vue'
import ResearchHandoff from './ResearchHandoff.vue'
import { createFixtureGateway } from './fixtureGateway.js'
import { MONITORING_GATEWAY } from '../src/monitoring/presentation.js'
import '../src/style.css'
import '../src/styles/monitoring.css'
const router = createRouter({ history: createWebHashHistory(), routes: [{ path: '/', component: ResearchHandoff }, { path: '/watchlist', component: Watchlist }, { path: '/alerts', component: Alerts }] })
const gateway = createFixtureGateway()
// Provide only inside the preview app; the production app receives no fixture service.
const app = createApp(MonitoringPreview)
app.provide(MONITORING_GATEWAY, gateway).use(router).mount('#app')
if (!location.hash) router.replace('/watchlist')
