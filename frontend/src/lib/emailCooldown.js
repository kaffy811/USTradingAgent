import { computed, ref, onMounted, onBeforeUnmount } from 'vue'

const KEY = 'ta_email_send_after'
// Store only a numeric deadline, never an address, challenge, code or token.
export function useEmailCooldown() {
  const now = ref(Date.now()), deadline = ref(0)
  let timer
  function read() {
    try {
      const value = Number(localStorage.getItem(KEY))
      deadline.value = Number.isFinite(value) && value > Date.now() && value <= Date.now() + 86400000 ? value : 0
    } catch { /* Storage may be disabled. Keep the in-memory deadline. */ }
    now.value = Date.now()
  }
  function start(seconds, base = Date.now()) {
    if (!Number.isFinite(Number(seconds)) || Number(seconds) <= 0) return
    deadline.value = Math.max(deadline.value, base + Math.min(Number(seconds), 86400) * 1000)
    now.value = Date.now()
    try { localStorage.setItem(KEY, String(deadline.value)) } catch { /* In-memory still works. */ }
  }
  read()
  onMounted(() => {
    timer = setInterval(() => { now.value = Date.now() }, 250)
    window.addEventListener('storage', read)
    window.addEventListener('focus', read)
    document.addEventListener('visibilitychange', read)
  })
  onBeforeUnmount(() => {
    clearInterval(timer)
    window.removeEventListener('storage', read)
    window.removeEventListener('focus', read)
    document.removeEventListener('visibilitychange', read)
  })
  return { remaining: computed(() => Math.max(0, Math.ceil((deadline.value - now.value) / 1000))), start }
}
