<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import BaseDialog from './BaseDialog.vue'
import StateNotice from './StateNotice.vue'
import { useAuthStore } from '../stores/auth.js'
import { challengeEmail } from '../api.js'
import { errorText } from '../lib/content.js'
const emit = defineEmits(['close', 'signed-in'])
const auth = useAuthStore(), email = ref(''), code = ref(''), challenge = ref(''), busy = ref(false), message = ref(''), failed = ref(false), emailEl = ref(null)
const controller = new AbortController()
watch(email, () => { challenge.value = ''; code.value = ''; message.value = '' })
async function sendCode() {
  if (busy.value || !emailEl.value.reportValidity()) return
  busy.value = true; failed.value = false; const address = email.value.trim()
  try {
    const data = await challengeEmail(address, { signal: controller.signal })
    if (email.value.trim() === address) { challenge.value = data.challenge_id; message.value = '验证码已请求，请检查邮箱。' }
  } catch (error) { if (!controller.signal.aborted) { failed.value = true; message.value = errorText(error) } }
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
<template><BaseDialog title="邮箱登录" @close="emit('close')"><p class="muted">使用邮箱验证码登录，查看属于你的研究与历史记录。</p><form @submit.prevent="signIn"><label for="login-email">邮箱</label><input id="login-email" ref="emailEl" v-model="email" type="email" autocomplete="email" required :disabled="busy"><button class="secondary code-button" type="button" :disabled="busy" @click="sendCode">获取验证码</button><label for="login-code">验证码</label><input id="login-code" v-model="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required :disabled="busy"><StateNotice v-if="message" :tone="failed ? 'error' : 'neutral'">{{ message }}</StateNotice><button class="full-width" :disabled="busy || !challenge">{{ busy ? '正在处理…' : '验证并登录' }}</button></form></BaseDialog></template>
