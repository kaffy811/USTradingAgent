/* Component fixture acceptance ONLY. Not a real monitoring API or public-site acceptance. */
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs/promises')
const path = require('node:path')
const root = path.resolve(__dirname,'../..')
const out = path.resolve(root,process.env.MONITORING_ARTIFACT_DIR || 'artifacts/monitoring-frontend')
const base = process.env.MONITORING_FIXTURE_BASE || 'http://127.0.0.1:4386/monitoring-preview.html'
const production = process.env.FRONTEND_BASE || 'http://127.0.0.1:4173'
const result = { scope:'Explicit synthetic component fixtures; existing research handoff uses intercepted API errors', monitoring_api_acceptance:'blocked: contract not confirmed', deployed:false, checks:[], page_errors:[], status:'running' }
let browser
const text = (page,value) => page.getByText(value,{exact:true}).first().waitFor({timeout:12000})
const test = async (name,fn) => { try { await fn();result.checks.push({name,status:'passed'});console.log('PASS monitoring',name) } catch(e) {result.checks.push({name,status:'failed',error:e.message});throw e} }
async function context(width=1440,record=false) {
  const ctx=await browser.newContext({viewport:{width,height:1000},...(record ? {recordVideo:{dir:path.join(out,'recording'),size:{width:1440,height:1000}}} : {})})
  const page=await ctx.newPage();page.on('pageerror',e=>result.page_errors.push(e.message))
  await ctx.route('**/*',route=>{const u=new URL(route.request().url());return [new URL(base).origin,new URL(production).origin].includes(u.origin)?route.continue():route.abort()})
  return {ctx,page}
}
async function open(page,target='watchlist') {await page.goto(base+'#/'+target);await page.getByRole('heading',{name:target==='watchlist'?'观察列表':'预警中心',exact:true}).waitFor()}
async function scenario(page,value) {await page.getByLabel('预览状态',{exact:true}).selectOption(value)}
async function screenshot(page,name) {
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),name+' overflow')
 // Native top-layer dialogs must be captured in their real viewport. A full-page
 // resize on a scrolled list can move a dialog and expose offscreen fixed links.
 const modal=await page.locator('dialog[open]').count()
 if(modal) assert.equal(await page.locator('dialog[open]').evaluate(e=>{const r=e.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight&&r.left>=0&&r.right<=innerWidth}),true,name+' dialog outside viewport')
 await page.screenshot({path:path.join(out,name+'.png'),fullPage:!modal})
}
;(async()=>{
 await fs.mkdir(out,{recursive:true})
 try {
  browser=await chromium.launch({headless:true})
  await test('1440/360/390 layouts, two rules and evidence with explicit fixture labels',async()=>{
   for(const width of [1440,360,390]) {
    const {ctx,page}=await context(width)
    try {
     let api=0;page.on('request',r=>{if(new URL(r.url()).pathname.startsWith('/api/'))api++})
     await open(page);await page.locator('.watchlist-card').waitFor()
     await text(page,'78.1250');assert.equal(await page.locator('.rule-state').count(),2)
     await screenshot(page,'watchlist-'+width)
     await page.getByRole('link',{name:'预警中心',exact:true}).click();await page.locator('.alert-card').first().waitFor()
     assert.equal(await page.locator('.alert-card').count(),2)
     await screenshot(page,'alerts-'+width)
     await page.getByRole('button',{name:'查看依据',exact:true}).first().click();await page.getByRole('dialog').waitFor()
     await text(page,'2026-12-17 / 100.0000 USD');await screenshot(page,'rapid-evidence-'+width)
     await page.getByRole('button',{name:'关闭弹窗',exact:true}).click()
     assert.equal(await page.getByRole('button',{name:'查看依据',exact:true}).first().evaluate(e=>e===document.activeElement),true)
     await page.getByRole('button',{name:'查看依据',exact:true}).nth(1).click();await text(page,'2026-10-01 至 2026-12-24')
     await screenshot(page,'drawdown-evidence-'+width)
     assert.equal(api,0,'No monitoring endpoint or supplier API invented')
    } finally {await ctx.close()}
   }
  })
  await test('fixture add, duplicate, reload persistence, remove cancel and confirm',async()=>{
   const {ctx,page}=await context(390)
   try {
    await open(page);await page.getByLabel('搜索并添加普通股',{exact:true}).fill(' nvda ')
    await page.getByRole('button',{name:'添加关注',exact:true}).click();await text(page,'已添加 NVDA（仅 Fixture 预览保存）。')
    await page.reload();await page.getByRole('article',{name:'NVDA 观察项',exact:true}).waitFor()
    await page.getByLabel('搜索并添加普通股',{exact:true}).fill('NVDA');await page.getByRole('button',{name:'添加关注',exact:true}).click()
    await text(page,'NVDA 已在观察列表中，无需重复添加。');assert.equal(await page.locator('.watchlist-card').count(),2)
    await page.getByRole('button',{name:'移除 NVDA',exact:true}).click();await page.getByRole('button',{name:'取消',exact:true}).click()
    assert.equal(await page.locator('.watchlist-card').count(),2)
    await page.getByRole('button',{name:'移除 NVDA',exact:true}).click();await page.getByRole('button',{name:'确认移除',exact:true}).click()
    await text(page,'已移除关注；预警与报告历史未删除。');await page.reload();await page.locator('.watchlist-card').waitFor()
    assert.equal(await page.locator('.watchlist-card').count(),1)
   } finally {await ctx.close()}
  })
  await test('loading, empty, missing, stale, identity, failure and retry states',async()=>{
   const {ctx,page}=await context(360)
   try {
    await open(page)
    for(const state of ['loading','empty','missing','stale','identity','failure']) {
     await scenario(page,state)
     if(state==='loading')await text(page,'正在读取保存的证券和评估状态……')
     else if(state==='empty')await text(page,'还没有关注的证券')
     else if(state==='failure')await text(page,'观察列表读取失败')
     else {await text(page,'未评估');assert.equal(await page.locator('.rule-state strong').allTextContents().then(v=>v.every(x=>x==='未评估')),true)}
     await screenshot(page,'watchlist-'+state+'-360')
    }
    await page.getByRole('button',{name:'重新读取',exact:true}).click();await page.locator('.watchlist-card').waitFor()
    for(const ticker of ['SPY','IDEN']) {await page.getByLabel('搜索并添加普通股',{exact:true}).fill(ticker);await page.getByRole('button',{name:'添加关注',exact:true}).click();await text(page,ticker==='SPY'?'该证券暂不支持分析。首版仅支持活跃挂牌普通股。':'股票代码校验服务暂时不可用，请稍后重试。')}
   } finally {await ctx.close()}
  })
  await test('alert pagination deduplicates same occurrence, keeps order and retries failed page',async()=>{
   const {ctx,page}=await context(390)
   try {
    await open(page,'alerts');await scenario(page,'pagination-failure');await page.locator('.alert-card').first().waitFor()
    await page.getByRole('button',{name:'加载更多',exact:true}).click();await text(page,'更多预警读取失败')
    assert.equal(await page.locator('.alert-card').count(),2)
    await page.getByRole('button',{name:'重试加载更多',exact:true}).click();await page.getByRole('article',{name:'NVDA 急跌预警',exact:true}).waitFor()
    assert.equal(await page.locator('.alert-card').count(),3)
    await page.getByRole('button',{name:'刷新预警',exact:true}).click();await page.locator('.alert-card').first().waitFor()
    assert.equal(await page.locator('.alert-card').count(),2)
    await scenario(page,'empty');await text(page,'暂无价格预警');await screenshot(page,'alerts-empty-390')
   } finally {await ctx.close()}
  })
  await test('threshold validation, preview invalidation, explicit save, audit and restore defaults',async()=>{
   const {ctx,page}=await context(390)
   try {
    await open(page);await page.getByRole('button',{name:'规则设置',exact:true}).click();await text(page,'当前有效：急跌 ≤ −20%（5 个交易日）；深度回撤 ≤ −30%（60 个交易日）。两条默认开启。')
    const rapid=page.getByLabel('急跌阈值（10%–50%）',{exact:true}),deep=page.getByLabel('深度回撤阈值（10%–50%）',{exact:true})
    await rapid.fill('9');assert.equal(await page.getByRole('button',{name:'预览过去五年',exact:true}).isEnabled(),false)
    await rapid.fill('25');await deep.fill('35');await page.getByRole('button',{name:'预览过去五年',exact:true}).click();await text(page,'深度回撤：数据不足，暂无次数')
    await screenshot(page,'rules-preview-390')
    await rapid.fill('26');assert.equal(await page.getByRole('button',{name:'确认并保存',exact:true}).count(),0)
    await rapid.fill('25');await page.getByRole('button',{name:'预览过去五年',exact:true}).click();await page.getByRole('button',{name:'确认并保存',exact:true}).click()
    await text(page,'规则已保存，当前有效参数已更新。');await text(page,'参数变更记录')
    await page.reload();await page.getByRole('button',{name:'规则设置',exact:true}).click();await text(page,'当前有效：急跌 ≤ −25%（5 个交易日）；深度回撤 ≤ −35%（60 个交易日）。两条默认开启。')
    await page.getByRole('button',{name:'恢复默认',exact:true}).click();assert.equal(await rapid.inputValue(),'20');assert.equal(await deep.inputValue(),'30')
    await page.getByRole('button',{name:'预览过去五年',exact:true}).click();await page.getByRole('button',{name:'确认并保存',exact:true}).click();await text(page,'规则已保存，当前有效参数已更新。')
    await page.getByRole('button',{name:'关闭弹窗',exact:true}).click();await scenario(page,'preview-unavailable');await page.getByRole('button',{name:'规则设置',exact:true}).click();await text(page,'历史预览暂不可用')
    assert.equal(await page.getByRole('button',{name:'预览过去五年',exact:true}).isEnabled(),false);assert.equal(await page.getByRole('button',{name:'确认并保存',exact:true}).count(),0)
    await screenshot(page,'rules-unavailable-390')
   } finally {await ctx.close()}
  })
  await test('fixture sign-in, session expiry and disabled account clear protected content',async()=>{
   const {ctx,page}=await context(390)
   try {
    await open(page);await scenario(page,'signed-out');await text(page,'请先登录');assert.equal(await page.locator('.watchlist-card').count(),0)
    await page.getByRole('button',{name:'模拟登录（Fixture）',exact:true}).click();await page.locator('.watchlist-card').waitFor()
    await scenario(page,'expired');await text(page,'登录已失效');assert.equal(await page.locator('.watchlist-card').count(),0);await screenshot(page,'expired-390')
    await scenario(page,'disabled');await text(page,'账号已停用');assert.equal(await page.locator('.watchlist-card').count(),0);assert.equal(await page.getByRole('button',{name:'模拟登录（Fixture）',exact:true}).count(),0);await screenshot(page,'disabled-390')
   } finally {await ctx.close()}
  })
  await test('reduced motion, hidden pause and dialog keyboard focus do not regress',async()=>{
   const {ctx,page}=await context(360)
   try {
    await page.emulateMedia({reducedMotion:'reduce'});await open(page);await page.locator('.watchlist-card').waitFor()
    assert.equal(await page.locator('.monitoring-page').evaluate(e=>e.getAnimations({subtree:true}).length),0)
    await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'))})
    await page.locator('.motion-paused').waitFor();await page.evaluate(()=>{delete document.hidden;document.dispatchEvent(new Event('visibilitychange'))})
    await page.getByRole('button',{name:'规则设置',exact:true}).click();await page.getByRole('dialog').waitFor()
    await page.getByLabel('急跌阈值（10%–50%）',{exact:true}).waitFor();await page.keyboard.press('Tab')
    assert.equal(await page.getByRole('dialog').evaluate(e=>e.contains(document.activeElement)),true,'Tab stays inside the loaded rule dialog')
    await page.keyboard.press('Escape');assert.equal(await page.getByRole('dialog').count(),0)
    assert.equal(await page.getByRole('button',{name:'规则设置',exact:true}).evaluate(e=>e===document.activeElement),true,'Escape restores focus to the rule settings trigger')
   } finally {await ctx.close()}
  })
  await test('production entries stay closed and fixture values are absent from production build',async()=>{
   const {ctx,page}=await context()
   try {
    const requests=[]
    await ctx.route('**/api/**',route=>{requests.push(new URL(route.request().url()).pathname);return route.fulfill({contentType:'application/json',body:JSON.stringify({mode:'demo',disclaimer_version:'2026_11_v1',google_client_id:null})})})
    for(const target of ['/watchlist','/alerts']) {await page.goto(production+target);await text(page,'监控能力尚未开放');assert.equal(await page.locator('.app-header a[href="/watchlist"],.app-header a[href="/alerts"]').count(),0)}
    assert.ok(requests.every(v=>v==='/api/config'))
    for(const name of await fs.readdir(path.join(root,'frontend/dist/assets'))) {const s=await fs.readFile(path.join(root,'frontend/dist/assets',name),'utf8');assert.ok(!s.includes('fixture-security-aapl')&&!s.includes('ust-research:monitoring-fixture:v1'))}
   } finally {await ctx.close()}
  })
  await test('recorded fixture flow and handoff to unchanged research quota/consent flow',async()=>{
   const {ctx,page}=await context(1440,true), video=page.video()
   try {
    const posts=[]
    await ctx.addInitScript(()=>localStorage.setItem('ta_token','isolated-monitoring-research-handoff'))
    await ctx.route('**/api/**',route=>{const p=new URL(route.request().url()).pathname;const send=(value,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(value)})
     if(p==='/api/config')return send({mode:'demo',disclaimer_version:'2026_11_v1',google_client_id:null})
     if(p==='/api/history')return send({items:[],next_cursor:null})
     if(p==='/api/analysis/runs'&&route.request().method()==='POST'){posts.push(route.request().postDataJSON());return send({error:{code:'QUOTA_EXCEEDED',message:'今日生成额度已用完，请明天再试。',retryable:false,retry_after_seconds:60}},429)}
     return route.abort()
    })
    await open(page);await scenario(page,'signed-out');await page.getByRole('button',{name:'模拟登录（Fixture）',exact:true}).click()
    await page.getByLabel('搜索并添加普通股',{exact:true}).fill('NVDA');await page.getByRole('button',{name:'添加关注',exact:true}).click();await text(page,'已添加 NVDA（仅 Fixture 预览保存）。')
    await page.reload();await page.getByRole('article',{name:'NVDA 观察项',exact:true}).waitFor()
    await page.getByRole('button',{name:'规则设置',exact:true}).click()
    await page.getByLabel('急跌阈值（10%–50%）',{exact:true}).fill('25')
    await page.getByLabel('深度回撤阈值（10%–50%）',{exact:true}).fill('35')
    await page.getByRole('button',{name:'预览过去五年',exact:true}).click();await text(page,'深度回撤：数据不足，暂无次数');await page.waitForTimeout(700)
    await page.getByRole('button',{name:'确认并保存',exact:true}).click();await text(page,'规则已保存，当前有效参数已更新。')
    await page.getByRole('button',{name:'恢复默认',exact:true}).click();await page.getByRole('button',{name:'预览过去五年',exact:true}).click()
    await page.getByRole('button',{name:'确认并保存',exact:true}).click();await text(page,'规则已保存，当前有效参数已更新。')
    await page.getByRole('button',{name:'关闭弹窗',exact:true}).click()
    await page.getByRole('link',{name:'预警中心',exact:true}).click();await page.getByRole('button',{name:'查看依据',exact:true}).first().click();await text(page,'2026-12-17 / 100.0000 USD');await page.waitForTimeout(700)
    await page.getByRole('button',{name:'关闭弹窗',exact:true}).click();await page.getByRole('button',{name:'查看依据',exact:true}).nth(1).click();await text(page,'2026-10-01 至 2026-12-24');await page.waitForTimeout(700)
    await page.getByRole('button',{name:'关闭弹窗',exact:true}).click();await page.getByRole('link',{name:'查看研究',exact:true}).first().click();await text(page,'继续研究 AAPL');assert.equal(posts.length,0)
    await page.getByRole('link',{name:'打开现有研究首页',exact:true}).click();await page.getByLabel('美股代码',{exact:true}).waitFor();assert.equal(await page.getByLabel('美股代码',{exact:true}).inputValue(),'AAPL');assert.equal(posts.length,0)
    await page.getByRole('button',{name:'开始研究',exact:true}).click();await page.getByRole('dialog',{name:'首次使用声明',exact:true}).waitFor();assert.equal(posts.length,0)
    await page.getByRole('button',{name:'我已阅读并了解，继续研究',exact:true}).click();await text(page,'今日生成额度已用完');assert.equal(posts.length,1);assert.equal(posts[0].ticker,'AAPL')
    await screenshot(page,'research-quota-handoff-1440');await page.waitForTimeout(1600)
   } finally {await ctx.close();await video.saveAs(path.join(out,'fixture-flow.webm'))}
  })
  assert.deepEqual(result.page_errors,[]);result.status='passed'
 } catch(error) {result.status='failed';result.error=error.message;result.stack=error.stack;process.exitCode=1}
 finally {await browser?.close();result.passed=result.checks.filter(x=>x.status==='passed').length;result.failed=result.checks.filter(x=>x.status==='failed').length;await fs.writeFile(path.join(out,'result.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result))}
})()
