<script setup>
import {ref} from 'vue'
import {useRouter} from 'vue-router'
import {useAuthStore} from '../stores/auth.js'
import {request,authHeaders,challengeEmail} from '../api.js'
const router=useRouter(),auth=useAuthStore()
const ticker=ref(''),busy=ref(false),message=ref(''),accepted=ref(false),login=ref(false)
const email=ref(''),code=ref(''),challenge=ref(''),authBusy=ref(false)
const key=ref(null),lastBody=ref('')
async function sendCode(){authBusy.value=true;try{challenge.value=(await challengeEmail(email.value)).challenge_id;message.value='验证码已请求，请检查邮箱。'}catch(e){message.value=e.message}finally{authBusy.value=false}}
async function signIn(){authBusy.value=true;try{await auth.loginEmail(email.value,challenge.value,code.value);login.value=false;message.value='登录成功。'}catch(e){message.value=e.message}finally{authBusy.value=false}}
async function analyze(){
  if(!auth.isAuthenticated){login.value=true;return}
  if(!accepted.value){message.value='请先阅读并确认声明。';return}
  const value=ticker.value.trim().replace(/[a-z]/g,c=>c.toUpperCase());ticker.value=value
  if(!value){message.value='请输入美股代码，例如 AAPL 或 NVDA。';return}
  const body=JSON.stringify({ticker:value,disclaimer_version:'2026_11_v1'})
  if(lastBody.value!==body||!key.value){key.value=crypto.randomUUID();lastBody.value=body}
  busy.value=true;message.value='正在校验股票代码……'
  try{const data=await request('/api/analysis/runs',{method:'POST',headers:{...authHeaders(auth.token),'Idempotency-Key':key.value},body});router.push(`/analysis/${data.run_id}`)}
  catch(e){message.value=e.message;if(e.status===401){auth.logout({expired:true});login.value=true}if(e.status===409&&e.code==='DISCLAIMER_REQUIRED')accepted.value=false}
  finally{busy.value=false}
}
</script>
<template><section class="hero"><p class="eyebrow">公开证据 · 固定研究框架</p><h1>从一只股票开始研究</h1><p>查看价格背景、财务表现、近期事件与风险，并核对每条数据的来源。</p>
  <form @submit.prevent="analyze" class="search"><label for="ticker">美股代码</label><div class="row"><input id="ticker" v-model="ticker" maxlength="128" placeholder="AAPL、NVDA 或 BRK.B" autocomplete="off"><button :disabled="busy">{{busy?'正在校验…':'开始研究'}}</button></div></form>
  <div class="row examples"><button v-for="s in ['AAPL','NVDA','BRK.B']" :key="s" @click="ticker=s">{{s}}</button></div>
  <details><summary>首次使用声明</summary><p>本网站提供 AI 生成的证券研究信息，不提供针对你的个人财务状况的投资建议，也不执行交易。数据和分析可能延迟、缺失或出错，不能保证收益。请核对原始资料，独立决定是否交易；投资可能损失本金。</p></details>
  <label class="consent"><input type="checkbox" v-model="accepted">我已阅读并了解，继续研究</label><p role="status">{{message}}</p>
  <div v-if="login" role="dialog" aria-modal="true" aria-label="邮箱登录" class="modal"><form @submit.prevent="signIn" class="panel"><h2>邮箱登录</h2><label for="email">邮箱</label><input id="email" v-model="email" type="email" required><button type="button" :disabled="authBusy" @click="sendCode">获取验证码</button><label for="code">验证码</label><input id="code" v-model="code" inputmode="numeric" pattern="[0-9]{6}" required><div class="row"><button :disabled="!challenge||authBusy">验证并登录</button><button type="button" @click="login=false">关闭</button></div></form></div>
</section></template>
