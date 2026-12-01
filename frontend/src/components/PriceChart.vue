<script setup>
import { ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { createChart } from 'lightweight-charts'
import StateNotice from './StateNotice.vue'
const props = defineProps({ bars: { type: Array, default: () => [] }, status: String, reason: String })
const element = ref(null), failed = ref(false)
let chart, observer
function dispose() { observer?.disconnect(); chart?.remove(); chart = null }
function draw() {
  dispose(); failed.value = false
  if (!element.value || props.status !== 'ok' || !props.bars.length) return
  try {
    const css = getComputedStyle(element.value)
    chart = createChart(element.value, { height: 320, width: element.value.clientWidth,
      layout: { background: { color: css.getPropertyValue('--surface').trim() }, textColor: css.getPropertyValue('--muted').trim(), fontFamily: 'system-ui' },
      grid: { vertLines: { visible: false }, horzLines: { color: css.getPropertyValue('--border').trim() } },
      rightPriceScale: { borderVisible: false }, timeScale: { borderVisible: false },
    })
    const up = css.getPropertyValue('--positive').trim(), down = css.getPropertyValue('--negative').trim()
    chart.addCandlestickSeries({ upColor: up, downColor: down, wickUpColor: up, wickDownColor: down, borderVisible: false }).setData(props.bars)
    chart.timeScale().fitContent()
    observer = new ResizeObserver(() => chart?.applyOptions({ width: element.value?.clientWidth || 0 })); observer.observe(element.value)
  } catch { dispose(); failed.value = true }
}
onMounted(draw)
watch(() => [props.bars, props.status], draw, { flush: 'post' })
onBeforeUnmount(dispose)
</script>
<template><section class="chart-panel panel" aria-label="日 K 线图"><div class="section-heading"><h2>日 K 线</h2><span class="muted">后端历史日线</span></div><div v-if="status === 'ok' && bars.length" ref="element" class="price-chart" data-testid="price-chart" role="img" aria-label="拆股调整日 K 线图"></div><StateNotice v-else title="历史行情不足，已跳过价格趋势分析。">缺失原因：{{ reason || '暂无数据' }}</StateNotice><StateNotice v-if="failed" tone="warning">图表暂时无法显示，请重新读取报告。</StateNotice><p class="muted chart-caption">拆股调整，不含分红总回报</p></section></template>
