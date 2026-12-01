<script setup>
import { STATUS_NAMES } from '../lib/content.js'
defineProps({ status: String, expired: Boolean })
const icons = { queued: '◷', fetching: '↓', analyzing: '◌', validating: '◇', completed: '✓', partial: '△', failed: '!' }
</script>
<template><span class="status-badge" :class="expired ? 'expired' : status"><span aria-hidden="true">{{ expired ? '◷' : icons[status] || '○' }}</span> {{ expired ? '记录已过期' : STATUS_NAMES[status] || '状态暂无数据' }}</span></template>
