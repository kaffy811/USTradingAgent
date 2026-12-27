// Internal presentation model only. This is not a public API contract.
export const MONITORING_GATEWAY = Symbol('monitoring-presentation-gateway')
export const unavailableGateway = Object.freeze({ available: false, fixture: false })
export const RULE_NAMES = { rapid: '急跌', drawdown: '深度回撤' }
export const EVALUATION_NAMES = { triggered: '已触发', clear: '未触发', unavailable: '未评估', disabled: '未启用' }
export const VALUATION_NAMES = { candidate: '错杀候选 · 待核查', not_met: '未满足估值条件', insufficient: '估值数据不足' }
export const priceText = value => value === null || value === undefined || value === '' ? '暂无数据' : String(value)
export const resultText = value => value === null || value === undefined || value === '' ? '暂无数据' : `${value}%`
export const researchTarget = ticker => ({ path: '/', query: { ticker } })
export function mergeAlertPages(previous, incoming) {
  const ids = new Set(), occurrences = new Set()
  return [...previous, ...incoming].filter(item => {
    const key = JSON.stringify([item.security.id, item.rule, item.tradeDate])
    if (ids.has(item.id) || occurrences.has(key)) return false
    ids.add(item.id); occurrences.add(key)
    return true
  })
}
export function validThreshold(value) {
  return value !== '' && Number.isFinite(Number(value)) && Number(value) >= 10 && Number(value) <= 50
}
