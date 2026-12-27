<script setup>
import BaseDialog from '../BaseDialog.vue'
import { RULE_NAMES, VALUATION_NAMES, priceText, resultText } from '../../monitoring/presentation.js'
import { formatTime } from '../../lib/content.js'
defineProps({ alert: Object })
defineEmits(['close'])
</script>
<template><BaseDialog :title="`${RULE_NAMES[alert.rule]}依据 · ${alert.security.ticker}`" @close="$emit('close')">
  <p v-if="alert.fixture" class="fixture-notice">Fixture 合成依据，非真实证券触发记录。</p>
  <dl class="evidence-facts">
    <div><dt>证券</dt><dd>{{ alert.security.ticker }} · {{ alert.security.name }}</dd></div>
    <div><dt>触发交易日</dt><dd>{{ alert.tradeDate }}</dd></div>
    <div v-if="alert.rule === 'drawdown'"><dt>最近 60 个交易日范围（含最新交易日）</dt><dd>{{ alert.evidence.rangeStart }} 至 {{ alert.evidence.latestDate }}</dd></div>
    <div><dt>{{ alert.rule === 'rapid' ? '5 个交易日前基准日期 / adj_close' : '区间最高 adj_close 日期 / 价格' }}</dt><dd>{{ alert.evidence.baseDate || '暂无数据' }} / {{ priceText(alert.evidence.basePrice) }} {{ alert.security.currency }}</dd></div>
    <div><dt>最新交易日 / adj_close</dt><dd>{{ alert.evidence.latestDate || '暂无数据' }} / {{ priceText(alert.evidence.latestPrice) }} {{ alert.security.currency }}</dd></div>
    <div><dt>{{ alert.rule === 'rapid' ? '跌幅' : '回撤' }}（由结果提供方给出）</dt><dd class="monitoring-number">{{ resultText(alert.result) }}</dd></div>
    <div><dt>本次阈值 / 规则版本</dt><dd>≤ −{{ alert.threshold }}% / {{ alert.ruleVersion }}</dd></div>
    <div><dt>价格序列 / 调整说明</dt><dd>{{ alert.priceBasis }}</dd></div>
    <div><dt>来源</dt><dd>{{ alert.source }}</dd></div>
    <div><dt>市场价格时间</dt><dd>{{ formatTime(alert.marketTime) }}</dd></div>
    <div><dt>数据读取时间（不等于价格时间）</dt><dd>{{ formatTime(alert.fetchedAt) }}</dd></div>
  </dl>
  <p class="muted">{{ alert.rule === 'rapid' ? '公式：最新 adj_close ÷ 5 个交易日前 adj_close − 1。' : '公式：最新 adj_close ÷ 近 60 个交易日最高 adj_close − 1。' }} 界面只展示提供的计算结果，不重新判定触发。</p>
  <section class="valuation-layer"><h3>估值候选层</h3><strong>{{ VALUATION_NAMES[alert.valuation] || '估值数据不足' }}</strong><p>{{ alert.valuationReason }}</p><p>未满足估值条件不代表公司不好；价格预警不代表公司被低估。</p></section>
</BaseDialog></template>
