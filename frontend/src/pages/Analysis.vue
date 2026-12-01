<script setup>
import {ref,onMounted,onBeforeUnmount,watch,computed,nextTick} from 'vue'
import {useRoute} from 'vue-router'
import {marked} from 'marked'
import DOMPurify from 'dompurify'
import {createChart} from 'lightweight-charts'
import {request,authHeaders} from '../api.js'
import {useAuthStore} from '../stores/auth.js'
const route=useRoute(),auth=useAuthStore(),data=ref(null),error=ref(''),chartEl=ref(null)
const connection=ref(''),lastId=ref('0-0');let controller,alive=true,chart,observer
const stages=['queued','fetching','analyzing','validating'];const labels={queued:'等待分析',fetching:'获取行情、财报和新闻',analyzing:'综合分析',validating:'核对来源',completed:'分析完成',partial:'部分数据暂不可用',failed:'分析未完成'}
const names={revenue:'收入',net_income:'净利润',cash:'现金',liabilities:'负债',operating_cash_flow:'经营现金流',profit_margin:'利润率',price_change:'价格变化'}
const sections={price_context:'价格背景',fundamentals:'财务表现',catalysts:'近期事件',risks:'风险'}
const report=computed(()=>data.value?.report)
const cards=computed(()=>report.value?.metrics||data.value?.snapshot?.metrics||[])
const html=text=>DOMPurify.sanitize(marked.parse(text||''),{FORBID_TAGS:['a','img','svg','math','script','style','iframe','form','input'],FORBID_ATTR:['style']})
const safeURL=url=>{try{const u=new URL(url);return ['https:','http:'].includes(u.protocol)?u.href:null}catch{return null}}
async function load(){data.value=await request(`/api/analysis/runs/${route.params.runId}`,{headers:authHeaders(auth.token)})}
async function renderChart(){
  await nextTick();const bars=report.value?.price_bars
  if(!chartEl.value||!bars?.length||chart)return
  chart=createChart(chartEl.value,{height:280,width:chartEl.value.clientWidth,layout:{background:{color:'#ffffff'},textColor:'#334155'}})
  chart.addCandlestickSeries().setData(bars);chart.timeScale().fitContent()
  observer=new ResizeObserver(()=>chart?.applyOptions({width:chartEl.value.clientWidth}));observer.observe(chartEl.value)
}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
function disconnected(){connection.value='连接中断，后台分析仍在进行';controller?.abort()}
async function reconnected(){if(alive)try{await load();error.value=''}catch(e){error.value=e.message}}
async function connect(){
  for(const delay of [0,1000,2000,5000]){
    if(!alive||['completed','partial','failed'].includes(data.value?.status))return
    if(delay)await wait(delay)
    try{
      controller=new AbortController()
      const res=await fetch(`/api/analysis/runs/${route.params.runId}/events?after_event_id=${encodeURIComponent(lastId.value)}`,{headers:authHeaders(auth.token),signal:controller.signal})
      if(!res.ok)throw new Error('连接失败')
      const reader=res.body.getReader(),decoder=new TextDecoder(),abort=controller;let buffer='',lastChunk=Date.now()
      // A transport can stay open silently after an offline/service transition.
      // Server heartbeats arrive every 15s; reconnect a silent stream after 35s.
      const watchdog=setInterval(()=>{if(Date.now()-lastChunk>35000)abort.abort()},5000)
      try{while(alive){const {done,value}=await reader.read();if(done)break;lastChunk=Date.now();buffer+=decoder.decode(value,{stream:true});let boundary
        while((boundary=buffer.indexOf('\n\n'))>=0){const frame=buffer.slice(0,boundary);buffer=buffer.slice(boundary+2)
          const id=frame.split('\n').find(l=>l.startsWith('id: '));if(id)lastId.value=id.slice(4)
          if(frame.includes('event: ')){await load();connection.value='';if(['completed','partial','failed'].includes(data.value.status)){await reader.cancel();return}}
        }
      }}finally{clearInterval(watchdog)}
    }catch(e){if(!alive)return}
  }
  connection.value='连接中断，后台分析仍在进行'
  while(alive&&!['completed','partial','failed'].includes(data.value?.status)){await wait(5000);if(alive)try{await load()}catch(e){error.value=e.message}}
}
onMounted(async()=>{window.addEventListener('offline',disconnected);window.addEventListener('online',reconnected);try{await load();await connect()}catch(e){error.value=e.message}})
watch(report,renderChart)
onBeforeUnmount(()=>{alive=false;window.removeEventListener('offline',disconnected);window.removeEventListener('online',reconnected);controller?.abort();observer?.disconnect();chart?.remove()})
</script>
<template><section>
  <p v-if="error" role="alert">{{error}} <RouterLink to="/">返回首页</RouterLink></p>
  <p v-else-if="!data" role="status">正在读取分析记录……</p>
  <template v-else><div class="row"><h1>{{data.ticker}} <small>{{data.company_name}}</small></h1><span class="badge">{{labels[data.status]}}</span></div>
    <aside class="warning">本报告由 AI 生成，仅供一般研究与教育参考，不构成针对你的投资建议或买卖指令。数据可能延迟、缺失或出错，估算与分析不保证准确或未来表现。请核对原始资料并独立判断；投资可能损失本金。<br><strong>Not Financial Advice</strong></aside>
    <p v-if="data.is_demo" class="demo">演示数据 · 以下数值均为固定模拟样本</p>
    <p v-if="data.expired">记录已过期。<RouterLink to="/">返回首页重新研究</RouterLink></p>
    <template v-else>
      <ol v-if="stages.includes(data.status)" class="stages"><li v-for="s in stages" :key="s" :aria-current="s===data.status?'step':undefined">{{s===data.status?'进行中：':''}}{{labels[s]}}</li></ol>
      <p role="status">{{connection}}</p><p v-if="data.cache_hit">已复用有效缓存，不占用新生成额度。</p>
      <p v-if="data.status==='failed'" role="alert">分析未完成：{{data.error_code}}。<RouterLink to="/">返回首页重试</RouterLink></p>
      <template v-if="report"><h2>{{report.summary.headline}}</h2><p>生成时间 {{report.generated_at}} UTC</p><p>分析截止 {{report.analysis_as_of}} UTC</p>
        <p v-if="report.quote">分钟收盘价 {{report.quote.price}} {{report.security.currency}} · 行情时间 {{report.quote.as_of}} · {{data.snapshot?.quote?.session_label}} · 授权延迟 {{report.quote.delay_seconds}} 秒</p>
        <ul v-if="report.data_gaps.length" class="warning"><li v-for="gap in report.data_gaps" :key="gap.module">{{gap.module}}：{{gap.reason_code}}</li></ul>
        <section v-if="report.price_bars.length"><div ref="chartEl"></div><p class="muted">拆股调整，不含分红总回报。</p></section>
        <p v-else>历史行情不足，已跳过价格趋势分析。</p>
      </template>
      <div class="cards"><article v-for="m in cards" :key="m.metric_id" class="panel"><h3>{{names[m.metric_id]||m.metric_id}}</h3><strong>{{m.value??'暂无数据'}} {{m.unit}}</strong><p>{{m.period?.start}} 至 {{m.period?.end}} {{m.period?.basis}}</p><p>披露时间 {{m.as_of||'未知'}}</p><p>来源 {{m.source_id||'缺失'}}</p></article></div>
      <template v-if="report"><article v-for="(title,key) in sections" :key="key" class="chapter"><h2>{{title}}</h2><div v-html="html(report.sections[key].markdown)"></div><p class="muted">证据 {{report.sections[key].evidence_ids.join('、')||'该模块未取得有效证据'}}</p></article>
        <h2>数据来源</h2><ul><li v-for="s in report.sources" :key="s.id"><a v-if="safeURL(s.url)" :href="safeURL(s.url)" target="_blank" rel="noopener noreferrer">{{s.provider}} · {{s.id}}</a><span v-else>{{s.provider}} · {{s.id}}</span> · {{s.as_of}}</li></ul>
      </template>
    </template>
  </template>
</section></template>
