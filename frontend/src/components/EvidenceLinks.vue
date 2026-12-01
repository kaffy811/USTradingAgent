<script setup>
import { safeURL } from '../lib/markdown.js'
defineProps({ ids: { type: Array, default: () => [] }, sources: { type: Array, default: () => [] } })
</script>
<template><div class="evidence-links"><span class="muted">证据</span><template v-for="id in ids" :key="id"><a v-if="safeURL(sources.find(s => s.id === id)?.url)" class="evidence-tag" :href="safeURL(sources.find(s => s.id === id)?.url)" target="_blank" rel="noopener noreferrer">{{ sources.find(s => s.id === id)?.provider }} · {{ id }} ↗</a><a v-else class="evidence-tag" :href="`#source-${id}`">{{ id }} · 核对来源</a></template><span v-if="!ids.length" class="muted">该模块未取得有效证据</span></div></template>
