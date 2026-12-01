export async function request(path, options = {}) {
  const response = await fetch(path, options)
  let data
  try { data = await response.json() } catch {
    const error = new Error('服务响应异常，请稍后重试。')
    error.status = response.status
    throw error
  }
  if (!response.ok) {
    const detail = data.error || data.detail
    const error = new Error(detail?.message || (typeof detail === 'string' ? detail : '请求失败。'))
    error.status = response.status
    error.code = detail?.code || detail?.error_code
    error.retryable = detail?.retryable
    error.retryAfter = detail?.retry_after_seconds ?? response.headers.get('Retry-After')
    error.requestId = data.request_id
    throw error
  }
  return data
}
const post = (path, body, options = {}) => request('/api/v1/auth' + path, {
  ...options, method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
})
export const meApi = token => request('/api/v1/auth/me', { headers: { Authorization: `Bearer ${token}` } })
export const refreshApi = refresh_token => post('/refresh', { refresh_token })
export const verifyEmailCodeApi = (email, challenge_id, code, options) => post('/email/verify', { email, challenge_id, code }, options)
export const challengeEmail = (email, options) => post('/email/challenge', { email }, options)
export const googleLoginApi = (credential, options = {}) => request('/api/auth/google', {
  ...options, method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ credential }),
})
export const authHeaders = token => ({ 'Content-Type': 'application/json', Authorization: `Bearer ${token}` })
