<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import BaseDialog from '../BaseDialog.vue'
import StateNotice from '../StateNotice.vue'
import { useMonitoringGateway, useMonitoringRead } from '../../monitoring/useMonitoring.js'
import { validThreshold, RULE_NAMES } from '../../monitoring/presentation.js'
import { formatTime, errorText } from '../../lib/content.js'
const emit = defineEmits(['close','saved']), gateway = useMonitoringGateway()
const { data: rules, loading, error, refresh } = useMonitoringRead(gateway, signal => gateway.readRules(signal), () => null)
const rapid = ref(''), drawdown = ref(''), preview = ref(null), busy = ref(false), failure = ref(null), message = ref('')
let alive = true, operation = 0
watch(rules, value => { if (value) { rapid.value = value.rapid; drawdown.value = value.drawdown } })
watch([rapid, drawdown], () => { ++operation; preview.value = null; failure.value = null; message.value = '' })
onBeforeUnmount(() => { alive = false; ++operation })
const valid = computed(() => validThreshold(rapid.value) && validThreshold(drawdown.value))
const editable = computed(() => rules.value?.previewAvailable === true)
function defaults() { rapid.value = 20; drawdown.value = 30; message.value = '已填入标准阈值；预览并确认后才会保存。' }
async function getPreview() {
  if (busy.value || !editable.value || !valid.value) return
  const current = ++operation; busy.value = true; preview.value = null; failure.value = null
  try {
    const value = await gateway.previewRules({ rapid: Number(rapid.value), drawdown: Number(drawdown.value) })
    if (alive && current === operation) preview.value = value
  } catch (value) { if (alive && current === operation) failure.value = value }
  finally { if (alive && current === operation) busy.value = false }
}
async function save() {
  if (busy.value || !editable.value || !valid.value || !preview.value?.token) return
  const current = ++operation; busy.value = true; failure.value = null
  try {
    await gateway.saveRules({ rapid: Number(rapid.value), drawdown: Number(drawdown.value), previewToken: preview.value.token, revision: rules.value.revision })
    if (!alive || current !== operation) return
    preview.value = null; await refresh(); message.value = '规则已保存，当前有效参数已更新。'; emit('saved')
  } catch (value) { if (alive && current === operation) { failure.value = value; preview.value = null } }
  finally { if (alive && current === operation) busy.value = false }
}
</script>
<template><BaseDialog title="规则设置" @close="!busy && emit('close')">
  <p v-if="gateway.fixture" class="fixture-notice">Fixture 参数与预览次数，不是真实回测；不影响正式规则。</p>
  <StateNotice v-if="loading" title="正在读取有效规则" />
  <StateNotice v-else-if="error" title="规则读取失败" tone="error"><p>{{ errorText(error) }}</p><button @click="refresh">重新读取</button></StateNotice>
  <template v-else-if="rules">
    <p>当前有效：急跌 ≤ −{{ rules.rapid }}%（5 个交易日）；深度回撤 ≤ −{{ rules.drawdown }}%（60 个交易日）。两条默认开启。</p>
    <StateNotice v-if="!editable" title="历史预览暂不可用" tone="warning"><p>暂不开放自定义保存。标准规则仍可使用；缺失的预览次数不显示为 0。</p></StateNotice>
    <form :aria-busy="busy" @submit.prevent="getPreview">
      <label for="rapid-threshold">急跌阈值（10%–50%）</label><input id="rapid-threshold" v-model="rapid" type="number" min="10" max="50" step="any" :disabled="busy || !editable" :aria-invalid="!validThreshold(rapid)">
      <p>窗口：5 个交易日</p>
      <label for="drawdown-threshold">深度回撤阈值（10%–50%）</label><input id="drawdown-threshold" v-model="drawdown" type="number" min="10" max="50" step="any" :disabled="busy || !editable" :aria-invalid="!validThreshold(drawdown)">
      <p>窗口：60 个交易日（含最新交易日）</p>
      <p v-if="!valid" role="alert">阈值必须在 10%–50% 之间。</p>
      <div class="monitoring-actions"><button type="button" class="secondary" :disabled="busy || !editable" @click="defaults">恢复默认</button><button :disabled="busy || !editable || !valid">{{ busy ? '正在处理…' : '预览过去五年' }}</button></div>
    </form>
    <section v-if="preview" class="rule-preview" aria-label="历史触发预览"><h3>Fixture 历史预览</h3><p>覆盖 {{ preview.start }} 至 {{ preview.end }}</p><p v-for="rule in ['rapid','drawdown']" :key="rule">{{ RULE_NAMES[rule] }}：{{ preview.counts[rule] === null ? '数据不足，暂无次数' : `${preview.counts[rule]} 次（合成样例）` }}</p><p v-if="preview.notice">{{ preview.notice }}</p><p>确认后才更新有效参数，并保留变更记录。</p><button class="full-width" :disabled="busy || !preview.token" @click="save">确认并保存</button></section>
    <StateNotice v-if="failure" title="规则未保存" tone="error"><p>{{ errorText(failure) }}</p></StateNotice>
    <p v-if="message" role="status">{{ message }}</p>
    <section v-if="rules.audit.length" class="rule-audit"><h3>参数变更记录</h3><p v-for="entry in rules.audit" :key="entry.id">{{ formatTime(entry.at) }} · 急跌 −{{ entry.rapid }}% / 深度回撤 −{{ entry.drawdown }}%</p></section>
    <p class="muted">仅标准模板；不提供未确认的稳健/敏感档位、冷却期或自由表达式。</p>
  </template>
</BaseDialog></template>
