<script setup>
import { onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from './stores/auth.js'
import { research, loadConfig, clearQuota } from './lib/research.js'
import { FOOTER } from './lib/content.js'
import MotionBoundary from './components/MotionBoundary.vue'
const auth = useAuthStore(), route = useRoute(), router = useRouter()
function logout() { auth.logout(); router.push('/') }
watch(() => auth.token, clearQuota)
onMounted(() => { loadConfig().catch(() => {}) })
</script>
<template>
  <MotionBoundary>
  <a class="skip-link" href="#main">跳到主要内容</a>
  <header class="app-header"><RouterLink to="/" class="brand"><span class="brand-mark" aria-hidden="true">↗</span> US Stock Research</RouterLink><nav aria-label="主导航"><RouterLink to="/">研究</RouterLink><RouterLink to="/history">历史</RouterLink><button v-if="auth.isAuthenticated" class="secondary" @click="logout">退出登录</button><RouterLink v-else class="button secondary" :to="{path:'/',query:{login:'1', ...(route.path !== '/' ? {returnTo:route.fullPath} : {})}}">邮箱登录</RouterLink></nav></header>
  <aside v-if="research.mode === 'demo'" class="demo-banner"><span aria-hidden="true">ⓘ</span> <strong>演示数据</strong> · 固定模拟样本，不代表当前行情或真实财务表现 · 非投资建议</aside>
  <aside v-else-if="research.mode === 'unavailable'" class="demo-banner warning">△ 服务连接暂不可用，数据模式暂无数据 <button class="text-button" @click="loadConfig().catch(() => {})">重新读取配置</button></aside>
  <main id="main"><RouterView /></main>
  <footer>{{ FOOTER }}</footer>
  </MotionBoundary>
</template>
