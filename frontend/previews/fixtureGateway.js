// TEST/PREVIEW ONLY. These local shapes are NOT API field or endpoint proposals.
// Every financial number and preview count below is synthetic fixture data.
import { reactive, ref } from 'vue'
const STORE = 'ust-research:monitoring-fixture:v1'
const clone = value => JSON.parse(JSON.stringify(value))
const priceBasis = '模拟 adj_close · 供应商调整收盘序列；正式拆股/分红口径待后端核验'
const security = { id: 'fixture-security-aapl', ticker: 'AAPL', name: 'Apple Inc.（合成样例）', currency: 'USD' }
const nvda = { id: 'fixture-security-nvda', ticker: 'NVDA', name: 'NVIDIA Corporation（合成样例）', currency: 'USD' }
const baseWatch = {
  security, identityLabel: 'Fixture 模拟普通股确认', latestPrice: '78.1250', latestDate: '2026-12-24', priceBasis,
  evaluations: { rapid: { state: 'triggered', result: '-21.8750' }, drawdown: { state: 'triggered', result: '-37.5000' } },
  lastAlertDate: '2026-12-24', reason: '',
}
const rapid = {
  id: 'fixture-alert-rapid-aapl', security, rule: 'rapid', tradeDate: '2026-12-24', result: '-21.8750', threshold: 20,
  ruleVersion: 'fixture-price-v1', priceBasis, marketTime: '2026-12-24T18:00:00Z', fetchedAt: '2026-12-24T18:15:00Z',
  source: 'Fixture 合成样例，不是 Marketstack 或 SEC 响应', fixture: true,
  evidence: { baseDate: '2026-12-17', basePrice: '100.0000', latestDate: '2026-12-24', latestPrice: '78.1250', rangeStart: null },
  valuation: 'insufficient', valuationReason: '缺少可核对的五年估值历史，不能计算候选分位。',
  report: { generatedAt: '2026-12-22T22:00:00Z', analysisAsOf: '2026-12-22T21:00:00Z' },
}
const drawdown = { ...rapid, id: 'fixture-alert-drawdown-aapl', rule: 'drawdown', result: '-37.5000', threshold: 30,
  evidence: { ...rapid.evidence, rangeStart: '2026-10-01', baseDate: '2026-10-20', basePrice: '125.0000' },
  valuation: 'not_met', valuationReason: '合成样例未满足估值条件；不代表对公司的评价。',
}
const later = { ...rapid, id: 'fixture-alert-rapid-nvda', security: nvda, valuation: 'candidate', valuationReason: '合成样例满足候选条件，仍需核查财务期间、来源和原因。', report: null }
const failure = (message, extra = {}) => Object.assign(new Error(message), extra)
function wait(signal, ms) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new DOMException('Cancelled', 'AbortError'))
    const aborted = () => { clearTimeout(timer); reject(new DOMException('Cancelled', 'AbortError')) }
    const timer = setTimeout(() => { signal?.removeEventListener('abort', aborted); resolve() }, ms)
    signal?.addEventListener('abort', aborted, { once: true })
  })
}
export function createFixtureGateway(storage = localStorage) {
  const scenario = ref('normal'), revision = ref(0), session = reactive({ status: 'ready' })
  const validPreviews = new Map()
  let failedOnce = false, pageFailedOnce = false
  const initial = () => ({ watchlist: [clone(baseWatch)], rules: { rapid: 20, drawdown: 30, revision: 1, audit: [] } })
  function read() {
    try { const saved = storage.getItem(STORE); return saved ? JSON.parse(saved) : initial() }
    catch { throw failure('Fixture 预览存储不可用，未读取或保存任何正式数据。') }
  }
  function write(data) {
    try { storage.setItem(STORE, JSON.stringify(data)) }
    catch { throw failure('Fixture 预览保存失败，请检查此浏览器的存储权限。') }
  }
  async function guard(signal) {
    await wait(signal, scenario.value === 'loading' ? 60000 : 180)
    if (session.status !== 'ready') throw failure(session.status === 'disabled' ? 'User disabled' : 'Invalid or expired token', { status: session.status === 'disabled' ? 403 : 401 })
    if (scenario.value === 'failure' && !failedOnce) { failedOnce = true; throw failure('服务暂不可用，请稍后重试。', { code: 'LIMITER_UNAVAILABLE', status: 503 }) }
  }
  return {
    available: true, fixture: true, scenario, revision, session,
    setScenario(value) {
      failedOnce = false; pageFailedOnce = false; validPreviews.clear()
      session.status = value === 'expired' ? 'expired' : value === 'disabled' ? 'disabled' : value === 'signed-out' ? 'signed-out' : 'ready'
      scenario.value = value
    },
    signInFixture() { session.status = 'ready' },
    async resetFixture() { write(initial()); this.setScenario('normal'); revision.value++ },
    async listWatchlist(signal) {
      await guard(signal)
      if (scenario.value === 'empty') return []
      const items = read().watchlist
      if (['missing','stale','identity'].includes(scenario.value)) {
        const reason = scenario.value === 'missing' ? '缺少基准交易日价格；未评估，不能视为未触发。' : scenario.value === 'stale' ? '行情已过期；最后有效交易日仅供核对，暂停评估。' : '证券身份无法确认；暂停两条规则评估。'
        return items.map(item => ({ ...item, latestPrice: scenario.value === 'missing' ? null : item.latestPrice, reason, evaluations: { rapid: { state: 'unavailable', reason }, drawdown: { state: 'unavailable', reason } } }))
      }
      return items
    },
    async addWatchlist(ticker) {
      await guard()
      if (ticker === 'SPY') throw failure('', { code: 'UNSUPPORTED_SECURITY', status: 422 })
      if (ticker === 'IDEN') throw failure('', { code: 'IDENTITY_UNAVAILABLE', status: 503 })
      if (!['AAPL','NVDA'].includes(ticker)) throw failure('', { code: 'TICKER_NOT_FOUND', status: 404 })
      const data = read(), chosen = ticker === 'AAPL' ? security : nvda
      if (data.watchlist.some(item => item.security.id === chosen.id)) return { message: `${ticker} 已在观察列表中，无需重复添加。` }
      data.watchlist.push({ ...clone(baseWatch), security: clone(chosen), lastAlertDate: null, evaluations: { rapid: { state: 'clear', result: '-2.0000' }, drawdown: { state: 'unavailable', reason: '未满 60 个有效交易日。' } } })
      write(data); return { message: `已添加 ${ticker}（仅 Fixture 预览保存）。` }
    },
    async removeWatchlist(id) {
      await guard(); const data = read(); data.watchlist = data.watchlist.filter(item => item.security.id !== id); write(data)
      return { message: '已移除关注；预警与报告历史未删除。' }
    },
    async listAlerts(cursor, signal) {
      await guard(signal)
      if (scenario.value === 'pagination-failure' && cursor && !pageFailedOnce) { pageFailedOnce = true; throw failure('服务暂不可用，请稍后重试。', { status: 503 }) }
      if (scenario.value === 'empty') return { items: [], next: null, notice: '' }
      if (['missing','stale','identity'].includes(scenario.value)) return { items: [], next: null, notice: '存在未评估证券，请在观察列表核对缺失、过期或身份异常原因。' }
      return { items: clone(cursor ? [drawdown, later] : [rapid, drawdown]), next: cursor ? null : 'fixture-next-page', notice: '部分估值资料不足，价格预警仍独立展示。' }
    },
    async readRules(signal) { await guard(signal); return { ...read().rules, previewAvailable: scenario.value !== 'preview-unavailable' } },
    async previewRules(parameters) {
      await guard()
      if (scenario.value === 'preview-unavailable') throw failure('历史预览暂不可用，自定义规则未保存。')
      const token = crypto.randomUUID(); validPreviews.set(token, { ...parameters })
      // Literal synthetic counts; never a client-side financial calculation.
      return { token, start: '2021-12-27', end: '2026-12-24', counts: { rapid: parameters.rapid === 20 ? 14 : 7, drawdown: parameters.drawdown === 30 ? 9 : null }, notice: '合成预览，非真实五年回测。深度回撤计数缺失时不冒充 0。' }
    },
    async saveRules(parameters) {
      await guard(); const data = read(), approved = validPreviews.get(parameters.previewToken)
      if (!approved || approved.rapid !== parameters.rapid || approved.drawdown !== parameters.drawdown || scenario.value === 'preview-unavailable') throw failure('参数已改变，请重新预览后确认。')
      if (parameters.revision !== data.rules.revision) throw failure('规则已在其他窗口修改，请关闭并重新读取有效参数。')
      for (const value of [parameters.rapid, parameters.drawdown]) if (!Number.isFinite(value) || value < 10 || value > 50) throw failure('阈值必须在 10%–50% 之间。')
      data.rules = { rapid: parameters.rapid, drawdown: parameters.drawdown, revision: data.rules.revision + 1, audit: [...data.rules.audit, { id: crypto.randomUUID(), at: new Date().toISOString(), rapid: parameters.rapid, drawdown: parameters.drawdown }] }
      write(data); validPreviews.delete(parameters.previewToken)
    },
  }
}
