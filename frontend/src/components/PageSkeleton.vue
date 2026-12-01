<script setup>defineProps({ label: { type: String, default: '正在读取分析记录……' } })</script>
<template><div class="skeleton" role="status" aria-busy="true"><p>◷ {{ label }}</p><div class="skeleton-line wide"></div><div class="skeleton-line"></div><div class="skeleton-block"></div></div></template>
