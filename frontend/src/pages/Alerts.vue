<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import MonitoringFrame from '../components/monitoring/MonitoringFrame.vue'
import AlertEvidence from '../components/monitoring/AlertEvidence.vue'
import StateNotice from '../components/StateNotice.vue'
import { useMonitoringGateway, useMonitoringRead } from '../monitoring/useMonitoring.js'
import { RULE_NAMES, VALUATION_NAMES, mergeAlertPages, priceText, resultText, researchTarget } from '../monitoring/presentation.js'
import { formatTime, errorText } from '../lib/content.js'
const gateway = useMonitoringGateway()
const { data: result, loading, error, refresh } = useMonitoringRead(gateway, async signal => {
  const page = await gateway.listAlerts(null, signal)
  return { ...page, items: mergeAlertPages([], page.items) }
}, () => ({ items: [], next: null, notice: '' }))
const selected = ref(null), moreBusy = ref(false), moreError = ref(null)
let controller, generation = 0
watch(() => [gateway.session?.status, gateway.scenario?.value, gateway.revision?.value], () => { ++generation; controller?.abort(); selected.value = null; moreBusy.value = false; moreError.value = null })
onBeforeUnmount(() => { ++generation; controller?.abort() })
async function more() {
  if (moreBusy.value || !result.value.next) return
  const current = ++generation; controller = new AbortController(); moreBusy.value = true; moreError.value = null
  try {
    const page = await gateway.listAlerts(result.value.next, controller.signal)
    if (current === generation) result.value = { ...page, items: mergeAlertPages(result.value.items, page.items) }
  } catch (failure) { if (current === generation && failure.name !== 'AbortError') moreError.value = failure }
  finally { if (current === generation) moreBusy.value = false }
}
function reread() { ++generation; controller?.abort(); moreError.value = null; moreBusy.value = false; selected.value = null; refresh() }
</script>
<template><MonitoringFrame title="预警中心" description="先看价格发生了什么，再核对计算依据与估值资料。">
  <div class="monitoring-toolbar"><p>急跌与深度回撤分别记录。估值候选是独立层级。</p><button class="secondary" :disabled="loading" @click="reread">刷新预警</button></div>
  <StateNotice v-if="loading" title="正在读取预警" role="status"><p>读取触发记录与数据时间……</p></StateNotice>
  <StateNotice v-else-if="error" title="预警读取失败" tone="error"><p>{{ errorText(error) }}</p><button class="secondary" @click="reread">重新读取</button></StateNotice>
  <template v-else>
    <StateNotice v-if="result.notice" title="部分数据不足" tone="warning"><p>{{ result.notice }}</p></StateNotice>
    <StateNotice v-if="!result.items.length" title="暂无价格预警"><p>没有可展示的触发记录；未评估的证券不会被标成未触发。</p><RouterLink class="button secondary" to="/watchlist">查看观察列表</RouterLink></StateNotice>
    <div v-else class="alert-items">
      <article v-for="alert in result.items" :key="alert.id" class="alert-card" :aria-label="`${alert.security.ticker} ${RULE_NAMES[alert.rule]}预警`">
        <header class="alert-heading"><div><p class="eyebrow">价格预警 · {{ RULE_NAMES[alert.rule] }}</p><h2>{{ alert.security.ticker }} <small>{{ alert.security.name }}</small></h2></div><strong class="alert-result negative">{{ resultText(alert.result) }}</strong></header>
        <dl class="alert-facts"><div><dt>触发交易日</dt><dd>{{ alert.tradeDate }}</dd></div><div><dt>{{ alert.rule === 'rapid' ? '5 交易日前基准' : '60 交易日区间高点' }}</dt><dd>{{ priceText(alert.evidence.basePrice) }} {{ alert.security.currency }}<small>{{ alert.evidence.baseDate }}</small></dd></div><div><dt>最新 adj_close</dt><dd>{{ priceText(alert.evidence.latestPrice) }} {{ alert.security.currency }}<small>{{ formatTime(alert.marketTime) }}</small></dd></div></dl>
        <p class="price-basis">{{ alert.priceBasis }}</p>
        <section class="valuation-layer"><span>估值候选层</span><strong>{{ VALUATION_NAMES[alert.valuation] || '估值数据不足' }}</strong><p>{{ alert.valuationReason }}</p><small>未满足估值条件不代表公司不好。</small></section>
        <div class="alert-links"><button class="secondary" @click="selected=alert">查看依据</button><RouterLink class="button secondary" :to="researchTarget(alert.security.ticker)">查看研究</RouterLink></div>
        <p class="monitoring-report-age" v-if="alert.report">已有报告生成于 {{ formatTime(alert.report.generatedAt) }}；数据截止 {{ formatTime(alert.report.analysisAsOf) }}。不是本次预警新生成的报告。</p>
      </article>
    </div>
    <StateNotice v-if="moreError" title="更多预警读取失败" tone="error"><p>{{ errorText(moreError) }}</p></StateNotice>
    <button v-if="result.next" class="secondary monitoring-load-more" :disabled="moreBusy" @click="more">{{ moreBusy ? '正在加载更多…' : moreError ? '重试加载更多' : '加载更多' }}</button>
  </template>
  <AlertEvidence v-if="selected" :alert="selected" @close="selected=null" />
</MonitoringFrame></template>
