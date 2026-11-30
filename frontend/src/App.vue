<script setup>
import {ref,onMounted} from 'vue'
import {request} from './api.js'
import {useAuthStore} from './stores/auth.js'
const auth=useAuthStore();const mode=ref('loading')
onMounted(async()=>{try{mode.value=(await request('/api/config')).mode}catch{mode.value='unavailable'}})
</script>
<template>
  <header><RouterLink to="/" class="brand">US Stock Research</RouterLink><nav><RouterLink to="/">研究</RouterLink><RouterLink to="/history">历史</RouterLink><button v-if="auth.isAuthenticated" @click="auth.logout()">退出登录</button></nav></header>
  <aside v-if="mode==='demo'" class="demo">演示数据 · 固定模拟样本，不代表当前行情或真实财务表现</aside>
  <aside v-else-if="mode==='unavailable'" class="warning">服务连接暂不可用</aside>
  <main><RouterView/></main>
  <footer>仅供研究与教育参考，不构成投资建议（Not Financial Advice）。AI 内容可能有误，市场数据可能延迟；投资可能损失本金。</footer>
</template>
