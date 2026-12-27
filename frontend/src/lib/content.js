export const VERSION = '2026_11_v1'
export const FOOTER = '仅供研究与教育参考，不构成投资建议（Not Financial Advice）。AI 内容可能有误，市场数据可能延迟；投资可能损失本金。'
export const PRICE_ALERT_NOTICE = '价格预警反映历史价格变化，不代表公司被低估，也不构成交易建议。'
export const FIRST_USE = '本网站提供 AI 生成的证券研究信息，不提供针对你的个人财务状况的投资建议，也不执行交易。数据和分析可能延迟、缺失或出错，不能保证收益。请核对原始资料，独立决定是否交易；投资可能损失本金。'
export const DISCLAIMER = '本报告由 AI 生成，仅供一般研究与教育参考，不构成针对你的投资建议或买卖指令。数据可能延迟、缺失或出错，估算与分析不保证准确或未来表现。请核对原始资料并独立判断；投资可能损失本金。'
export const STAGES = {
  queued: '已加入队列，正在等待分析。', fetching: '正在获取行情、最新财报和近期新闻……',
  analyzing: '正在分析价格变化、财务表现和近期事件……', validating: '正在核对数据来源并整理报告……',
  completed: '分析完成。', partial: '报告已生成，部分数据暂不可用。', failed: '分析未完成，请稍后重试。',
}
export const STATUS_NAMES = { queued: '排队', fetching: '取数', analyzing: '分析', validating: '校验', completed: '完成', partial: '部分完成', failed: '失败' }
export const CHAPTERS = { price_context: '价格背景', fundamentals: '财务表现', catalysts: '近期事件', risks: '潜在风险' }
export const METRICS = { revenue: '收入', net_income: '净利润', cash: '现金', liabilities: '负债', operating_cash_flow: '经营现金流', profit_margin: '利润率', price_change: '价格变化' }
export const MODULES = { identity: '证券身份', quote: '报价', bars: '历史日线', fundamentals: '财务数据', news: '近期新闻' }
export const ERRORS = {
  TICKER_REQUIRED: '请输入美股代码，例如 AAPL 或 NVDA。',
  UNSUPPORTED_MARKET: '首版仅支持美国交易所挂牌股票，请输入美股代码。',
  INVALID_TICKER_FORMAT: '代码格式不正确。请输入 AAPL、NVDA 或 BRK.B 这类代码。',
  TICKER_NOT_FOUND: '未找到该股票代码，请检查拼写后重试。',
  UNSUPPORTED_SECURITY: '该证券暂不支持分析。首版仅支持活跃挂牌普通股。',
  IDENTITY_UNAVAILABLE: '股票代码校验服务暂时不可用，请稍后重试。',
}
export const errorText = error => ERRORS[error?.code] || error?.message || '请求失败，请稍后重试。'
export function validateTicker(input) {
  const ticker = input.trim().replace(/[a-z]/g, c => c.toUpperCase())
  let code = ''
  if (!ticker) code = 'TICKER_REQUIRED'
  else if (/^\d+$/.test(ticker) || /\.(HK|SS|SZ|SH)$/.test(ticker)) code = 'UNSUPPORTED_MARKET'
  else if (ticker.length > 8 || !/^[A-Z]{1,5}(?:[.-][A-Z]{1,2})?$/.test(ticker)) code = 'INVALID_TICKER_FORMAT'
  return { ticker, code }
}
export function formatTime(value) {
  if (!value) return '暂无数据'
  const date = new Date(value)
  if (!Number.isFinite(date.getTime())) return '暂无数据'
  return new Intl.DateTimeFormat('zh-CN', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZoneName: 'short' }).format(date)
}
export function formatValue(value, unit) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—'
  return new Intl.NumberFormat('en-US', unit === 'ratio' ? { style: 'percent', maximumFractionDigits: 2 } : { maximumFractionDigits: 2 }).format(value)
}
export function formatPeriod(period) {
  if (!period) return '暂无数据'
  return period.basis === 'instant' ? `截至 ${period.end} · instant` : `${period.start} 至 ${period.end} · ${period.basis}`
}
