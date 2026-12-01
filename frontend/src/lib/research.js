import { reactive } from 'vue'
import { request } from '../api.js'
export const research = reactive({ mode: 'loading', version: null, quota: null, resetAt: null })
export async function loadConfig() {
  try {
    const data = await request('/api/config')
    research.mode = data.mode; research.version = data.disclaimer_version
    return data
  } catch (error) { research.mode = 'unavailable'; research.version = null; throw error }
}
export function acceptQuota(data) {
  if (Number.isInteger(data?.quota_remaining) && data.quota_remaining >= 0) {
    research.quota = data.quota_remaining; research.resetAt = data.quota_reset_at || null
  }
}
export function clearQuota() { research.quota = null; research.resetAt = null }
