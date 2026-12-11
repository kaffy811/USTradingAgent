<script setup>
import { ref, watch, onBeforeUnmount, onMounted, nextTick } from 'vue'
import BaseDialog from './BaseDialog.vue'
import StateNotice from './StateNotice.vue'
import { useAuthStore } from '../stores/auth.js'
import { challengeEmail, request } from '../api.js'
import { loadGoogleIdentity } from '../lib/google.js'
import { errorText } from '../lib/content.js'
import { useEmailCooldown } from '../lib/emailCooldown.js'
const emit = defineEmits(['close', 'signed-in'])
const auth = useAuthStore(), email = ref(''), code = ref(''), challenge = ref(''), busy = ref(false), message = ref(''), failed = ref(false), emailEl = ref(null)
const controller = new AbortController()
const { remaining, start: startCooldown } = useEmailCooldown()
const googleId = ref(''), googleEl = ref(null), googleLoading = ref(false), googleError = ref('')
async function googleSignIn(result) {
  if (busy.value || controller.signal.aborted) return
  busy.value = true; failed.value = false; message.value = ''
  try {
    await auth.loginGoogle(result.credential, { signal: controller.signal })
    if (!controller.signal.aborted) emit('signed-in')
  } catch (error) {
    if (!controller.signal.aborted) { failed.value = true; message.value = errorText(error) }
  } finally { busy.value = false }
}
onMounted(async () => {
  try {
    const config = await request('/api/config', { signal: controller.signal })
    if (controller.signal.aborted || !config.google_client_id) return
    googleId.value = config.google_client_id; googleLoading.value = true
    await nextTick()
    const gis = await loadGoogleIdentity()
    if (controller.signal.aborted) return
    gis.initialize({ client_id: googleId.value, callback: googleSignIn, auto_select: false })
    gis.renderButton(googleEl.value, { type: 'standard', theme: 'outline', size: 'large', text: 'signin_with', locale: 'zh_CN' })
  } catch {
    if (!controller.signal.aborted && googleId.value) googleError.value = 'Google 登录暂不可用，请使用邮箱验证码。'
  } finally { googleLoading.value = false }
})
watch(email, () => { challenge.value = ''; code.value = ''; message.value = '' })
async function sendCode() {
  if (busy.value || remaining.value || !emailEl.value.reportValidity()) return
  const requestedAt = Date.now()
  startCooldown(60, requestedAt)
  busy.value = true; failed.value = false; const address = email.value.trim()
  try {
    const data = await challengeEmail(address, { signal: controller.signal })
    startCooldown(data.retry_after || 60, requestedAt)
    if (email.value.trim() === address) { challenge.value = data.challenge_id; message.value = '验证码已请求，请检查邮箱。' }
  } catch (error) {
    if (error.retryAfter) startCooldown(error.retryAfter)
    if (!controller.signal.aborted) { failed.value = true; message.value = errorText(error) }
  }
  finally { busy.value = false }
}
async function signIn() {
  if (busy.value || !challenge.value) return
  busy.value = true; failed.value = false
  try { await auth.loginEmail(email.value.trim(), challenge.value, code.value, { signal: controller.signal }); emit('signed-in') }
  catch (error) { if (!controller.signal.aborted) { failed.value = true; message.value = errorText(error) } }
  finally { busy.value = false }
}
onBeforeUnmount(() => controller.abort())
</script>
<template><BaseDialog title="邮箱登录" @close="emit('close')"><section v-if="googleId" class="google-login" aria-label="Google 登录" :aria-busy="googleLoading || busy"><p>使用 Google 账号一键登录</p><div ref="googleEl" :class="{ 'google-busy': busy }" :aria-disabled="busy" aria-label="使用 Google 账号一键登录"></div><p v-if="googleLoading" class="muted login-status" role="status">正在加载 Google 登录…</p><StateNotice v-if="googleError" tone="neutral">{{ googleError }}</StateNotice></section><p class="muted">使用邮箱验证码登录，查看属于你的研究与历史记录。</p><form :aria-busy="busy" @submit.prevent="signIn"><label for="login-email">邮箱</label><input id="login-email" ref="emailEl" v-model="email" type="email" autocomplete="email" required :disabled="busy"><button class="secondary code-button" type="button" :disabled="busy || remaining > 0" @click="sendCode">{{ remaining > 0 ? `${remaining} 秒后重新获取` : '获取验证码' }}</button><label for="login-code">验证码</label><input id="login-code" v-model="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required :disabled="busy"><p v-if="busy" class="login-status" role="status">正在处理登录请求…</p><StateNotice v-if="message" :tone="failed ? 'error' : 'neutral'">{{ message }}</StateNotice><button class="full-width" :disabled="busy || !challenge">{{ busy ? '正在处理…' : '验证并登录' }}</button></form></BaseDialog></template>
<style scoped>
.google-login { margin-bottom: 1.25rem; padding-bottom: 1rem; border-bottom: 1px solid var(--border, #26364b); overflow: hidden; }
.google-busy { pointer-events: none; opacity: .65; }
</style>
