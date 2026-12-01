<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { createChart, ColorType, CrosshairMode, LineStyle } from 'lightweight-charts'
import StateNotice from './StateNotice.vue'

const props = defineProps({ bars: { type: Array, default: () => [] }, status: String, reason: String })
const element = ref(null), failed = ref(false), hovered = ref(null)
const activeBar = computed(() => props.status === 'ok' ? hovered.value || props.bars.at(-1) || null : null)
const barFormatter = new Intl.NumberFormat('en-US', { maximumFractionDigits: 20 })
const barValue = value => typeof value === 'number' && Number.isFinite(value) ? barFormatter.format(value) : '—'
let chart, observer

function onCrosshairMove(event) {
  if (!event.point || event.point.x < 0 || event.point.y < 0 || !event.time) { hovered.value = null; return }
  const time = typeof event.time === 'string' ? event.time
    : typeof event.time === 'object' ? `${event.time.year}-${String(event.time.month).padStart(2, '0')}-${String(event.time.day).padStart(2, '0')}` : null
  // Read the original bar, including its original volume. No financial calculation.
  hovered.value = props.bars.find(bar => bar.time === time) || null
}
function dispose() {
  observer?.disconnect()
  chart?.unsubscribeCrosshairMove(onCrosshairMove)
  chart?.remove()
  chart = null
  hovered.value = null
}
function draw() {
  dispose(); failed.value = false
  if (!element.value || props.status !== 'ok' || !props.bars.length) return
  try {
    const css = getComputedStyle(element.value)
    const color = name => css.getPropertyValue(name).trim()
    const height = () => parseInt(getComputedStyle(element.value).getPropertyValue('--chart-height'), 10) || 392
    chart = createChart(element.value, {
      height: height(), width: element.value.clientWidth,
      layout: { background: { type: ColorType.Solid, color: 'rgba(0, 0, 0, 0)' }, textColor: color('--muted'), fontFamily: color('--font-numeric'), fontSize: 11 },
      grid: { vertLines: { visible: false }, horzLines: { color: color('--border'), style: LineStyle.Dashed } },
      crosshair: { mode: CrosshairMode.Magnet,
        vertLine: { color: color('--muted'), style: LineStyle.Dashed, labelBackgroundColor: color('--surface-raised') },
        horzLine: { color: color('--muted'), style: LineStyle.Dashed, labelBackgroundColor: color('--surface-raised') },
      },
      rightPriceScale: { borderVisible: false },
      timeScale: { borderVisible: false, rightOffset: 1, minBarSpacing: 8 },
    })
    const up = color('--positive'), down = color('--negative')
    chart.addCandlestickSeries({ upColor: up, downColor: down, wickUpColor: up, wickDownColor: down, borderVisible: false }).setData(props.bars)
    chart.timeScale().fitContent()
    chart.subscribeCrosshairMove(onCrosshairMove)
    observer = new ResizeObserver(() => chart?.applyOptions({ width: element.value?.clientWidth || 0, height: height() }))
    observer.observe(element.value)
  } catch { dispose(); failed.value = true }
}
onMounted(draw)
watch(() => [props.bars, props.status], draw, { flush: 'post' })
onBeforeUnmount(dispose)
</script>
<template>
  <section class="chart-panel panel" aria-label="日 K 线图">
    <div class="section-heading">
      <div><h2>日 K 线</h2><span class="muted">后端历史日线 · {{ bars.length }} 根 / 最多 120 根</span></div>
      <div v-if="activeBar" class="chart-period"><strong>{{ activeBar.time }}</strong><small>{{ hovered ? '十字准星所选交易日' : '最近交易日 · 悬停或触摸查看' }}</small></div>
    </div>
    <dl v-if="status === 'ok' && bars.length" class="chart-readout" aria-label="日线 OHLCV 详情" data-testid="chart-ohlcv">
      <div><dt>开盘 O</dt><dd data-ohlcv="open">{{ barValue(activeBar?.open) }}</dd></div>
      <div><dt>最高 H</dt><dd data-ohlcv="high">{{ barValue(activeBar?.high) }}</dd></div>
      <div><dt>最低 L</dt><dd data-ohlcv="low">{{ barValue(activeBar?.low) }}</dd></div>
      <div><dt>收盘 C</dt><dd data-ohlcv="close">{{ barValue(activeBar?.close) }}</dd></div>
      <div><dt>成交量 V</dt><dd data-ohlcv="volume">{{ barValue(activeBar?.volume) }}</dd></div>
    </dl>
    <div v-if="status === 'ok' && bars.length" ref="element" class="price-chart" data-testid="price-chart" role="img" aria-label="拆股调整日 K 线图"></div>
    <StateNotice v-else title="历史行情不足，已跳过价格趋势分析。">缺失原因：{{ reason || '暂无数据' }}</StateNotice>
    <StateNotice v-if="failed" tone="warning">图表暂时无法显示，请重新读取报告。</StateNotice>
    <p class="muted chart-caption">拆股调整，不含分红总回报</p>
  </section>
</template>
