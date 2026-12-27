<script setup>
import { inject } from 'vue'
import { MONITORING_GATEWAY } from '../src/monitoring/presentation.js'
import { FOOTER } from '../src/lib/content.js'
import MotionBoundary from '../src/components/MotionBoundary.vue'
const gateway = inject(MONITORING_GATEWAY)
const scenarios = { normal: '有结果', 'signed-out': '未登录', expired: '登录失效', disabled: '账号停用', loading: '首次加载', empty: '空列表', missing: '基准缺失', stale: '行情过期', identity: '身份异常', failure: '请求失败（重试恢复）', 'pagination-failure': '加载更多失败', 'preview-unavailable': '预览不可用' }
</script>
<template><MotionBoundary>
  <a class="skip-link" href="#main">跳到主要内容</a>
  <header class="app-header"><span class="brand">US Stock Research <small>组件预览</small></span><span class="eyebrow">Fixture</span></header>
  <div class="fixture-controls"><p>合成样例 · 非生产 · 无真实持续监控</p><div><label for="fixture-scenario">预览状态</label><select id="fixture-scenario" :value="gateway.scenario.value" @change="gateway.setScenario($event.target.value)"><option v-for="(name,value) in scenarios" :key="value" :value="value">{{ name }}</option></select><button class="secondary" @click="gateway.resetFixture()">重置预览数据</button></div></div>
  <main id="main" class="fixture-workspace"><RouterView :key="$route.path" /></main>
  <footer>{{ FOOTER }}</footer>
</MotionBoundary></template>
