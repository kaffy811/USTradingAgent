<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
defineProps({ title: String })
const emit = defineEmits(['close']), element = ref(null)
let previousFocus, overflow
onMounted(() => {
  previousFocus = document.activeElement; overflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'; element.value.showModal()
})
onBeforeUnmount(() => {
  element.value?.close(); document.body.style.overflow = overflow
  if (previousFocus?.isConnected) previousFocus.focus()
})
</script>
<template><dialog ref="element" class="dialog" :aria-label="title" @cancel.prevent="emit('close')"><div class="dialog-heading"><h2>{{ title }}</h2><button class="icon-button secondary" type="button" aria-label="关闭弹窗" @click="emit('close')">×</button></div><slot /></dialog></template>
