<script setup>
import { useRoute } from 'vue-router'
const route = useRoute()
const researchBase = import.meta.env.VITE_RESEARCH_APP_BASE || location.origin
function target() {
  const url = new URL('/', researchBase)
  url.searchParams.set('ticker', typeof route.query.ticker === 'string' ? route.query.ticker : '')
  return url.href
}
</script>
<template><section class="research-handoff"><p class="eyebrow">Fixture · 研究入口交接</p><h1>继续研究 {{ route.query.ticker || '证券' }}</h1><p>该入口只预填证券代码。进入现有首页后，由用户点击开始研究，沿用登录、声明、缓存、额度与 SSE。</p><p>此预览没有调用研究接口，没有生成报告或消耗额度。已有报告不会被标成此次预警生成。</p><a class="button" :href="target()">打开现有研究首页</a><RouterLink class="button secondary" to="/alerts">返回预警中心</RouterLink></section></template>
