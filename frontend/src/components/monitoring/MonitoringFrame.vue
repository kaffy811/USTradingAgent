<script setup>
import { useMonitoringGateway } from '../../monitoring/useMonitoring.js'
import { PRICE_ALERT_NOTICE } from '../../lib/content.js'
import StateNotice from '../StateNotice.vue'
defineProps({ title: String, description: String })
const gateway = useMonitoringGateway()
</script>
<template>
  <section class="monitoring-page">
    <header class="monitoring-heading"><p class="eyebrow">研究工作区</p><h1>{{ title }}</h1><p>{{ description }}</p></header>
    <p class="monitoring-disclaimer">{{ PRICE_ALERT_NOTICE }}</p>
    <StateNotice v-if="!gateway.available" title="监控能力尚未开放" tone="neutral"><p>观察列表和价格预警正在准备中。当前环境不会持续监控证券，也不会生成预警。</p><RouterLink class="button secondary" to="/">返回研究</RouterLink></StateNotice>
    <template v-else>
      <p v-if="gateway.fixture" class="fixture-notice" role="note"><strong>Fixture 组件预览 · 全部为合成样例</strong>。无真实监控、供应商数据或模型调用；观察列表与规则仅保存在此浏览器的预览空间。</p>
      <nav class="monitoring-tabs" aria-label="监控页面"><RouterLink to="/watchlist">观察列表</RouterLink><RouterLink to="/alerts">预警中心</RouterLink></nav>
      <StateNotice v-if="gateway.session.status !== 'ready'" :title="gateway.session.status === 'disabled' ? '账号已停用' : gateway.session.status === 'expired' ? '登录已失效' : '请先登录'" tone="warning"><p>{{ gateway.session.status === 'disabled' ? '此账号不能读取或修改观察列表与预警，请联系管理员。' : '登录后查看属于自己的观察列表与预警。' }}</p><button v-if="gateway.fixture && gateway.session.status !== 'disabled'" @click="gateway.signInFixture()">模拟登录（Fixture）</button></StateNotice>
      <slot v-else />
    </template>
  </section>
</template>
