import {createApp} from 'vue'
import {createPinia} from 'pinia'
import {createRouter,createWebHistory} from 'vue-router'
import App from './App.vue'
import Home from './pages/Home.vue'
import Analysis from './pages/Analysis.vue'
import History from './pages/History.vue'
import './style.css'
const router=createRouter({history:createWebHistory(),routes:[{path:'/',component:Home},{path:'/analysis/:runId',component:Analysis},{path:'/history',component:History}]})
createApp(App).use(createPinia()).use(router).mount('#app')
