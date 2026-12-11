/* Test-only fault injection. Financial evidence is copied from the isolated
 * backend's Demo report, never bundled into src/ or invented by this runner. */
const { chromium } = require('playwright')
const { visualChecks, startProgressRecording } = require('./visual-stage36.cjs')
const assert = require('node:assert/strict')
const fs = require('node:fs/promises')
const path = require('node:path')
const { execFile } = require('node:child_process')
const { promisify } = require('node:util')
const exec = promisify(execFile)
const root = path.resolve(__dirname, '../..'), out = path.resolve(root, process.env.FRONTEND_ARTIFACT_DIR || 'artifacts/frontend-stage36')
const base = process.env.FRONTEND_BASE || 'http://127.0.0.1:4173'
const evidence = {
  scope: process.env.CHECK_VISUAL36 === '1' ? 'Frontend Stage 3.6 visual regression' : process.env.CHECK_TERMINAL === '1' ? 'Frontend Stage 3.5 terminal browser regression' : process.env.CHECK_MOTION === '1' ? 'Frontend P0 and P1 browser regression' : 'Frontend P0 browser regression',
  service_integration_requested: Boolean(process.env.INTEGRATION_BASE),
  real_financial_provider_calls: 0, checks: [], page_errors: [], status: 'running',
}
const clone = x => structuredClone(x)
const pause = ms => new Promise(r => setTimeout(r, ms))
let browser, fixture
async function text(page, value) { await page.getByText(value, { exact: true }).first().waitFor({ state: 'visible', timeout: 12000 }) }
async function test(name, fn) {
  try { await fn(); evidence.checks.push({ name, status: 'passed' }); console.log('PASS', name) }
  catch (error) { evidence.checks.push({ name, status: 'failed', error: error.message }); console.log('FAIL', name, error.message); throw error }
}
function watchErrors(page) { page.on('pageerror', e => evidence.page_errors.push(e.message)) }
async function integration() {
  const live = process.env.INTEGRATION_BASE
  if (!live) { fixture = JSON.parse(await fs.readFile(path.join(out, 'backend-demo-report.json'), 'utf8')); return }
  const dockerArgs = JSON.parse(process.env.TEST_COMPOSE_ARGS)
  const docker = async args => (await exec(process.env.DOCKER_BIN || 'docker', [...dockerArgs, ...args], { cwd: root, timeout: 60000, maxBuffer: 1024 * 1024 })).stdout
  await test('real backend email login, explicit consent, original task recovery and private history', async () => {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } }), page = await ctx.newPage(); watchErrors(page)
    let posts = 0; page.on('request', r => { if (r.method() === 'POST' && new URL(r.url()).pathname === '/api/analysis/runs') posts++ })
    await page.goto(live)
    await text(page, '看懂一只美股，从证据开始。')
    await page.screenshot({ path: path.join(out, 'home-desktop.png'), fullPage: true })
    await page.getByLabel('美股代码', { exact: true }).fill(' aapl ')
    await page.getByRole('button', { name: '开始研究', exact: true }).click()
    await page.getByRole('dialog', { name: '邮箱登录', exact: true }).waitFor()
    const email = `frontend_${Date.now()}@example.org`
    await page.getByLabel('邮箱', { exact: true }).fill(email)
    await page.getByRole('button', { name: '获取验证码', exact: true }).click()
    await text(page, '验证码已请求，请检查邮箱。')
    const mail = JSON.parse(await docker(['exec','-T','api','cat','/tmp/frontend-private-outbox.json']))
    assert.equal(mail.email, email)
    await page.getByLabel('验证码', { exact: true }).fill(mail.code)
    await page.getByRole('button', { name: '验证并登录', exact: true }).click()
    await page.getByRole('dialog', { name: '首次使用声明', exact: true }).waitFor()
    assert.equal(posts, 0, 'No task before explicit consent')
    await page.getByRole('button', { name: '我已阅读并了解，继续研究', exact: true }).click()
    await page.waitForURL('**/analysis/*'); const runURL = page.url()
    await text(page, '正在获取行情、最新财报和近期新闻……')
    await page.reload(); assert.equal(page.url(), runURL)
    await text(page, '正在获取行情、最新财报和近期新闻……')
    await ctx.setOffline(true)
    await text(page, '连接中断，后台分析仍在进行')
    await docker(['restart','api','worker'])
    await ctx.setOffline(false)
    await page.getByRole('heading', { name: '演示报告：固定样本用于验证研究流程', exact: true }).waitFor({ timeout: 110000 })
    assert.equal(posts, 1, 'Refresh/network recovery must not create another task')
    const token = await page.evaluate(() => localStorage.getItem('ta_token'))
    const state = await (await ctx.request.get(runURL.replace('/analysis/', '/api/analysis/runs/'), { headers: { Authorization: `Bearer ${token}` } })).json()
    assert.equal(state.status, 'completed'); assert.equal(state.is_demo, true)
    fixture = state.report
    await fs.writeFile(path.join(out, 'backend-demo-report.json'), JSON.stringify(fixture, null, 2))
    await page.screenshot({ path: path.join(out, 'report-desktop.png'), fullPage: true })
    await page.getByRole('link', { name: '历史', exact: true }).click()
    await page.locator('.history-row').filter({ hasText: 'AAPL' }).first().waitFor()
    await text(page, '分析发起时间')
    await page.screenshot({ path: path.join(out, 'history-desktop.png'), fullPage: true })
    await page.locator('.history-row').first().click(); assert.equal(page.url(), runURL)
    await page.getByRole('heading', { name: fixture.summary.headline, exact: true }).waitFor()
    await page.goBack(); await page.getByRole('heading', { name: '研究历史' }).waitFor()
    await test('real Redis outage preserves reads, fails closed, then cache and new jobs recover', async () => {
      const authHeaders = { Authorization: `Bearer ${token}` }
      await docker(['stop','redis'])
      const post = ticker => ctx.request.post(live+'/api/analysis/runs', { headers:{...authHeaders,'Idempotency-Key':require('node:crypto').randomUUID()},data:{ticker,disclaimer_version:'2026_11_v1'} })
      try {
        const blocked = await post('NVDA');assert.equal(blocked.status(),503);assert.equal((await blocked.json()).error.code,'LIMITER_UNAVAILABLE')
        assert.equal((await ctx.request.get(live+'/api/history',{headers:authHeaders})).status(),200)
        assert.equal((await ctx.request.get(runURL.replace('/analysis/','/api/analysis/runs/'),{headers:authHeaders})).status(),200)
      } finally { await docker(['start','redis']) }
      await pause(1500)
      // Delete only research keys in this disposable Redis database.
      const redisKeys=(await docker(['exec','-T','redis','redis-cli','-n','15','--scan','--pattern','us:*'])).trim().split('\n').filter(Boolean)
      if(redisKeys.length)await docker(['exec','-T','redis','redis-cli','-n','15','DEL',...redisKeys])
      const cached=await post('AAPL');assert.equal(cached.status(),200);assert.equal((await cached.json()).cache_hit,true)
      const created=await post('NVDA');assert.equal(created.status(),202);const newRun=(await created.json()).run_id
      let recording
      try {
        if (process.env.CHECK_VISUAL36 === '1') recording = await startProgressRecording({ browser, live, runId: newRun, token, out })
        await page.goto(live+'/analysis/'+newRun);await page.getByRole('heading',{name:fixture.summary.headline,exact:true}).waitFor({timeout:25000})
        if (recording) await test('Stage 3.6 actual backend progress recording and terminal animation stop', () => recording.finish())
      } finally { await recording?.abort() }
    })
    await ctx.close()
  })
}
async function world(options = {}) {
  const ctx = await browser.newContext({ viewport: { width: options.width || 1440, height: 1000 } })
  const page = await ctx.newPage(); watchErrors(page)
  if (options.clock) { await page.clock.install(); await page.clock.pauseAt(new Date()) }
  const state = {
    posts: [], gets: [], events: [], googlePosts: [], historyGets: 0, configGets: 0,
    current: 'completed', error: null, historyError: false, moreError: false,
    cursor: null, history: [], version: '2026_11_v1', ...options,
  }
  if (options.auth !== false) await ctx.addInitScript(() => localStorage.setItem('ta_token', 'isolated-interception-only'))
  function run(id) {
    const status = state.current, report = clone(fixture)
    if (status === 'partial') { report.status = 'partial'; report.source_status.news = 'failed'; report.data_gaps = [{ module: 'news', reason_code: 'PROVIDER_TIMEOUT' }] }
    if (state.noBars) { report.price_bars = []; report.source_status.bars = 'missing'; report.status = 'partial'; report.data_gaps.push({ module: 'bars', reason_code: 'NO_BARS' }) }
    if (state.noMetrics) report.metrics = []
    if (state.nullDerived) for (const m of report.metrics) if (['profit_margin','price_change'].includes(m.metric_id)) Object.assign(m, { value:null, period:null, as_of:null, source_id:null, status:'missing' })
    if (state.markdown) report.sections.risks.markdown = state.markdown
    return { run_id:id, report_id:report.report_id, ticker:id === 'run-b' ? 'NVDA' : 'AAPL', company_name:id === 'run-b' ? 'NVIDIA Corporation' : fixture.security.name,
      status, cache_hit:!!state.cache, created_at:fixture.generated_at, expired:!!state.expired, is_demo:true,
      quota_remaining:state.quota ?? 2, quota_reset_at:'2099-01-01T00:00:00Z', module_status:report.source_status,
      error_code:status === 'failed' ? 'MODEL_TIMEOUT' : null,
      snapshot:{...report,quote:{...report.quote,session_label:'演示固定快照'}},
      report:['completed','partial'].includes(status) ? report : null }
  }
  state.run = run
  await ctx.route('**/api/**', async route => {
    const req = route.request(), url = new URL(req.url()), p = url.pathname
    const fulfill = (data, status = 200) => route.fulfill({ status, contentType:'application/json', body:JSON.stringify(data) })
    if (p === '/api/config') { state.configGets++; return fulfill({mode:'demo',disclaimer_version:state.version,google_client_id:state.googleClientId || null}) }
    if (p.endsWith('/auth/me')) return fulfill({ username:'isolated test', is_admin:false })
    if (p.endsWith('/auth/email/challenge')) {
      state.emailPosts = (state.emailPosts || 0) + 1
      if (state.emailWait) return route.fulfill({status:429,contentType:'application/json',headers:{'Retry-After':String(state.emailWait)},body:JSON.stringify({detail:{error_code:'AUTH_RATE_LIMITED',message:'验证码发送过于频繁，请稍后重试。'}})})
      return fulfill({challenge_id:'private-test-challenge',retry_after:60},202)
    }
    if (p.endsWith('/auth/email/verify')) return fulfill({access_token:'isolated-interception-only',refresh_token:'isolated-refresh'})
    if (p === '/api/auth/google') {
      state.googlePosts.push(req.postDataJSON())
      if (state.googleGate) await state.googleGate
      if (state.googleFull) return fulfill({detail:{error_code:'INVITE_LIMIT_REACHED',message:'内测名额已满（上限 50 人），如需开通请联系管理员'}},403)
      return fulfill({access_token:'isolated-google-only',refresh_token:'isolated-google-refresh'})
    }
    if (p === '/api/history') {
      state.historyGets++
      if (state.historyError || (url.searchParams.has('cursor') && state.moreError)) return fulfill({error:{code:'TEMPORARY',message:'temporary'}},503)
      return fulfill({items:url.searchParams.has('cursor') ? state.moreItems || [] : state.history,next_cursor:url.searchParams.has('cursor') ? null : state.cursor})
    }
    if (p === '/api/analysis/runs' && req.method() === 'POST') {
      state.posts.push({body:req.postDataJSON(),key:req.headers()['idempotency-key']})
      if (state.postDelay) await state.postDelay()
      if (state.postError) {
        const e = state.postError
        if (state.errorOnce) state.postError = null
        return fulfill({error:{code:e.code,message:e.message || 'server message',retryable:e.retryable,retry_after_seconds:e.wait}},e.status)
      }
      return fulfill(run(`run-${state.posts.length}`),202)
    }
    if (p.endsWith('/events')) {
      state.events.push(url.searchParams.get('after_event_id'))
      if (state.streamFirst && state.events.length === 1) return route.fulfill({contentType:'text/event-stream',body:'id: 42-0\nevent: fetching\ndata: {"stage":"fetching"}\n\n'})
      return route.abort('connectionfailed')
    }
    if (p.startsWith('/api/analysis/runs/')) {
      state.gets.push(p)
      if (state.delayRead) await state.delayRead(p)
      if (state.error) return fulfill({error:{code:state.error.code || 'NOT_FOUND',message:state.error.message || 'private backend detail'}},state.error.status)
      return fulfill(run(p.split('/').pop()))
    }
    return fulfill({error:{code:'TEST_UNEXPECTED',message:p}},500)
  })
  return {ctx,page,state}
}
async function consent(page) { await page.getByRole('button',{name:'我已阅读并了解，继续研究',exact:true}).click() }
async function submit(page,ticker='AAPL') { await page.getByLabel('美股代码',{exact:true}).fill(ticker); await page.getByRole('button',{name:'开始研究',exact:true}).click() }
async function allStates() {
  await test('Email resend is disabled for 60 seconds and automatically re-enables', async()=>{
    const {ctx,page,state}=await world({auth:false,clock:true});await page.goto(base+'/?login=1')
    await page.getByLabel('邮箱',{exact:true}).fill('test@example.org')
    await page.getByRole('button',{name:'获取验证码',exact:true}).click()
    await text(page,'验证码已请求，请检查邮箱。')
    assert.equal(state.emailPosts,1)
    assert.equal(await page.locator('.code-button').isEnabled(),false)
    await page.clock.fastForward(59000)
    assert.equal(await page.locator('.code-button').isEnabled(),false)
    await page.clock.fastForward(1250)
    assert.equal(await page.getByRole('button',{name:'获取验证码',exact:true}).isEnabled(),true)
    assert.equal(state.emailPosts,1);await ctx.close()
  })
  await test('Email cooldown survives dialog reopen and reload without storing recipient or OTP',async()=>{
    const {ctx,page,state}=await world({auth:false});await page.goto(base+'/?login=1')
    await page.getByLabel('邮箱',{exact:true}).fill('test@example.org')
    await page.getByRole('button',{name:'获取验证码',exact:true}).click();await text(page,'验证码已请求，请检查邮箱。')
    await page.keyboard.press('Escape');await page.goto(base+'/?login=1')
    assert.equal(await page.locator('.code-button').isEnabled(),false)
    await page.reload();await page.locator('.code-button').waitFor()
    assert.equal(await page.locator('.code-button').isEnabled(),false)
    const value=await page.evaluate(()=>localStorage.getItem('ta_email_send_after'))
    assert.match(value,/^[0-9]+$/);assert.equal(state.emailPosts,1);await ctx.close()
  })
  await test('Email hourly Retry-After is honored beyond the 60 second resend interval',async()=>{
    const {ctx,page,state}=await world({auth:false,clock:true,emailWait:3600});await page.goto(base+'/?login=1')
    await page.getByLabel('邮箱',{exact:true}).fill('test@example.org')
    await page.getByRole('button',{name:'获取验证码',exact:true}).click()
    await text(page,'验证码发送过于频繁，请稍后重试。')
    await page.clock.fastForward(61000)
    assert.equal(await page.locator('.code-button').isEnabled(),false)
    assert.match(await page.locator('.code-button').innerText(),/35[0-9]{2} 秒后重新获取/)
    assert.equal(state.emailPosts,1);await ctx.close()
  })

  await test('search validation, ASCII normalization, unsupported market and preserved aliases',async()=>{
    const {ctx,page,state}=await world();await page.goto(base)
    for (const [input,msg] of [['','请输入美股代码，例如 AAPL 或 NVDA。'],['ß','代码格式不正确。请输入 AAPL、NVDA 或 BRK.B 这类代码。'],['0700.HK','首版仅支持美国交易所挂牌股票，请输入美股代码。']]) { await submit(page,input);await text(page,msg) }
    assert.equal(state.posts.length,0)
    await submit(page,' brk-b ');await page.getByRole('dialog',{name:'首次使用声明'}).waitFor();await consent(page)
    await page.waitForURL('**/analysis/*');assert.equal(state.posts[0].body.ticker,'BRK-B')
    await page.goto(base);await submit(page,'brk.b');await consent(page);await page.waitForURL('**/analysis/*');assert.equal(state.posts[1].body.ticker,'BRK.B');assert.notEqual(state.posts[0].key,state.posts[1].key)
    await ctx.close()
  })
  await test('oversize paste is rejected instead of silently truncated; login dialog reopens after dismissal',async()=>{
    const {ctx,page,state}=await world({auth:false});await page.goto(base)
    await page.getByRole('link',{name:'邮箱登录',exact:true}).click();await page.getByRole('dialog',{name:'邮箱登录'}).waitFor();await page.keyboard.press('Escape')
    await page.getByRole('link',{name:'邮箱登录',exact:true}).click();await page.getByRole('dialog',{name:'邮箱登录'}).waitFor();await page.keyboard.press('Escape')
    await page.getByLabel('美股代码',{exact:true}).evaluate(input=>{const clipboardData=new DataTransfer();clipboardData.setData('text','ABCDE.ABC');input.dispatchEvent(new ClipboardEvent('paste',{clipboardData,bubbles:true,cancelable:true}))})
    await text(page,'代码格式不正确。请输入 AAPL、NVDA 或 BRK.B 这类代码。');assert.equal(await page.getByLabel('美股代码',{exact:true}).inputValue(),'ABCDE.ABC');assert.equal(state.posts.length,0);await ctx.close()
  })
  await test('busy create prevents duplicate submissions',async()=>{
    let release;const gate=new Promise(r=>release=r);const {ctx,page,state}=await world({postDelay:()=>gate});await page.goto(base);await submit(page);await consent(page);await pause(100)
    assert.equal(state.posts.length,1);assert.equal(await page.getByRole('button',{name:'正在校验…',exact:false}).isDisabled(),true)
    release();await page.waitForURL('**/analysis/*');assert.equal(state.posts.length,1);await ctx.close()
  })
  await test('exact business errors, unknown 503 preserved, idempotent transmission and ticker change',async()=>{
    const {ctx,page,state}=await world({postError:{status:404,code:'TICKER_NOT_FOUND'}});await page.goto(base);await submit(page);await consent(page)
    await text(page,'未找到该股票代码，请检查拼写后重试。');const key=state.posts[0].key
    await page.getByRole('button',{name:'开始研究',exact:true}).click();await pause(100);assert.equal(state.posts[1].key,key)
    state.postError={status:503,code:'IDENTITY_UNAVAILABLE'};await submit(page,'NVDA');await text(page,'股票代码校验服务暂时不可用，请稍后重试。');assert.notEqual(state.posts[2].key,key)
    state.postError={status:503,code:'OTHER',message:'数据源暂不可用。'};await page.getByRole('button',{name:'开始研究',exact:true}).click();await text(page,'数据源暂不可用。')
    await ctx.close()
  })
  await test('409 disclaimer interception requires a second explicit consent then resumes original request',async()=>{
    const {ctx,page,state}=await world({postError:{status:409,code:'DISCLAIMER_REQUIRED'},errorOnce:true});await page.goto(base);await submit(page);await consent(page)
    await page.getByRole('dialog',{name:'首次使用声明'}).waitFor();assert.equal(state.posts.length,1);await consent(page)
    await page.waitForURL('**/analysis/*');assert.equal(state.posts.length,2);assert.equal(state.posts[0].key,state.posts[1].key);assert.equal(state.posts[1].body.ticker,'AAPL');assert.ok(state.configGets>=2)
    await ctx.close()
  })
  await test('unknown quota stays unknown and UTC reset uses backend timestamp',async()=>{
    const {ctx,page,state}=await world();await page.goto(base);assert.match(await page.locator('.quota').innerText(),/暂无数据/)
    state.history=[state.run('run-a')];await page.getByRole('button',{name:'更新额度',exact:true}).click();await text(page,'2 次');await ctx.close()
  })
  for(const status of ['queued','fetching','analyzing','validating','completed','partial','failed']) await test(`task state ${status} with icon/text and correct evidence visibility`,async()=>{
    const {ctx,page}=await world({current:status});await page.goto(base+'/analysis/run-a');await page.locator('.report-heading').waitFor()
    assert.ok(await page.locator('.report-heading .status-badge').innerText())
    if(['queued','fetching','analyzing','validating'].includes(status)){await page.locator('.progress-panel').waitFor();assert.equal(await page.locator('.summary-card').count(),0);assert.doesNotMatch(await page.locator('.progress-panel').innerText(),/\d+%/)}
    else if(status==='failed'){await page.getByRole('button',{name:'重试分析',exact:true}).waitFor();await text(page,'错误代码：MODEL_TIMEOUT')}
    else {await page.getByRole('heading',{name:fixture.summary.headline,exact:true}).waitFor();assert.equal(await page.locator('.chapter').count(),4)}
    if(status==='partial')await text(page,'近期新闻：PROVIDER_TIMEOUT · failed')
    await ctx.close()
  })
  await test('chart/metric metadata, null derived values, verified takeaways and exact compliance',async()=>{
    const {ctx,page}=await world({nullDerived:true,cache:true});await page.goto(base+'/analysis/run-a');await page.locator('.price-chart canvas').first().waitFor()
    await text(page,'拆股调整，不含分红总回报');assert.equal(await page.locator('.metric-card').count(),5)
    assert.match(await page.locator('[data-metric="cash"]').innerText(),/截至.*instant/)
    assert.match(await page.locator('[data-metric="profit_margin"]').innerText(),/—/)
    assert.match(await page.locator('[data-metric="price_change"]').innerText(),/—/)
    assert.equal(await page.locator('.takeaways>li').count(),fixture.summary.key_points.length)
    assert.equal((await page.locator('footer').innerText()).trim(),'仅供研究与教育参考，不构成投资建议（Not Financial Advice）。AI 内容可能有误，市场数据可能延迟；投资可能损失本金。')
    assert.equal((await page.locator('.report-disclaimer p').innerText()).trim(),fixture.disclaimer_text)
    await text(page,'已复用有效缓存，不占用新生成额度。');await ctx.close()
  })
  await test('missing bars and financial fields degrade locally without invented zeroes',async()=>{
    const {ctx,page}=await world({current:'partial',noBars:true,noMetrics:true});await page.goto(base+'/analysis/run-a')
    await text(page,'历史行情不足，已跳过价格趋势分析。');assert.equal(await page.locator('.price-chart').count(),0)
    assert.equal(await page.locator('.metric-value').allTextContents().then(a=>a.filter(v=>v==='—').length),5)
    assert.equal(await page.locator('.chapter').count(),4);await ctx.close()
  })
  await test('raw HTML disabled, malicious links rejected, safe external Markdown links retained',async()=>{
    const {ctx,page}=await world({markdown:'<img src=x onerror="window.__XSS=1"><script>window.__XSS=1</script>\n\n[安全](https://example.org/evidence) [恶意](javascript:alert(1)) [相对](/private)\n\n**正常强调**'})
    await page.goto(base+'/analysis/run-a');const md=page.locator('#chapter-risks .markdown');await md.waitFor()
    assert.equal(await md.locator('img,script,svg,iframe').count(),0);assert.equal(await md.locator('a').count(),1)
    const link=md.getByRole('link',{name:'安全'});assert.equal(await link.getAttribute('rel'),'noopener noreferrer');assert.equal(await link.getAttribute('target'),'_blank')
    assert.equal(await page.evaluate(()=>window.__XSS),undefined);await ctx.close()
  })
  await test('SSE replay cursor, exactly 1/2/5 second retries, 5 second polling and terminal stop',async()=>{
    const {ctx,page,state}=await world({current:'fetching',streamFirst:true,clock:true});await page.goto(base+'/analysis/run-a');await page.locator('.progress-panel').waitFor();await pause(150)
    assert.equal(state.events.length,1)
    for(const [time,count] of [[999,1],[1,2],[1999,2],[1,3],[4999,3],[1,4]]){await page.clock.runFor(time);await pause(100);assert.equal(state.events.length,count)}
    assert.deepEqual(state.events,['0-0','42-0','42-0','42-0']);await text(page,'连接中断，后台分析仍在进行')
    const before=state.gets.length;await page.clock.runFor(4999);await pause(50);assert.equal(state.gets.length,before)
    await page.clock.runFor(1);await pause(100);assert.equal(state.gets.length,before+1)
    state.current='completed';await page.clock.runFor(5000);await page.locator('.summary-card').waitFor();const stopped=state.gets.length;await page.clock.runFor(15000);await pause(100);assert.equal(state.gets.length,stopped)
    await ctx.close()
  })
  await test('transient update errors preserve acquired financial evidence',async()=>{
    const {ctx,page,state}=await world({current:'fetching',streamFirst:true,clock:true});await page.goto(base+'/analysis/run-a');await page.locator('.metric-card').first().waitFor();await pause(100)
    state.error={status:503,message:'状态服务暂不可用。'}
    for(const ms of [1000,2000,5000,5000]){await page.clock.runFor(ms);await pause(100)}
    await text(page,'状态更新暂不可用');assert.equal(await page.locator('.metric-card').count(),5);assert.equal(state.posts.length,0);await ctx.close()
  })
  await test('authorization revoked during recovery clears protected report content',async()=>{
    const {ctx,page,state}=await world({current:'fetching',streamFirst:true,clock:true});await page.goto(base+'/analysis/run-a');await page.locator('.metric-card').first().waitFor();await pause(100)
    state.error={status:403}
    for(const ms of [1000,2000,5000,5000]){await page.clock.runFor(ms);await pause(100)}
    await text(page,'记录不存在或无权访问');assert.equal(await page.locator('.metric-card').count(),0);const count=state.gets.length;await page.clock.runFor(10000);assert.equal(state.gets.length,count);await ctx.close()
  })
  await test('runId changes abort old task lifecycle, discard late reads and replace chart instance',async()=>{
    let release;const barrier=new Promise(r=>release=r)
    const {ctx,page,state}=await world({delayRead:async p=>{if(p.endsWith('run-a'))await barrier}})
    await page.goto(base+'/analysis/run-a');await page.locator('.skeleton').waitFor()
    await page.evaluate(()=>{history.pushState({},'', '/analysis/run-b');dispatchEvent(new PopStateEvent('popstate'))})
    await page.getByRole('heading',{name:'NVDA NVIDIA Corporation'}).waitFor();release();await pause(150)
    assert.match(await page.locator('.report-heading h1').innerText(),/^NVDA/);assert.equal(await page.locator('.price-chart').count(),1)
    const requests=state.gets.length;await page.goto(base+'/history');await pause(150);assert.equal(state.gets.length,requests)
    await ctx.close()
  })
  for(const status of [403,404,410,429])await test(`HTTP ${status} dedicated report state`,async()=>{
    const {ctx,page,state}=await world({error:{status,message:status===429?'请求频繁，请稍后重试。':undefined}});await page.goto(base+'/analysis/run-a')
    await text(page,[403,404].includes(status)?'记录不存在或无权访问':status===410?'记录已过期':'请求频繁，请稍后重试。');assert.equal(state.posts.length,0);await ctx.close()
  })
  await test('expired history content never automatically regenerates',async()=>{const {ctx,page,state}=await world({expired:true});await page.goto(base+'/analysis/run-a');await page.getByRole('status').filter({hasText:'历史信息仍可查看'}).waitFor();assert.equal(await page.locator('.summary-card').count(),0);assert.equal(state.posts.length,0);await ctx.close()})
  await test('429 rate limit and quota exhaustion remain distinct',async()=>{
    const {ctx,page,state}=await world({postError:{status:429,code:'RATE_LIMITED',message:'请稍后重试。',wait:30}});await page.goto(base);await submit(page);await consent(page);await text(page,'请求频繁，请稍后重试');await text(page,'建议等待：30 秒')
    state.postError={status:429,code:'QUOTA_EXCEEDED',message:'今日生成额度已用完，请明天再试。'};await page.getByRole('button',{name:'开始研究',exact:true}).click();await text(page,'今日生成额度已用完');await ctx.close()
  })
  await test('manual failed-task retry alone creates a new request and key',async()=>{
    const {ctx,page,state}=await world({current:'failed'});await page.goto(base);await submit(page);await consent(page);await page.getByRole('button',{name:'重试分析',exact:true}).waitFor();assert.equal(state.posts.length,1)
    await page.getByRole('button',{name:'重试分析',exact:true}).click();await page.getByRole('dialog',{name:'首次使用声明'}).waitFor();assert.equal(state.posts.length,1);await consent(page);await page.waitForURL('**/analysis/*');assert.equal(state.posts.length,2);assert.notEqual(state.posts[0].key,state.posts[1].key);await ctx.close()
  })
  await test('history empty state, pagination, expired marker and retry only reload the failed list page',async()=>{
    const {ctx,page,state}=await world();await page.goto(base+'/history');await text(page,'还没有分析记录，去分析。')
    state.history=[state.run('run-a')];state.history[0].expired=true;state.cursor='next-test-cursor';state.moreItems=[state.run('run-b')]
    await page.reload();await page.locator('.history-row').waitFor();assert.match(await page.locator('.history-row').innerText(),/记录已过期/)
    state.moreError=true;await page.getByRole('button',{name:'加载更多',exact:true}).click();await text(page,'加载失败，请重试。');assert.equal(await page.locator('.history-row').count(),1)
    state.moreError=false;await page.getByRole('button',{name:'重新读取列表',exact:true}).click();await page.waitForFunction(()=>document.querySelectorAll('.history-row').length===2);assert.equal(state.posts.length,0);assert.equal(await page.getByRole('button',{name:'加载更多',exact:true}).count(),0);await ctx.close()
  })
  await test('session expiration returns to homepage login and restores original run',async()=>{
    const {ctx,page,state}=await world({error:{status:401}});await page.goto(base+'/analysis/run-a');await page.getByRole('link',{name:'返回首页登录',exact:true}).click();await page.getByRole('dialog',{name:'邮箱登录'}).waitFor()
    state.error=null;await page.getByLabel('邮箱',{exact:true}).fill('test@example.org');await page.getByRole('button',{name:'获取验证码',exact:true}).click();await text(page,'验证码已请求，请检查邮箱。');await page.getByLabel('验证码',{exact:true}).fill('123456');await page.getByRole('button',{name:'验证并登录',exact:true}).click();await page.waitForURL('**/analysis/run-a');await page.locator('.summary-card').waitFor();assert.equal(state.posts.length,0);await ctx.close()
  })
  await test('390px single-column pages, accessible dialogs, focus restoration and no horizontal overflow',async()=>{
    const {ctx,page,state}=await world({width:390});await page.goto(base)
    await page.keyboard.press('/');assert.equal(await page.getByLabel('美股代码',{exact:true}).evaluate(e=>e===document.activeElement),true)
    await submit(page);await page.getByRole('dialog',{name:'首次使用声明'}).waitFor();assert.equal(await page.locator('dialog').evaluate(e=>e.contains(document.activeElement)),true)
    await page.keyboard.press('Escape');assert.equal(await page.locator('dialog').count(),0)
    await page.screenshot({path:path.join(out,'home-mobile.png'),fullPage:true})
    for(const target of ['/','/analysis/run-a','/history']){
      state.history=[state.run('run-a')];await page.goto(base+target);await page.locator('footer').waitFor();await pause(150)
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),target+' horizontal overflow')
      if(target.includes('analysis')){
        assert.equal(await page.locator('.quantitative-grid').evaluate(e=>getComputedStyle(e).gridTemplateColumns.split(' ').length),1)
        assert.equal(await page.locator('.metric-grid').evaluate(e=>getComputedStyle(e).gridTemplateColumns.split(' ').length),1)
        await page.screenshot({path:path.join(out,'report-mobile.png'),fullPage:true})
      }
      if(target==='/history')await page.screenshot({path:path.join(out,'history-mobile.png'),fullPage:true})
    }
    await ctx.close()
  })
}
async function googleChecks(){
  function fakeGoogle() {
    let callback
    window.google={accounts:{id:{initialize:options=>{callback=options.callback},renderButton:element=>{
      const button=document.createElement('button');button.type='button';button.textContent='使用 Google 账号一键登录'
      button.onclick=()=>callback({credential:'offline-ui-credential-only'});element.appendChild(button)
    },disableAutoSelect:()=>{}}}}
  }
  await test('Google unconfigured keeps email fallback and makes no GIS request',async()=>{
    const {ctx,page}=await world({auth:false});let requests=0
    await ctx.route('https://accounts.google.com/**',route=>{requests++;return route.abort()})
    await page.goto(base+'/?login=1');await page.getByRole('button',{name:'获取验证码',exact:true}).waitFor()
    assert.equal(await page.locator('.google-login').count(),0);assert.equal(requests,0);await ctx.close()
  })
  await test('Google configured login uses backend tokens and leaves email available',async()=>{
    const {ctx,page,state}=await world({auth:false,width:390,googleClientId:'offline-ui.apps.googleusercontent.com'})
    await ctx.addInitScript(fakeGoogle);await page.goto(base+'/?login=1')
    await page.getByRole('button',{name:'使用 Google 账号一键登录',exact:true}).waitFor()
    assert.ok(await page.getByLabel('邮箱',{exact:true}).isVisible())
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    await page.getByRole('button',{name:'使用 Google 账号一键登录',exact:true}).click()
    await page.getByRole('dialog',{name:'邮箱登录'}).waitFor({state:'hidden'})
    assert.equal(state.googlePosts.length,1);assert.deepEqual(state.googlePosts[0],{credential:'offline-ui-credential-only'})
    assert.equal(await page.evaluate(()=>localStorage.getItem('ta_token')),'isolated-google-only')
    assert.equal(state.posts.length,0,'Sign-in alone does not consent to or create research');await ctx.close()
  })
  await test('Google invite cap message is exact and SDK failure falls back to email',async()=>{
    const full=await world({auth:false,googleClientId:'offline-ui.apps.googleusercontent.com',googleFull:true})
    await full.ctx.addInitScript(fakeGoogle);await full.page.goto(base+'/?login=1')
    await full.page.getByRole('button',{name:'使用 Google 账号一键登录',exact:true}).click()
    await text(full.page,'内测名额已满（上限 50 人），如需开通请联系管理员')
    assert.equal(await full.page.evaluate(()=>localStorage.getItem('ta_token')),null)
    assert.ok(await full.page.getByRole('button',{name:'获取验证码',exact:true}).isEnabled());await full.ctx.close()
    const fallback=await world({auth:false,googleClientId:'offline-ui.apps.googleusercontent.com'})
    await fallback.ctx.route('https://accounts.google.com/**',route=>route.abort())
    await fallback.page.goto(base+'/?login=1');await text(fallback.page,'Google 登录暂不可用，请使用邮箱验证码。')
    await fallback.page.getByLabel('邮箱',{exact:true}).fill('fallback@example.org')
    await fallback.page.getByRole('button',{name:'获取验证码',exact:true}).click()
    await text(fallback.page,'验证码已请求，请检查邮箱。');await fallback.ctx.close()
  })
  await test('Closing login aborts late Google token response without accepting a session',async()=>{
    let release;const gate=new Promise(resolve=>release=resolve)
    const {ctx,page,state}=await world({auth:false,googleClientId:'offline-ui.apps.googleusercontent.com',googleGate:gate})
    await ctx.addInitScript(fakeGoogle);await page.goto(base+'/?login=1')
    const sent=page.waitForRequest('**/api/auth/google')
    await page.getByRole('button',{name:'使用 Google 账号一键登录',exact:true}).click()
    await sent
    await page.getByRole('button',{name:'关闭弹窗',exact:true}).click();release()
    await page.getByRole('dialog',{name:'邮箱登录'}).waitFor({state:'hidden'})
    await pause(100)
    assert.equal(await page.evaluate(()=>localStorage.getItem('ta_token')),null);await ctx.close()
  })
}
async function motionChecks(){
  await test('P1 motion is scoped to focused search and active analysis; report reading stays still',async()=>{
    const {ctx,page}=await world({current:'fetching'});await page.goto(base);await page.getByLabel('美股代码',{exact:true}).focus()
    assert.equal(await page.locator('.search-shell').evaluate(e=>getComputedStyle(e,'::before').animationName),'border-drift')
    await page.goto(base+'/analysis/run-a');await page.locator('.progress-panel').waitFor();assert.equal(await page.locator('.progress-panel').evaluate(e=>getComputedStyle(e,'::before').animationName),'border-drift');await ctx.close()
    const ready=await world();await ready.page.goto(base+'/analysis/run-a');await ready.page.locator('.chapter').first().waitFor();assert.equal(await ready.page.locator('.chapter').first().evaluate(e=>[e,...e.querySelectorAll('*')].every(n=>getComputedStyle(n).animationName==='none')),true);await ready.ctx.close()
  })
  await test('prefers-reduced-motion disables shimmer, stage pulses and micro transitions',async()=>{
    const {ctx,page}=await world({current:'fetching'});await page.emulateMedia({reducedMotion:'reduce'});await page.goto(base);await page.getByLabel('美股代码',{exact:true}).focus()
    assert.equal(await page.locator('.search-shell').evaluate(e=>getComputedStyle(e,'::before').animationName),'none')
    assert.equal(await page.getByRole('button',{name:'开始研究',exact:true}).evaluate(e=>getComputedStyle(e).transitionDuration),'0s')
    await page.goto(base+'/analysis/run-a');await page.locator('.progress-panel').waitFor();assert.equal(await page.locator('.progress-panel').evaluate(e=>getComputedStyle(e,'::before').animationName),'none');assert.equal(await page.locator('.stages [aria-current] span').evaluate(e=>getComputedStyle(e).animationName),'none');await ctx.close()
  })
}
async function terminalChecks(){
  await test('Stage 3.5 theme palette, tabular figures and text contrast',async()=>{
    const {ctx,page}=await world();await page.goto(base+'/analysis/run-a');await page.locator('.summary-card').waitFor()
    const theme=await page.evaluate(()=>{const s=getComputedStyle(document.documentElement);return Object.fromEntries(['--background','--surface','--surface-raised','--border','--text','--secondary','--muted','--positive','--negative','--accent','--warning','--link','--accent-ink'].map(k=>[k,s.getPropertyValue(k).trim().toUpperCase()]))})
    assert.equal(theme['--background'],'#0B0E11');assert.equal(theme['--surface'],'#181C23');assert.equal(theme['--accent'],'#2962FF');assert.equal(theme['--positive'],'#0ECB81');assert.equal(theme['--negative'],'#F6465D')
    const lum=h=>{const c=[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4);return c[0]*.2126+c[1]*.7152+c[2]*.0722}
    for(const [fg,bg] of [['--text','--surface'],['--secondary','--surface'],['--muted','--surface-raised'],['--link','--surface'],['--accent-ink','--accent'],['--positive','--surface'],['--negative','--surface'],['--warning','--surface']]){const values=[lum(theme[fg]),lum(theme[bg])].sort((a,b)=>a-b);assert.ok((values[1]+.05)/(values[0]+.05)>=4.5,fg+' contrast')}
    assert.equal(await page.locator('.quote-value,.metric-value,.derived-metrics strong,.report-metadata').evaluateAll(nodes=>nodes.every(n=>getComputedStyle(n).fontVariantNumeric.includes('tabular-nums'))),true)
    await ctx.close()
  })
  await test('Stage 3.5 quote anchor uses backend price_change and dashboard section order',async()=>{
    const {ctx,page}=await world();await page.goto(base+'/analysis/run-a');await page.locator('.summary-card').waitFor()
    const change=fixture.metrics.find(m=>m.metric_id==='price_change')
    const expected=new Intl.NumberFormat('en-US',{style:'percent',maximumFractionDigits:2}).format(change.value)
    assert.ok((await page.getByTestId('quote-change').innerText()).includes(expected))
    assert.equal(await page.locator('.chapter-grid').evaluate(e=>getComputedStyle(e).gridTemplateColumns.split(' ').length),2)
    assert.equal(await page.evaluate(()=>document.querySelector('.quantitative-grid').compareDocumentPosition(document.querySelector('.summary-card')) & Node.DOCUMENT_POSITION_FOLLOWING),4)
    await ctx.close()
    const missing=await world({nullDerived:true});await missing.page.goto(base+'/analysis/run-a');await missing.page.getByTestId('quote-change').waitFor();assert.equal((await missing.page.getByTestId('quote-change').innerText()).trim(),'—');await missing.ctx.close()
  })
  await test('Stage 3.5 crosshair OHLCV matches the original backend daily bar',async()=>{
    const {ctx,page}=await world();await page.goto(base+'/analysis/run-a');await page.locator('.price-chart canvas').first().waitFor()
    const chart=page.getByTestId('price-chart');await chart.scrollIntoViewIfNeeded();const box=await chart.boundingBox();let selected=false
    for(const x of [.05,.15,.25,.35,.45,.55,.65,.75,.85]){
      await page.mouse.move(box.x+box.width*x,box.y+box.height*.45);await pause(40)
      if((await page.locator('.chart-period strong').innerText())===fixture.price_bars[0].time && (await page.locator('.chart-period small').innerText()).includes('所选交易日')){selected=true;break}
    }
    assert.equal(selected,true,'Hover must select the actual first backend candle')
    for(const key of ['open','high','low','close','volume']){const shown=await page.locator(`[data-ohlcv="${key}"]`).innerText();assert.equal(Number(shown.replaceAll(',','')),fixture.price_bars[0][key])}
    await page.screenshot({path:path.join(out,'crosshair-desktop.png'),fullPage:true});await ctx.close()
  })
  await test('Stage 3.5 dark skeleton, deep glass dialog and reduced-motion states',async()=>{
    let release;const gate=new Promise(r=>release=r)
    const {ctx,page}=await world({width:390,delayRead:()=>gate});await page.goto(base+'/analysis/run-a');await page.locator('.skeleton-block').waitFor()
    assert.equal(await page.locator('.skeleton-block').evaluate(e=>getComputedStyle(e).animationName),'skeleton-breathe')
    await page.screenshot({path:path.join(out,'skeleton-mobile.png'),fullPage:true})
    await page.emulateMedia({reducedMotion:'reduce'});assert.equal(await page.locator('.skeleton-block').evaluate(e=>getComputedStyle(e).animationName),'none')
    release();await page.locator('.summary-card').waitFor();assert.equal(await page.locator('.chapter-grid').evaluate(e=>getComputedStyle(e).gridTemplateColumns.split(' ').length),1);await ctx.close()
    const login=await world({auth:false,width:390});await login.page.goto(base+'/?login=1');await login.page.getByRole('dialog',{name:'邮箱登录'}).waitFor();assert.ok(await login.page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await login.page.screenshot({path:path.join(out,'login-mobile.png'),fullPage:true});await login.ctx.close()
  })
}
;(async()=>{
  await fs.mkdir(out,{recursive:true})
  try{
    browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})})
    await integration();await allStates();await googleChecks();if(process.env.CHECK_MOTION==='1')await motionChecks();if(process.env.CHECK_TERMINAL==='1')await terminalChecks();if(process.env.CHECK_VISUAL36==='1')await visualChecks({world,test,out,pause,text,base});assert.deepEqual(evidence.page_errors,[]);evidence.status='passed'
  }catch(e){evidence.status='failed';evidence.error=e.stack;process.exitCode=1}
  finally{await browser?.close();evidence.passed=evidence.checks.filter(t=>t.status==='passed').length;evidence.failed=evidence.checks.filter(t=>t.status==='failed').length;evidence.completed_at=new Date().toISOString();await fs.writeFile(path.join(out,process.env.EVIDENCE_FILE || 'p0-browser.json'),JSON.stringify(evidence,null,2));console.log(JSON.stringify({status:evidence.status,passed:evidence.passed,failed:evidence.failed,error:evidence.error},null,2))}
})()
