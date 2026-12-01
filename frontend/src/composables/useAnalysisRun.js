import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { request, authHeaders } from '../api.js'
import { STAGES } from '../lib/content.js'
import { acceptQuota } from '../lib/research.js'

const DONE = ['completed', 'partial', 'failed']
const LOST = '连接中断，后台分析仍在进行'

export function useAnalysisRun(route, auth) {
  const data = ref(null), error = ref(null), loading = ref(true), connection = ref(''), transport = ref('idle')
  let current
  const report = computed(() => data.value?.report || null)
  const loginTo = computed(() => ({ path: '/', query: { login: '1', returnTo: route.fullPath } }))
  const active = ctx => current === ctx && !ctx.controller.signal.aborted
  const done = () => data.value?.expired || DONE.includes(data.value?.status)
  function stop() { current?.controller.abort(); current?.stream?.abort() }
  function sleep(ctx, ms) {
    return new Promise(resolve => {
      const finish = () => { clearTimeout(timer); ctx.controller.signal.removeEventListener('abort', finish); resolve() }
      const timer = setTimeout(finish, ms)
      ctx.controller.signal.addEventListener('abort', finish, { once: true })
      if (!active(ctx)) finish()
    })
  }
  async function read(ctx) {
    if (!active(ctx)) return
    if (ctx.reading) return ctx.reading
    ctx.reading = (async () => {
      const controller = new AbortController(), abort = () => controller.abort()
      ctx.controller.signal.addEventListener('abort', abort, { once: true })
      const timeout = setTimeout(abort, 15000)
      try {
        const value = await request(`/api/analysis/runs/${encodeURIComponent(ctx.id)}`, { headers: authHeaders(auth.token), signal: controller.signal })
        if (!active(ctx)) return
        data.value = value; acceptQuota(value); error.value = null; loading.value = false
        if (done()) { connection.value = ''; transport.value = 'idle' }
      } catch (cause) {
        if (!active(ctx)) return
        error.value = cause; loading.value = false
        if (cause.status === 401) auth.logout({ expired: true })
        if ([401, 403, 404, 410].includes(cause.status) || cause.code === 'REPORT_INVALID') {
          ctx.blocked = true
          data.value = null
          connection.value = ''
          transport.value = 'idle'
        }
        throw cause
      } finally {
        clearTimeout(timeout); ctx.controller.signal.removeEventListener('abort', abort); ctx.reading = null
      }
    })()
    return ctx.reading
  }
  async function stream(ctx) {
    const controller = new AbortController(); ctx.stream = controller
    const abort = () => controller.abort()
    ctx.controller.signal.addEventListener('abort', abort, { once: true })
    let reader, watchdog, lastChunk = Date.now()
    try {
      const response = await fetch(`/api/analysis/runs/${encodeURIComponent(ctx.id)}/events?after_event_id=${encodeURIComponent(ctx.lastId)}`, {
        headers: authHeaders(auth.token), signal: controller.signal,
      })
      if (!response.ok || !response.body) {
        if ([401, 403, 404, 410].includes(response.status)) await read(ctx)
        throw new Error('连接失败')
      }
      if (!active(ctx)) return
      transport.value = 'sse'; connection.value = ''
      reader = response.body.getReader()
      const decoder = new TextDecoder(); let buffer = ''
      watchdog = setInterval(() => { if (Date.now() - lastChunk > 35000) controller.abort() }, 5000)
      while (active(ctx) && !done() && !ctx.blocked) {
        const chunk = await reader.read()
        if (chunk.done) break
        lastChunk = Date.now(); buffer += decoder.decode(chunk.value, { stream: true })
        let boundary
        while ((boundary = buffer.search(/\r?\n\r?\n/)) >= 0) {
          const frame = buffer.slice(0, boundary)
          buffer = buffer.slice(boundary + (buffer[boundary] === '\r' ? 4 : 2))
          const lines = frame.split(/\r?\n/)
          // Heartbeats are comments, not invented named events.
          if (!lines.some(line => line.startsWith('event:'))) continue
          const raw = lines.filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart()).join('\n')
          let payload
          try { payload = JSON.parse(raw) } catch { throw new Error('事件格式异常') }
          if (payload.stage in STAGES && data.value && !DONE.includes(payload.stage)) data.value = { ...data.value, status: payload.stage }
          await read(ctx)
          if (!active(ctx)) return
          const id = lines.find(line => line.startsWith('id:'))?.slice(3).trim()
          if (id) ctx.lastId = id
          connection.value = ''
          if (done() || ctx.blocked) return
        }
      }
    } finally {
      clearInterval(watchdog); controller.abort()
      await reader?.cancel().catch(() => {})
      ctx.controller.signal.removeEventListener('abort', abort)
    }
  }
  async function run(ctx) {
    try { await read(ctx) } catch { /* Initial errors get a retry action or polling recovery. */ }
    if (!active(ctx) || done() || ctx.blocked || !data.value) return
    // One initial connection, then exactly three reconnect attempts.
    for (const delay of [0, 1000, 2000, 5000]) {
      if (delay) { connection.value = LOST; transport.value = 'reconnecting'; await sleep(ctx, delay) }
      if (!active(ctx) || done() || ctx.blocked) return
      try { await stream(ctx) } catch { /* Preserve the durable run and existing content. */ }
      if (!active(ctx) || done() || ctx.blocked) return
    }
    connection.value = LOST; transport.value = 'polling'
    while (active(ctx) && !done() && !ctx.blocked) {
      await sleep(ctx, 5000)
      if (!active(ctx)) return
      try { await read(ctx) } catch { /* Keep available evidence visible while offline. */ }
    }
  }
  function reload() {
    stop(); data.value = null; error.value = null; loading.value = true; connection.value = ''; transport.value = 'idle'
    current = { id: String(route.params.runId), controller: new AbortController(), lastId: '0-0', blocked: false }
    void run(current)
  }
  function offline() { if (data.value && !done()) { connection.value = LOST; current?.stream?.abort() } }
  function online() { if (current && !current.blocked && !done()) void read(current).catch(() => {}) }
  window.addEventListener('offline', offline); window.addEventListener('online', online)
  watch(() => route.params.runId, reload, { immediate: true })
  onBeforeUnmount(() => { stop(); window.removeEventListener('offline', offline); window.removeEventListener('online', online) })
  return { data, report, error, loading, connection, transport, loginTo, reload }
}
