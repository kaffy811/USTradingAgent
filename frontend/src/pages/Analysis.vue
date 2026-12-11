<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '../stores/auth.js'
import { useAnalysisRun } from '../composables/useAnalysisRun.js'
import { DISCLAIMER, STAGES, STATUS_NAMES, CHAPTERS, formatTime, formatValue, errorText } from '../lib/content.js'
import { renderMarkdown, safeURL } from '../lib/markdown.js'
import StatusBadge from '../components/StatusBadge.vue'
import StateNotice from '../components/StateNotice.vue'
import PageSkeleton from '../components/PageSkeleton.vue'
import ResearchSummary from '../components/ResearchSummary.vue'
import FinancialMetrics from '../components/FinancialMetrics.vue'
import PriceChart from '../components/PriceChart.vue'
import EvidenceLinks from '../components/EvidenceLinks.vue'
import DataGapNotice from '../components/DataGapNotice.vue'
const route = useRoute(), auth = useAuthStore()
const { data, report, error, loading, connection, transport, loginTo, reload } = useAnalysisRun(route, auth)
const snapshot = computed(() => report.value || data.value?.snapshot || {})
const statuses = computed(() => report.value?.source_status || data.value?.snapshot?.source_status || data.value?.module_status || {})
const gaps = computed(() => snapshot.value.data_gaps || [])
const priceChange = computed(() => snapshot.value.metrics?.find(metric => metric.metric_id === 'price_change'))
const changeTone = computed(() => typeof priceChange.value?.value !== 'number' ? 'neutral' : priceChange.value.value > 0 ? 'positive' : priceChange.value.value < 0 ? 'negative' : 'neutral')
const active = computed(() => ['queued','fetching','analyzing','validating'].includes(data.value?.status))
// Fade only after this view actually observed an active backend stage.
// Opening a completed report or a history record has no entry motion.
const revealChapters = ref(false)
watch([() => route.params.runId, loading, active], ([id, isLoading, isActive], previous = []) => {
  if (id !== previous[0] || isLoading) revealChapters.value = false
  if (isActive) revealChapters.value = true
}, { immediate: true })
const inaccessible = computed(() => [403,404].includes(error.value?.status))
const expired = computed(() => data.value?.expired || error.value?.status === 410)
const stages = ['queued','fetching','analyzing','validating']
const barReason = computed(() => gaps.value.find(g => g.module === 'bars')?.reason_code)
const retryTo = computed(() => ({ path: '/', query: { ticker: data.value?.ticker, research: '1' } }))
</script>
<template><section class="report-page">
  <PageSkeleton v-if="loading" />
  <StateNotice v-else-if="!data" tone="error" urgent :title="inaccessible ? '记录不存在或无权访问' : expired ? '记录已过期' : error?.status === 401 ? '登录已失效，请重新登录' : '报告暂时无法读取'"><p v-if="!inaccessible && !expired && error?.status !== 401">{{ errorText(error) }}</p><RouterLink v-if="error?.status === 401" class="button" :to="loginTo">返回首页登录</RouterLink><button v-else-if="!inaccessible && !expired" @click="reload">重新读取</button><RouterLink class="button secondary" to="/">返回首页</RouterLink></StateNotice>
  <template v-else>
    <div class="report-heading">
      <div><p class="eyebrow">美股证券研究 · US EQUITY RESEARCH</p><h1>{{ data.ticker }} <span>{{ data.company_name || '公司名称暂无数据' }}</span></h1></div>
      <section v-if="!expired" class="quote-anchor" aria-label="延迟报价">
        <p class="eyebrow">分钟收盘价 · 延迟快照</p>
        <strong class="quote-value">{{ formatValue(snapshot.quote?.price) }} <small>{{ snapshot.security?.currency || '—' }}</small></strong>
        <p class="quote-change"><strong :class="changeTone" data-testid="quote-change"><span aria-hidden="true">{{ priceChange?.value > 0 ? '↑ ' : priceChange?.value < 0 ? '↓ ' : '' }}</span>{{ formatValue(priceChange?.value, 'ratio') }}</strong><span class="change-label">价格变化<template v-if="priceChange?.status === 'stale'"> · 过期快照</template></span></p>
      </section>
      <StatusBadge :status="data.status" :expired="!!expired" />
    </div>
    <aside class="report-disclaimer"><strong>研究参考 · 非投资建议</strong><p>{{ DISCLAIMER }}</p><span lang="en">Not Financial Advice</span></aside>
    <p v-if="data.is_demo" class="report-demo"><span aria-hidden="true">ⓘ</span> <strong>演示数据</strong> · 以下数值均为固定模拟样本，非真实行情与投资建议</p>
    <div class="report-metadata"><p><span>行情时间</span>{{ formatTime(snapshot.quote?.as_of) }}</p><p><span>报告生成时间</span>{{ formatTime(report?.generated_at) }}</p><p><span>分析截止</span>{{ formatTime(snapshot.analysis_as_of) }}</p><p><span>数据属性</span>{{ data.is_demo ? '演示固定快照' : data.snapshot?.quote?.session_label || '交易时段标识暂无数据' }}<template v-if="snapshot.quote?.delay_seconds != null"> · 授权延迟 {{ snapshot.quote.delay_seconds }} 秒</template></p></div>
    <DataGapNotice :gaps="gaps" :statuses="statuses" :partial="data.status === 'partial'" />
    <StateNotice v-if="expired" tone="warning" title="记录已过期"><p>历史信息仍可查看；报告内容不会自动重新生成。</p><RouterLink class="button secondary" :to="{path:'/',query:{ticker:data.ticker}}">返回首页重新研究</RouterLink></StateNotice>
    <template v-else>
      <StateNotice v-if="connection" tone="warning" :title="connection"><p>{{ transport === 'polling' ? '正在每 5 秒读取原任务状态。' : '正在尝试恢复原任务连接。' }}</p><button class="secondary" @click="reload">重新读取原任务</button></StateNotice>
      <StateNotice v-if="error" tone="error" urgent :title="inaccessible ? '记录不存在或无权访问' : error.status === 401 ? '登录已失效，请重新登录' : '状态更新暂不可用'"><p v-if="!inaccessible">{{ errorText(error) }}</p><RouterLink v-if="error.status === 401" class="button" :to="loginTo">返回首页登录</RouterLink><button v-else-if="!inaccessible" class="secondary" @click="reload">重新读取</button></StateNotice>
      <StateNotice v-if="data.cache_hit" tone="success">已复用有效缓存，不占用新生成额度。</StateNotice>
      <section v-if="active" class="progress-panel" aria-label="分析进度"><div class="section-heading"><h2>正在整理证据</h2><StatusBadge :status="data.status" /></div><p role="status" class="stage-message">{{ STAGES[data.status] }}</p><ol class="stages"><li v-for="(stage, i) in stages" :key="stage" :aria-current="stage === data.status ? 'step' : undefined" :class="{passed:stages.indexOf(data.status)>i}"><span aria-hidden="true">{{ stages.indexOf(data.status)>i ? '✓' : '○' }}</span>{{ STATUS_NAMES[stage] }}</li></ol><p class="muted">阶段由后台真实任务更新，离开页面不会取消分析。</p></section>
      <StateNotice v-if="data.status === 'failed'" tone="error" urgent :title="STAGES.failed"><p>错误代码：{{ data.error_code || '暂无数据' }}</p><p>已获取的数据仍可查看。重试将发起新的研究请求；是否可执行由服务端判断。</p><RouterLink class="button" :to="retryTo" role="button">重试分析</RouterLink></StateNotice>
      <StateNotice v-if="!report && !active && data.status !== 'failed'" title="暂无报告内容"><button class="secondary" @click="reload">重新读取原任务</button></StateNotice>
      <div v-if="report || snapshot.quote || snapshot.metrics?.length" class="quantitative-grid">
        <div class="price-column"><PriceChart :key="String(route.params.runId)" :bars="snapshot.price_bars || []" :status="statuses.bars" :reason="barReason" /></div>
        <FinancialMetrics :metrics="snapshot.metrics || []" :sources="snapshot.sources || []" :currency="snapshot.security?.currency" />
      </div>
      <ResearchSummary v-if="report" :summary="report.summary" :sources="report.sources" />
      <nav v-if="report" class="chapter-nav" aria-label="报告章节"><a v-for="(title,key) in CHAPTERS" :key="key" :href="`#chapter-${key}`">{{ title }}</a><a href="#report-sources">数据来源</a></nav>
      <Transition name="chapter-reveal" :css="revealChapters" @after-enter="revealChapters = false">
        <div v-if="report" class="chapter-grid"><article v-for="(title,key,index) in CHAPTERS" :id="`chapter-${key}`" :key="key" class="chapter"><p class="eyebrow">第 {{ index+1 }} 章</p><h2>{{ title }}</h2><div class="markdown" v-html="renderMarkdown(report.sections[key].markdown)"></div><EvidenceLinks :ids="report.sections[key].evidence_ids" :sources="report.sources" /></article></div>
      </Transition>
      <section v-if="snapshot.sources?.length" id="report-sources" class="sources"><h2>可核对来源</h2><p class="muted">核对披露期间、发布时间与原始资料；来源不代表对 AI 结论的认可。</p><ul><li v-for="source in snapshot.sources" :id="`source-${source.id}`" :key="source.id"><a v-if="safeURL(source.url)" :href="safeURL(source.url)" target="_blank" rel="noopener noreferrer">{{ source.provider }} · {{ source.id }} ↗</a><span v-else>{{ source.provider }} · {{ source.id }} · 原始链接暂无数据</span><time>{{ formatTime(source.as_of) }}</time></li></ul><DataGapNotice :gaps="gaps" :statuses="statuses" /></section>
    </template>
  </template>
</section></template>
