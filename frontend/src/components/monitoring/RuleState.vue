<script setup>
import { RULE_NAMES, EVALUATION_NAMES, resultText } from '../../monitoring/presentation.js'
defineProps({ rule: String, evaluation: Object })
</script>
<template><div class="rule-state"><span>{{ RULE_NAMES[rule] }}</span><strong :class="evaluation?.state === 'triggered' ? 'negative' : ''">{{ EVALUATION_NAMES[evaluation?.state] || '未评估' }}</strong><span v-if="evaluation?.state === 'triggered' || evaluation?.state === 'clear'" class="monitoring-number">{{ resultText(evaluation.result) }}</span><small v-if="evaluation?.reason">{{ evaluation.reason }}</small></div></template>
