<script setup>
import BaseDialog from './BaseDialog.vue'
import StateNotice from './StateNotice.vue'
import { FIRST_USE, VERSION } from '../lib/content.js'
defineProps({ version: String })
const emit = defineEmits(['close', 'confirm'])
</script>
<template><BaseDialog title="首次使用声明" @close="emit('close')"><p>{{ FIRST_USE }}</p><p class="muted">声明版本：{{ version || '暂无数据' }}</p><StateNotice v-if="version !== VERSION" tone="warning">当前声明版本暂不可确认，请稍后重新读取服务配置。</StateNotice><button class="full-width" :disabled="version !== VERSION" @click="emit('confirm')">我已阅读并了解，继续研究</button><button class="text-button full-width" @click="emit('close')">暂不继续</button></BaseDialog></template>
