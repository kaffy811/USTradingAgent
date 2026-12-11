const assert = require('node:assert/strict')
const fs = require('node:fs/promises')
const path = require('node:path')

// A recording of a real isolated Demo job, never a synthetic progress sequence.
// A separate context keeps email addresses, verification codes and tokens off screen.
async function startProgressRecording({ browser, live, runId, token, out }) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 }, recordVideo: { dir: path.join(out, 'progress-recording'), size: { width: 1440, height: 1000 } } })
  const observed = [], errors = []
  try {
    await ctx.addInitScript(value => localStorage.setItem('ta_token', value), token)
    const page = await ctx.newPage(), video = page.video()
    page.on('pageerror', error => errors.push(error.message))
    page.on('response', async response => {
      if (new URL(response.url()).pathname !== `/api/analysis/runs/${runId}` || !response.ok()) return
      try {
        const { status } = await response.json()
        if (observed.at(-1)?.stage !== status) observed.push({ stage: status, at: new Date().toISOString() })
      } catch { /* A cancelled read is not evidence of a stage. */ }
    })
    await page.goto(live + '/analysis/' + encodeURIComponent(runId))
    await page.locator('.progress-panel').waitFor()
    await page.screenshot({ path: path.join(out, 'actual-progress-desktop.png'), fullPage: true })
    return {
      async finish() {
        try {
          // A second acceptance page can become foreground while this job runs.
          // Record a painted terminal view, not just a completed DOM in a hidden tab.
          await page.bringToFront()
          await page.locator('.summary-card').waitFor({ timeout: 25000 })
          await page.locator('.progress-panel').waitFor({ state: 'hidden' })
          await page.locator('.chapter-grid').waitFor()
          await page.waitForTimeout(350)
          assert.equal(await page.locator('.stages [aria-current]').count(), 0)
          assert.equal(await page.locator('.chapter-grid').evaluate(e => e.getAnimations().length), 0)
          await page.screenshot({ path: path.join(out, 'actual-terminal-desktop.png'), fullPage: true })
          await page.waitForTimeout(2000)
          assert.ok(observed.some(value => ['queued', 'fetching', 'analyzing', 'validating'].includes(value.stage)))
          assert.ok(observed.some(value => ['completed', 'partial'].includes(value.stage)))
          assert.deepEqual(errors, [])
          await ctx.close()
          await video.saveAs(path.join(out, 'analysis-progress.webm'))
          await fs.writeFile(path.join(out, 'actual-progress.json'), JSON.stringify({ status: 'passed', source: 'Real isolated backend Demo job; existing acceptance worker delays fetching by 8 seconds', synthetic_stage_sequence: false, captured_stages: observed, video: 'analysis-progress.webm', page_errors: errors }, null, 2))
        } finally { await ctx.close() }
      },
      async abort() { await ctx.close() },
    }
  } catch (error) { await ctx.close(); throw error }
}

async function visualChecks({ world, test, out, pause, text, base }) {
  await test('Stage 3.6 desktop, 360px and 390px screenshots with no horizontal overflow', async () => {
    for (const width of [1440, 360, 390]) {
      const { ctx, page, state } = await world({ width })
      try {
        state.history = [state.run('run-a')]
        for (const [name, target] of [['home', '/'], ['report', '/analysis/run-a'], ['history', '/history']]) {
          await page.goto(base + target)
          await page.locator('footer').waitFor()
          if (name === 'report') await page.locator('.price-chart canvas').first().waitFor()
          if (name === 'history') await page.locator('.history-row').waitFor()
          assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${name} at ${width}px`)
          if (name !== 'home') assert.equal(await page.locator('.hero-atmosphere').count(), 0)
          await page.screenshot({ path: path.join(out, `${name}-${width}.png`), fullPage: true })
        }
      } finally { await ctx.close() }
    }
  })
  await test('Stage 3.6 decoration stays outside focus order and never intercepts search', async () => {
    const { ctx, page } = await world()
    try {
      await page.goto(base)
      const decoration = page.locator('.hero-atmosphere')
      assert.equal(await decoration.getAttribute('aria-hidden'), 'true')
      assert.notEqual(await decoration.getAttribute('inert'), null)
      assert.equal(await decoration.innerText(), '')
      assert.equal(await decoration.locator('button,a,input,[tabindex]').count(), 0)
      assert.equal(await decoration.evaluate(e => [e, ...e.children].every(n => getComputedStyle(n).pointerEvents === 'none')), true)
      await page.getByLabel('美股代码', { exact: true }).click()
      assert.equal(await page.getByLabel('美股代码', { exact: true }).evaluate(e => e === document.activeElement), true)
      await page.getByLabel('美股代码', { exact: true }).blur()
      await page.keyboard.press('/')
      assert.equal(await page.getByLabel('美股代码', { exact: true }).evaluate(e => e === document.activeElement), true)
    } finally { await ctx.close() }
  })
  await test('Stage 3.6 text contrast exceeds 4.5 even at the decoration luminance upper bound', async () => {
    const { ctx, page } = await world()
    try {
      await page.goto(base)
      const result = await page.evaluate(() => {
        const root = getComputedStyle(document.documentElement)
        const hex = root.getPropertyValue('--background').trim()
        let backdrop = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
        const atmosphere = getComputedStyle(document.querySelector('.hero-atmosphere'))
        // White is brighter than every gradient color. This also includes all
        // three layers at peak opacity, even where the actual grid has gaps.
        for (const key of ['--aurora-opacity', '--grid-opacity', '--beam-opacity']) {
          const alpha = Number(atmosphere.getPropertyValue(key))
          backdrop = backdrop.map(c => 255 * alpha + c * (1 - alpha))
        }
        const luminance = rgb => rgb.map(c => c / 255).map(c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4).reduce((sum, c, i) => sum + c * [.2126, .7152, .0722][i], 0)
        const background = luminance(backdrop)
        return [...document.querySelectorAll('.hero>h1,.hero>.eyebrow,.hero-description,.hero .examples>.muted,.hero .search-form>label,.hero .home-disclaimer>.muted,.hero .quota>span')].map(e => {
          const foreground = luminance(getComputedStyle(e).color.match(/[\d.]+/g).slice(0, 3).map(Number))
          return { selector: e.className || e.tagName, ratio: (Math.max(foreground, background) + .05) / (Math.min(foreground, background) + .05) }
        })
      })
      assert.ok(result.length >= 6)
      for (const value of result) assert.ok(value.ratio >= 4.5, JSON.stringify(value))
      await fs.writeFile(path.join(out, 'overlay-contrast.json'), JSON.stringify({ status: 'passed', method: 'Conservative white-layer upper bound, not sampled or average pixels', checks: result }, null, 2))
    } finally { await ctx.close() }
  })
  await test('Stage 3.6 mobile has one static atmosphere layer and reduced motion disables all new motion', async () => {
    const { ctx, page } = await world({ width: 360, current: 'fetching' })
    try {
      await page.goto(base)
      assert.equal(await page.locator('.aurora-grid,.aurora-beam').evaluateAll(nodes => nodes.every(n => getComputedStyle(n).display === 'none')), true)
      assert.equal(await page.locator('.aurora-field').evaluate(e => getComputedStyle(e).animationName), 'none')
      await page.emulateMedia({ reducedMotion: 'reduce' })
      assert.equal(await page.locator('.hero-atmosphere>span').evaluateAll(nodes => nodes.every(n => getComputedStyle(n).animationName === 'none')), true)
      await page.goto(base + '/analysis/run-a')
      await page.locator('.progress-panel').waitFor()
      assert.equal(await page.locator('.stages [aria-current]').evaluate(e => getComputedStyle(e, '::after').animationName), 'none')
      await page.screenshot({ path: path.join(out, 'progress-reduced-360.png'), fullPage: true })
    } finally { await ctx.close() }
  })
  await test('Stage 3.6 visibility change pauses decoration while task reads continue', async () => {
    const { ctx, page, state } = await world({ current: 'fetching' })
    try {
      await page.goto(base + '/analysis/run-a')
      await page.locator('.progress-panel').waitFor()
      await page.evaluate(() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => true }); document.dispatchEvent(new Event('visibilitychange')) })
      await page.locator('.motion-paused').waitFor()
      assert.equal(await page.locator('.progress-panel').evaluate(e => getComputedStyle(e, '::before').animationPlayState), 'paused')
      assert.equal(await page.locator('.stages [aria-current]').evaluate(e => getComputedStyle(e, '::after').animationPlayState), 'paused')
      const reads = state.gets.length
      state.current = 'completed'
      await page.evaluate(() => window.dispatchEvent(new Event('online')))
      await page.locator('.summary-card').waitFor()
      assert.ok(state.gets.length > reads)
      assert.equal(state.posts.length, 0)
      await page.evaluate(() => { delete document.hidden; document.dispatchEvent(new Event('visibilitychange')) })
      await page.locator('.motion-paused').waitFor({ state: 'hidden' })
    } finally { await ctx.close() }
  })
  await test('Stage 3.6 current stage highlights, report fades once and completed content stays still', async () => {
    const { ctx, page, state } = await world({ current: 'fetching' })
    try {
      await page.goto(base + '/analysis/run-a')
      await page.locator('.progress-panel').waitFor()
      assert.equal(await page.locator('.stages [aria-current]').evaluate(e => getComputedStyle(e, '::after').animationName), 'stage-flow')
      assert.equal(await page.locator('.stages .passed').count(), 1)
      await page.evaluate(() => { window.__chapterReveals = 0; document.addEventListener('transitionrun', e => { if (e.target.classList.contains('chapter-grid')) window.__chapterReveals++ }) })
      state.current = 'completed'
      await page.evaluate(() => window.dispatchEvent(new Event('online')))
      await page.locator('.summary-card').waitFor()
      await page.waitForFunction(() => window.__chapterReveals === 1)
      await pause(350)
      assert.equal(await page.locator('.progress-panel').count(), 0)
      assert.equal(await page.locator('.chapter-grid').evaluate(e => e.getAnimations().length), 0)
      assert.equal(await page.locator('.chapter,.price-chart').evaluateAll(nodes => nodes.every(n => n.getAnimations({ subtree: true }).length === 0)), true)
      await page.reload()
      await page.locator('.chapter-grid').waitFor()
      assert.equal(await page.locator('.chapter-grid').evaluate(e => e.getAnimations().length), 0)
    } finally { await ctx.close() }
  })
  await test('Stage 3.6 Google loading, pending login, cap and SDK failure keep email visible at 390px', async () => {
    let releaseSDK, releaseLogin
    const sdkGate = new Promise(resolve => { releaseSDK = resolve }), loginGate = new Promise(resolve => { releaseLogin = resolve })
    const sample = await world({ auth: false, width: 390, googleClientId: 'offline-ui.apps.googleusercontent.com', googleFull: true, googleGate: loginGate })
    try {
      await sample.ctx.route('https://accounts.google.com/**', async route => {
        await sdkGate
        await route.fulfill({ contentType: 'application/javascript', body: `window.google={accounts:{id:{initialize:function(o){this.callback=o.callback},renderButton:function(el){const b=document.createElement('button');b.type='button';b.textContent='使用 Google 账号一键登录';b.onclick=()=>this.callback({credential:'offline-ui-credential-only'});el.appendChild(b)}}}}` })
      })
      await sample.page.goto(base + '/?login=1', { waitUntil: 'domcontentloaded' })
      await text(sample.page, '正在加载 Google 登录…')
      await sample.page.screenshot({ path: path.join(out, 'login-loading-390.png'), fullPage: true })
      releaseSDK()
      await sample.page.getByRole('button', { name: '使用 Google 账号一键登录', exact: true }).click()
      await text(sample.page, '正在处理登录请求…')
      assert.equal(await sample.page.locator('form[aria-busy=true]').count(), 1)
      await sample.page.screenshot({ path: path.join(out, 'login-processing-390.png'), fullPage: true })
      releaseLogin()
      await text(sample.page, '内测名额已满（上限 50 人），如需开通请联系管理员')
      assert.ok(await sample.page.getByRole('button', { name: '获取验证码', exact: true }).isEnabled())
      assert.ok(await sample.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      assert.equal(await sample.page.locator('.dialog').evaluate(e => getComputedStyle(e).backdropFilter), 'none')
      await sample.page.screenshot({ path: path.join(out, 'login-full-390.png'), fullPage: true })
    } finally { releaseSDK(); releaseLogin(); await sample.ctx.close() }
    const failed = await world({ auth: false, width: 390, googleClientId: 'offline-ui.apps.googleusercontent.com' })
    try {
      await failed.ctx.route('https://accounts.google.com/**', route => route.abort())
      await failed.page.goto(base + '/?login=1')
      await text(failed.page, 'Google 登录暂不可用，请使用邮箱验证码。')
      assert.ok(await failed.page.getByLabel('邮箱', { exact: true }).isVisible())
      await failed.page.screenshot({ path: path.join(out, 'login-failed-390.png'), fullPage: true })
    } finally { await failed.ctx.close() }
  })
}

module.exports = { visualChecks, startProgressRecording }
