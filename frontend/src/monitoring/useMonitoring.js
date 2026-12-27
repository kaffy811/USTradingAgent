import { inject, ref, watch, onBeforeUnmount } from 'vue'
import { MONITORING_GATEWAY, unavailableGateway } from './presentation.js'
export const useMonitoringGateway = () => inject(MONITORING_GATEWAY, unavailableGateway)

// Ignore late reads across session/scenario changes. No polling or model calls.
export function useMonitoringRead(gateway, reader, initial) {
  const data = ref(initial()), loading = ref(false), error = ref(null)
  let controller, generation = 0
  async function refresh(preserve = false) {
    controller?.abort(); const current = ++generation
    if (preserve !== true) data.value = initial()
    error.value = null; loading.value = false
    if (!gateway.available || gateway.session?.status !== 'ready') return
    controller = new AbortController(); loading.value = true
    try {
      const value = await reader(controller.signal)
      if (current === generation) data.value = value
    } catch (failure) {
      if (current === generation && failure.name !== 'AbortError') error.value = failure
    } finally { if (current === generation) loading.value = false }
  }
  watch(() => [gateway.session?.status, gateway.scenario?.value, gateway.revision?.value], () => refresh(), { immediate: true })
  onBeforeUnmount(() => { ++generation; controller?.abort() })
  return { data, loading, error, refresh }
}
