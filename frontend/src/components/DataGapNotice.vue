<script setup>
import { computed } from 'vue'
import StateNotice from './StateNotice.vue'
import { MODULES, METRICS } from '../lib/content.js'
const props = defineProps({ gaps: { type: Array, default: () => [] }, statuses: { type: Object, default: () => ({}) }, partial: Boolean })
const rows = computed(() => {
  const result = [...props.gaps]
  for (const [module, status] of Object.entries(props.statuses)) {
    if (['missing', 'stale', 'failed'].includes(status) && !result.some(g => g.module === module)) result.push({ module, reason_code: null })
  }
  return result
})
const name = module => module.startsWith('fundamentals:') ? `财务数据 · ${METRICS[module.split(':')[1]] || module}` : MODULES[module] || module
</script>
<template><StateNotice v-if="rows.length || partial" tone="warning" title="部分数据暂不可用"><ul class="gap-list"><li v-for="row in rows" :key="row.module">{{ name(row.module) }}：{{ row.reason_code || '具体原因暂无数据' }}<span v-if="statuses[row.module]"> · {{ statuses[row.module] }}</span></li></ul><p v-if="!rows.length">缺失详情暂无数据，可继续阅读已取得内容。</p></StateNotice></template>
