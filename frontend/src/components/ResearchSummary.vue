<script setup>
import EvidenceLinks from './EvidenceLinks.vue'
defineProps({ summary: Object, sources: Array })
</script>
<template><section class="summary-card" aria-label="核心摘要"><p class="eyebrow">研究摘要</p><h2>{{ summary.headline }}</h2><ul class="takeaways"><li v-for="(point, index) in summary.key_points" :key="index"><p>{{ point.text }}</p><EvidenceLinks :ids="point.evidence_ids" :sources="sources" /></li></ul><p v-if="!summary.key_points.length" class="muted">关键重点：暂无数据</p></section></template>
