/* Source guards and actual Vue rendering checks for restricted environments.
 * This does not substitute for browser, layout, video or service acceptance. */
const fs = require('node:fs/promises')
const path = require('node:path')
const assert = require('node:assert/strict')
const { execFileSync } = require('node:child_process')
const { parse, compileScript } = require('@vue/compiler-sfc')
const { transform } = require('esbuild')
const Vue = require('vue')
const root = path.resolve(__dirname, '../..')
const base = '5415222ff705d35af08dfdd526279ff710ffc93d'
const out = path.resolve(root, process.env.FRONTEND_ARTIFACT_DIR || 'artifacts/frontend-stage36')
const checks = []
const oldFile = file => execFileSync('git', ['show', `${base}:${file}`], { cwd: root, encoding: 'utf8' })
const script = text => text.match(/<script setup>([\s\S]*?)<\/script>/)[1]

;(async () => {
  for (const file of ['frontend/src/api.js', 'frontend/src/stores/auth.js', 'frontend/src/lib/google.js', 'frontend/src/lib/emailCooldown.js', 'frontend/src/composables/useAnalysisRun.js', 'frontend/src/lib/research.js', 'frontend/src/lib/content.js', 'frontend/src/lib/markdown.js', 'frontend/src/main.js', 'frontend/src/pages/History.vue', 'frontend/src/components/PriceChart.vue', 'frontend/src/components/FinancialMetrics.vue', 'frontend/package.json', 'frontend/package-lock.json', 'API_CONTRACT.md', 'report.schema.json', 'STATUS.md']) {
    assert.equal(await fs.readFile(path.join(root, file), 'utf8'), oldFile(file), file)
  }
  for (const file of ['frontend/src/components/EmailLoginDialog.vue', 'frontend/src/pages/Home.vue']) {
    assert.equal(script(await fs.readFile(path.join(root, file), 'utf8')), script(oldFile(file)), file + ' script')
  }
  const loginFile = 'frontend/src/components/EmailLoginDialog.vue'
  const codeButton = text => text.match(/<button class="secondary code-button"[\s\S]*?<\/button>/)[0]
  assert.equal(codeButton(await fs.readFile(path.join(root, loginFile), 'utf8')), codeButton(oldFile(loginFile)), 'Resend cooldown button and disabled logic')
  assert.equal(execFileSync('git', ['diff', base, '--', 'backend', 'deploy', 'compose.demo.yaml', '.github'], { cwd: root, encoding: 'utf8' }), '')
  checks.push('API, auth, Google SDK loader, SSE, quota, cache, email resend cooldown, STATUS summary, routes, OHLCV, metrics, history, dependencies, backend, contracts and deployment source unchanged; login and Home scripts identical')

  const motion = await fs.readFile(path.join(root, 'frontend/src/components/MotionBoundary.vue'), 'utf8')
  const { descriptor } = parse(motion)
  const compiled = compileScript(descriptor, { id: 'stage36-motion-unit', inlineTemplate: true })
  const { code } = await transform(compiled.content, { format: 'cjs', target: 'es2022' })
  class VisibilityDocument extends EventTarget {
    hidden = false
    listeners = 0
    addEventListener(...args) { this.listeners++; super.addEventListener(...args) }
    removeEventListener(...args) { this.listeners--; super.removeEventListener(...args) }
  }
  const documentStub = new VisibilityDocument(), moduleStub = { exports: {} }
  new Function('require', 'module', 'exports', 'document', code)(require, moduleStub, moduleStub.exports, documentStub)
  const renderer = Vue.createRenderer({
    createElement: tag => ({ tag, children: [], props: {} }),
    createText: text => ({ text }), createComment: text => ({ comment: text }),
    setText: (node, text) => { node.text = text },
    setElementText: (node, text) => { node.text = text },
    patchProp: (node, key, previous, next) => { node.props[key] = next },
    insert: (node, parent) => { node.parent = parent; parent.children.push(node) },
    remove: node => { if (node.parent) node.parent.children.splice(node.parent.children.indexOf(node), 1) },
    parentNode: node => node.parent, nextSibling: () => null,
  })
  const target = { children: [] }, app = renderer.createApp(moduleStub.exports.default)
  app.mount(target)
  await Vue.nextTick()
  const element = target.children[0]
  assert.equal(documentStub.listeners, 1)
  assert.equal(element.props.class, 'motion-boundary')
  documentStub.hidden = true; documentStub.dispatchEvent(new Event('visibilitychange')); await Vue.nextTick()
  assert.equal(element.props.class, 'motion-boundary motion-paused')
  documentStub.hidden = false; documentStub.dispatchEvent(new Event('visibilitychange')); await Vue.nextTick()
  assert.equal(element.props.class, 'motion-boundary')
  app.unmount(); assert.equal(documentStub.listeners, 0)
  checks.push('Mounted Vue MotionBoundary responds to hidden/visible document events and removes its listener on unmount (custom renderer, not a browser)')

  const tokens = await fs.readFile(path.join(root, 'frontend/src/styles/tokens.css'), 'utf8')
  const css = await fs.readFile(path.join(root, 'frontend/src/styles/visual36.css'), 'utf8')
  const color = name => {
    const hex = tokens.match(new RegExp(name + ':\\s*(#[0-9a-fA-F]{6});'))[1]
    return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
  }
  let worst = color('--background')
  for (const name of ['--aurora-opacity', '--grid-opacity', '--beam-opacity']) {
    const alpha = Number(css.match(new RegExp(name + ':([.\\d]+)'))[1])
    worst = worst.map(c => 255 * alpha + c * (1 - alpha))
  }
  const luminance = rgb => rgb.map(c => c / 255).map(c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4).reduce((sum, c, i) => sum + c * [.2126, .7152, .0722][i], 0)
  const ratios = Object.fromEntries(['--text', '--secondary', '--link'].map(name => [name, (luminance(color(name)) + .05) / (luminance(worst) + .05)]))
  assert.ok(Object.values(ratios).every(ratio => ratio >= 4.5))
  checks.push('Declared foreground colors exceed 4.5:1 against a conservative maximum-white composite of all three background layers')

  const { createServer } = await import('vite')
  const { renderToString } = require('@vue/server-renderer')
  const server = await createServer({ root: path.join(root, 'frontend'), server: { middlewareMode: true, watch: null, hmr: false, ws: false }, logLevel: 'error' })
  try {
    const { default: PriceChart } = await server.ssrLoadModule('/src/components/PriceChart.vue')
    const bars = [{ time: '2026-11-20', open: 12.123456, high: 13.123456, low: 11.123456, close: 12.765432, volume: 0 }]
    const html = await renderToString(Vue.createSSRApp(PriceChart, { bars, status: 'ok' }))
    for (const key of ['open', 'high', 'low', 'close', 'volume']) assert.equal(Number(html.match(new RegExp(`data-ohlcv="${key}">([^<]+)</dd>`))[1].replaceAll(',', '')), bars[0][key])
    const missing = await renderToString(Vue.createSSRApp(PriceChart, { bars: [], status: 'missing', reason: 'NO_BARS' }))
    assert.ok(missing.includes('NO_BARS') && !missing.includes('data-ohlcv='))
    checks.push('Actual PriceChart SSR preserves fractional OHLC values, zero volume and missing bars; no canvas or hover verification')
  } finally { await server.close() }

  await fs.mkdir(out, { recursive: true })
  const evidence = { status: 'passed', baseline: base, scope: 'Source guards, Vue custom renderer, conservative declared color bounds and OHLCV SSR only', browser_acceptance: 'not_run', checks, contrast_ratios: ratios, completed_at: new Date().toISOString() }
  await fs.writeFile(path.join(out, 'source-checks.json'), JSON.stringify(evidence, null, 2))
  console.log(JSON.stringify(evidence, null, 2))
})().catch(error => { console.error(error); process.exitCode = 1 })
