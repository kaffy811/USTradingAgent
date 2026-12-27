<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import MonitoringFrame from '../components/monitoring/MonitoringFrame.vue'
import RuleState from '../components/monitoring/RuleState.vue'
import RuleSettings from '../components/monitoring/RuleSettings.vue'
import StateNotice from '../components/StateNotice.vue'
import BaseDialog from '../components/BaseDialog.vue'
import { useMonitoringGateway, useMonitoringRead } from '../monitoring/useMonitoring.js'
import { priceText, researchTarget } from '../monitoring/presentation.js'
import { validateTicker, errorText } from '../lib/content.js'
const gateway = useMonitoringGateway()
const { data: items, loading, error, refresh } = useMonitoringRead(gateway, signal => gateway.listWatchlist(signal), () => [])
const ticker = ref(''), busy = ref(false), feedback = ref(''), mutationError = ref(null), removal = ref(null), settings = ref(false)
let alive = true, operation = 0
watch(() => [gateway.session?.status, gateway.scenario?.value, gateway.revision?.value], () => { ++operation; busy.value = false; feedback.value = ''; mutationError.value = null; removal.value = null; settings.value = false })
onBeforeUnmount(() => { alive = false; ++operation })
async function modify(action) {
  if (busy.value) return
  const current = ++operation; busy.value = true; feedback.value = ''; mutationError.value = null
  try {
    const result = await action()
    if (!alive || current !== operation) return
    feedback.value = result.message; removal.value = null
    await refresh(true)
  } catch (failure) { if (alive && current === operation) mutationError.value = failure }
  finally { if (alive && current === operation) busy.value = false }
}
function add() {
  const checked = validateTicker(ticker.value); ticker.value = checked.ticker
  if (checked.code) { mutationError.value = { code: checked.code }; return }
  modify(() => gateway.addWatchlist(checked.ticker))
}
</script>
<template><MonitoringFrame title="观察列表" description="把关注的证券、价格口径和两条规则放在一起核对。">
  <div class="monitoring-toolbar"><form class="watchlist-add" :aria-busy="busy" @submit.prevent="add"><label for="watch-ticker">搜索并添加普通股</label><div><input id="watch-ticker" v-model="ticker" placeholder="输入 Ticker，例如 AAPL" maxlength="8" autocomplete="off" :disabled="busy" aria-describedby="watch-add-help"><button :disabled="busy || loading">{{ busy ? '正在处理…' : '添加关注' }}</button></div><small id="watch-add-help">Fixture 可添加 AAPL、NVDA。正式证券范围和身份以后端确认为准。</small></form><button class="secondary" @click="settings=true">规则设置</button></div>
  <p v-if="feedback" class="monitoring-feedback" role="status">{{ feedback }}</p>
  <StateNotice v-if="mutationError" tone="error" title="操作未完成" urgent><p>{{ errorText(mutationError) }}</p></StateNotice>
  <StateNotice v-if="loading && !items.length" title="正在读取观察列表" role="status"><p>正在读取保存的证券和评估状态……</p></StateNotice>
  <StateNotice v-else-if="error" title="观察列表读取失败" tone="error"><p>{{ errorText(error) }}</p><button class="secondary" @click="refresh">重新读取</button></StateNotice>
  <StateNotice v-else-if="!items.length" title="还没有关注的证券"><p>添加关注的美股，查看急跌和深度回撤信号。</p><p v-if="gateway.fixture">当前仅演示上述交互；没有后台持续监控。</p></StateNotice>
  <div v-else class="watchlist-items">
    <article v-for="item in items" :key="item.security.id" class="watchlist-card" :aria-label="`${item.security.ticker} 观察项`">
      <div class="watchlist-identity"><div><h2>{{ item.security.ticker }} <small>{{ item.security.name }}</small></h2><p>普通股身份：{{ item.identityLabel }}</p></div><div class="watchlist-price"><strong>{{ priceText(item.latestPrice) }}</strong><span>{{ item.security.currency }} · 收盘数据</span><small>交易日 {{ item.latestDate || '暂无数据' }}</small></div></div>
      <p class="price-basis">{{ item.priceBasis }}</p>
      <StateNotice v-if="item.reason" tone="warning" title="未评估"><p>{{ item.reason }}</p></StateNotice>
      <div class="watchlist-rules"><RuleState v-for="rule in ['rapid','drawdown']" :key="rule" :rule="rule" :evaluation="item.evaluations[rule]" /></div>
      <div class="watchlist-footer"><p>最近预警交易日：{{ item.lastAlertDate || '暂无记录' }}</p><div><RouterLink class="button secondary" :to="researchTarget(item.security.ticker)">查看研究</RouterLink><button class="text-button" :disabled="busy" :aria-label="`移除 ${item.security.ticker}`" @click="removal=item">移除</button></div></div>
    </article>
  </div>
  <RuleSettings v-if="settings" @close="settings=false" @saved="refresh" />
  <BaseDialog v-if="removal" title="确认移除关注" @close="!busy && (removal=null)"><p>移除 {{ removal.security.ticker }} · {{ removal.security.name }}？</p><p>此操作只移除观察项，不删除已有研究报告或历史预警。</p><StateNotice v-if="mutationError" tone="error">{{ errorText(mutationError) }}</StateNotice><div class="monitoring-actions"><button class="secondary" :disabled="busy" @click="removal=null">取消</button><button :disabled="busy" @click="modify(() => gateway.removeWatchlist(removal.security.id))">{{ busy ? '正在移除…' : '确认移除' }}</button></div></BaseDialog>
</MonitoringFrame></template>
