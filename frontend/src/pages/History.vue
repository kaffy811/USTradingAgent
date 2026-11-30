<script setup>
import {ref,onMounted} from 'vue'
import {request,authHeaders} from '../api.js'
import {useAuthStore} from '../stores/auth.js'
const auth=useAuthStore(),items=ref([]),next=ref(null),error=ref(''),busy=ref(false)
async function load(more=false){busy.value=true;error.value='';try{const page=await request('/api/history'+(more&&next.value?'?cursor='+encodeURIComponent(next.value):''),{headers:authHeaders(auth.token)});items.value=more?[...items.value,...page.items]:page.items;next.value=page.next_cursor}catch(e){error.value=e.message}finally{busy.value=false}}
onMounted(()=>load())
</script>
<template><section><h1>研究历史</h1><p>仅显示当前账号的分析记录，最多保留三十天。</p><p v-if="error" role="alert">{{error}} <button @click="load()">重新读取</button></p><p v-if="busy">正在加载……</p><p v-if="!busy&&!error&&!items.length">还没有分析记录，<RouterLink to="/">去分析</RouterLink>。</p><ul class="history"><li v-for="row in items" :key="row.run_id"><RouterLink :to="`/analysis/${row.run_id}`"><strong>{{row.ticker}}</strong> {{row.company_name}}</RouterLink><span>{{row.expired?'记录已过期':row.status}}</span><time>{{row.created_at}} UTC</time><span v-if="row.cache_hit">缓存复用</span></li></ul><button v-if="next" :disabled="busy" @click="load(true)">加载更多</button></section></template>
