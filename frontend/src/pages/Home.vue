<script setup>
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth.js'
import { request, authHeaders } from '../api.js'
import { research, loadConfig, acceptQuota, clearQuota } from '../lib/research.js'
import { VERSION, ERRORS, errorText, validateTicker, formatTime } from '../lib/content.js'
import EmailLoginDialog from '../components/EmailLoginDialog.vue'
import DisclaimerDialog from '../components/DisclaimerDialog.vue'
import StateNotice from '../components/StateNotice.vue'
const router = useRouter(), route = useRoute(), auth = useAuthStore()
const ticker = ref(typeof route.query.ticker === 'string' ? route.query.ticker : ''), input = ref(null), busy = ref(false), message = ref(''), failure = ref(null)
const login = ref(false), disclaimer = ref(false), acceptedVersion = ref(null), pending = ref(null)
const key = ref(null), lastBody = ref(''), controller = new AbortController()
let mounted = true, quotaTimer
function cancelPending() {
  pending.value = null; disclaimer.value = false; login.value = false
  if (route.query.login) { const query = { ...route.query }; delete query.login; router.replace({ path: '/', query }) }
}
function pasteTicker(event) {
  const value = event.clipboardData?.getData('text')
  if (value && value.trim().length > 8) {
    event.preventDefault(); ticker.value = value.trim()
    failure.value = { code: 'INVALID_TICKER_FORMAT' }; message.value = ERRORS.INVALID_TICKER_FORMAT
  }
}
function focusSearch(event) {
  if (event.key === '/' && !event.ctrlKey && !event.metaKey && !['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName) && !document.activeElement?.isContentEditable && !login.value && !disclaimer.value) { event.preventDefault(); input.value?.focus() }
}
async function readQuota() {
  clearTimeout(quotaTimer); clearQuota()
  if (!auth.isAuthenticated) return
  const token = auth.token
  try {
    const page = await request('/api/history?limit=1', { headers: authHeaders(token), signal: controller.signal })
    if (mounted && auth.token === token) {
      acceptQuota(page.items?.[0])
      if (research.resetAt) {
        const remaining = new Date(research.resetAt).getTime() - Date.now()
        if (remaining > 0) quotaTimer = setTimeout(readQuota, Math.min(remaining + 100, 2147483647))
      }
    }
  } catch { /* An empty account or unavailable quota is shown as unknown. */ }
}
async function submit() {
  if (busy.value) return
  const checked = validateTicker(ticker.value); ticker.value = checked.ticker
  failure.value = null; message.value = ''
  if (checked.code) { message.value = ERRORS[checked.code]; failure.value = { code: checked.code }; return }
  pending.value = checked.ticker
  await continueResearch()
}
async function continueResearch() {
  if (!pending.value || busy.value) return
  if (!auth.isAuthenticated) { login.value = true; return }
  if (!research.version) {
    try { await loadConfig() } catch { message.value = '服务配置暂不可用，请稍后重试。'; failure.value = {}; return }
  }
  if (acceptedVersion.value !== research.version || research.version !== VERSION) { disclaimer.value = true; return }
  const body = JSON.stringify({ ticker: pending.value, disclaimer_version: research.version })
  if (body !== lastBody.value || !key.value) { key.value = crypto.randomUUID(); lastBody.value = body }
  busy.value = true; message.value = '正在校验股票代码……'; failure.value = null
  try {
    const data = await request('/api/analysis/runs', { method: 'POST', headers: { ...authHeaders(auth.token), 'Idempotency-Key': key.value }, body, signal: controller.signal })
    if (!mounted) return
    acceptQuota(data); pending.value = null
    await router.push(`/analysis/${encodeURIComponent(data.run_id)}`)
  } catch (error) {
    if (!mounted) return
    failure.value = error; message.value = errorText(error)
    if (error.status === 401) { auth.logout({ expired: true }); login.value = true }
    if (error.status === 409 && error.code === 'DISCLAIMER_REQUIRED') {
      acceptedVersion.value = null
      try { await loadConfig(); if (mounted) disclaimer.value = true }
      catch { message.value = '无法读取最新声明，请稍后重试。' }
    }
  } finally { busy.value = false }
}
async function confirmed() {
  if (research.version !== VERSION) return
  acceptedVersion.value = research.version; disclaimer.value = false
  await continueResearch()
}
function safeReturn() {
  const target = route.query.returnTo
  return typeof target === 'string' && (/^\/analysis\/[A-Za-z0-9_.:-]+$/.test(target) || target === '/history') ? target : null
}
async function signedIn() {
  login.value = false; readQuota()
  const target = safeReturn()
  if (target && !pending.value) await router.replace(target)
  else await continueResearch()
}
watch(() => route.query.login, value => { if (value === '1' && !auth.isAuthenticated) login.value = true }, { immediate: true })
watch(() => auth.token, () => { acceptedVersion.value = null; readQuota() })
watch(ticker, () => { if (!busy.value) { key.value = null; lastBody.value = ''; pending.value = null } }, { flush: 'sync' })
onMounted(() => {
  window.addEventListener('keydown', focusSearch); readQuota()
  if (route.query.research === '1' && ticker.value) submit()
})
onBeforeUnmount(() => { mounted = false; controller.abort(); clearTimeout(quotaTimer); window.removeEventListener('keydown', focusSearch) })
</script>
<template><section class="hero"><div class="hero-atmosphere" aria-hidden="true" inert><span class="aurora-field"></span><span class="aurora-grid"></span><span class="aurora-beam"></span></div><p class="eyebrow">美股 AI 研究 · 有来源，可核对</p><h1>看懂一只美股，<br class="desktop-break">从证据开始。</h1><p class="hero-description">汇总价格变化、财报与近期新闻，帮助你形成自己的判断。</p>
  <form class="search-form" @submit.prevent="submit"><label for="ticker">美股代码</label><div class="search-shell"><input id="ticker" ref="input" v-model="ticker" maxlength="8" placeholder="输入 Ticker，例如 AAPL" autocomplete="off" autocapitalize="characters" spellcheck="false" :disabled="busy" :aria-invalid="!!failure" aria-describedby="search-help search-feedback" @paste="pasteTicker"><kbd aria-hidden="true">/</kbd><button :disabled="busy">{{ busy ? '正在校验…' : '开始研究' }} <span aria-hidden="true">↗</span></button></div></form>
  <div class="examples" id="search-help"><span class="muted">试试看</span><button v-for="s in ['AAPL','NVDA','BRK.B']" :key="s" class="pill secondary" :disabled="busy" @click="ticker=s; input?.focus()">{{ s }}</button></div>
  <div class="quota"><template v-if="auth.isAuthenticated"><span>剩余每日生成额度</span><strong>{{ research.quota === null ? '暂无数据' : `${research.quota} 次` }}</strong><small v-if="research.resetAt">重置时间 {{ formatTime(research.resetAt) }}</small><button class="text-button" @click="readQuota">更新额度</button></template><template v-else><button class="text-button" @click="login=true">登录查看生成额度</button><span class="muted">历史记录仅自己可见</span></template></div>
  <div id="search-feedback"><StateNotice v-if="message" :tone="failure ? 'error' : 'neutral'" :urgent="!!failure" :title="failure?.code === 'QUOTA_EXCEEDED' ? '今日生成额度已用完' : failure?.status === 429 ? '请求频繁，请稍后重试' : ''"><p>{{ message }}</p><p v-if="failure?.retryAfter != null">建议等待：{{ failure.retryAfter }} 秒</p></StateNotice></div>
  <div class="home-disclaimer"><p>从价格背景、财务表现、近期事件与潜在风险四个角度开始研究。</p><button class="text-button" @click="disclaimer=true">阅读首次使用声明</button><p class="muted">当前为演示环境时，样本不能用于投资判断。首次研究前需明确确认声明。</p></div>
  <EmailLoginDialog v-if="login" @close="cancelPending" @signed-in="signedIn" />
  <DisclaimerDialog v-if="disclaimer" :version="research.version" @close="cancelPending" @confirm="confirmed" />
</section></template>
