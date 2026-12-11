<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'

// Presentation only: backgrounding never pauses requests, SSE or task recovery.
const paused = ref(false)
const updateVisibility = () => { paused.value = document.hidden }
onMounted(() => {
  updateVisibility()
  document.addEventListener('visibilitychange', updateVisibility)
})
onBeforeUnmount(() => document.removeEventListener('visibilitychange', updateVisibility))
</script>
<template><div class="motion-boundary" :class="{ 'motion-paused': paused }"><slot /></div></template>
