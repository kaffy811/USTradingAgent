<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { request, authHeaders } from '../api.js'
import { useAuthStore } from '../stores/auth.js'
import { formatTime } from '../lib/content.js'
import StatusBadge from '../components/StatusBadge.vue'
import StateNotice from '../components/StateNotice.vue'
import PageSkeleton from '../components/PageSkeleton.vue'
const auth = useAuthStore(), items = ref([]), next = ref(null), error = ref(null), busy = ref(false), failedMore = ref(false)
let controller, alive = true
async function load(more = false) {
  if (busy.value) return
  busy.value = true; error.value = null; failedMore.value = more
  controller = new AbortController()
  try {
    const page = await request('/api/history' + (more && next.value ? '?cursor=' + encodeURIComponent(next.value) : ''), { headers: authHeaders(auth.token), signal: controller.signal })
    if (!alive) return
    items.value = more ? [...items.value, ...page.items.filter(row => !items.value.some(old => old.run_id === row.run_id))] : page.items
    next.value = page.next_cursor
  } catch (cause) { if (alive) { error.value = cause; if (cause.status === 401) auth.logout({ expired: true }) } }
  finally { if (alive) busy.value = false }
}
onMounted(() => load())
onBeforeUnmount(() => { alive = false; controller?.abort() })
</script>
<template><section class="history-page"><div class="page-title"><div><p class="eyebrow">你的研究档案</p><h1>研究历史</h1></div><RouterLink class="button secondary" to="/">开始新研究 ↗</RouterLink></div><p class="muted">仅显示当前账号的分析记录，最多保留三十天。时间为分析发起时间，报告内容可能提前过期。</p>
  <PageSkeleton v-if="busy && !items.length" label="正在加载研究历史……" />
  <StateNotice v-if="error" tone="error" urgent title="加载失败，请重试。"><p v-if="error.status === 401">登录已失效，请返回首页重新登录。</p><RouterLink v-if="error.status === 401" class="button" :to="{path:'/',query:{login:'1',returnTo:'/history'}}">返回首页登录</RouterLink><button v-else :disabled="busy" @click="load(failedMore)">重新读取列表</button></StateNotice>
  <StateNotice v-if="!busy && !error && !items.length" title="还没有分析记录，去分析。"><p>输入一只美股代码，从有来源的研究开始。</p><RouterLink class="button" to="/">去分析</RouterLink></StateNotice>
  <div v-if="items.length" class="history-table" role="list" aria-label="分析历史"><div class="history-head" aria-hidden="true"><span>股票 / 公司</span><span>分析发起时间</span><span>任务状态</span><span>缓存</span></div><RouterLink v-for="row in items" :key="row.run_id" role="listitem" class="history-row" :to="`/analysis/${encodeURIComponent(row.run_id)}`"><div class="history-company"><strong>{{ row.ticker }}</strong><span>{{ row.company_name || '公司名称暂无数据' }}</span></div><time><span class="mobile-label">分析发起时间</span>{{ formatTime(row.created_at) }}</time><StatusBadge :status="row.status" :expired="row.expired" /><span class="cache-label">{{ row.cache_hit ? '✓ 缓存命中' : '—' }}</span></RouterLink></div>
  <button v-if="next" class="secondary load-more" :disabled="busy" @click="load(true)">{{ busy ? '正在加载…' : '加载更多' }}</button>
</section></template>
