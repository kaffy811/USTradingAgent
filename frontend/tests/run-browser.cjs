/* Owns only a uniquely named, disposable Compose project; never reads .env. */
const fs = require('node:fs/promises')
const path = require('node:path')
const net = require('node:net')
const { spawn } = require('node:child_process')
const { randomBytes } = require('node:crypto')
const root = path.resolve(__dirname,'../..'), out = path.resolve(root, process.env.FRONTEND_ARTIFACT_DIR || 'artifacts/frontend-stage36')
const project = `us-frontend-${Date.now()}-${randomBytes(3).toString('hex')}`
const docker = process.env.DOCKER_BIN || 'docker'
const compose = ['compose','--env-file','/dev/null','-p',project,'-f','compose.acceptance.yaml','-f','frontend/tests/compose.browser.yaml']
let preview, monitoringPreview, log, browserLog, env, composeAttempted = false
const freePort = () => new Promise((resolve,reject)=>{const s=net.createServer();s.on('error',reject);s.listen(0,'127.0.0.1',()=>{const port=s.address().port;s.close(()=>resolve(port))})})
function run(command,args,stdio=['ignore','pipe','pipe']) {
  return new Promise((resolve,reject)=>{
    const child=spawn(command,args,{cwd:root,env,stdio})
    let output='';child.stdout?.on('data',d=>output+=d);child.stderr?.on('data',d=>output+=d)
    child.on('error',reject);child.on('exit',code=>code===0?resolve(output):reject(new Error(`${command} failed (${code}): ${output.slice(-1200)}`)))
  })
}
async function ready(url){for(let i=0;i<100;i++){try{if((await fetch(url)).ok)return}catch{}await new Promise(r=>setTimeout(r,300))}throw new Error('Preview did not become ready')}
;(async()=>{
  await fs.mkdir(out,{recursive:true});log=await fs.open(path.join(out,'compose.log'),'w');browserLog=await fs.open(path.join(out,'browser.log'),'w')
  try{
    const uiPort=await freePort(), previewPort=await freePort()
    env={...process.env,FRONTEND_ARTIFACT_DIR:path.relative(root,out),CHECK_VISUAL36:process.env.CHECK_VISUAL36 || '1',CHECK_TERMINAL:process.env.CHECK_TERMINAL || '1',CHECK_MOTION:process.env.CHECK_MOTION || '1',EVIDENCE_FILE:process.env.EVIDENCE_FILE || 'final-browser.json',SECRET_KEY:randomBytes(32).toString('hex'),EMAIL_VERIFICATION_HMAC_SECRET:randomBytes(32).toString('hex'),FRONTEND_TEST_PORT:String(uiPort),TEST_COMPOSE_ARGS:JSON.stringify(compose),INTEGRATION_BASE:`http://127.0.0.1:${uiPort}`,FRONTEND_BASE:`http://127.0.0.1:${previewPort}`}
    await fs.access(path.join(root,'frontend/dist/index.html'))
    composeAttempted = true
    await run(docker,[...compose,'up','--build','-d'],['ignore',log.fd,log.fd])
    preview=spawn(process.execPath,['node_modules/vite/bin/vite.js','preview','--host','127.0.0.1','--port',String(previewPort),'--strictPort'],{cwd:path.join(root,'frontend'),env,stdio:['ignore',log.fd,log.fd]})
    await ready(env.FRONTEND_BASE)
    await run(process.execPath,['frontend/tests/browser-regression.cjs'],['ignore',browserLog.fd,browserLog.fd])
    const result=JSON.parse(await fs.readFile(path.join(out,env.EVIDENCE_FILE||'p0-browser.json'),'utf8'))
    console.log(JSON.stringify({status:result.status,passed:result.passed,failed:result.failed,evidence:path.relative(root,out)}))
    // Separate fixture build; never copied into the production web image.
    env.VITE_RESEARCH_APP_BASE = env.FRONTEND_BASE
    await run(process.execPath,['frontend/node_modules/vite/bin/vite.js','build','frontend','--config','frontend/vite.monitoring-preview.config.js'])
    const monitoringPort = await freePort()
    env.MONITORING_FIXTURE_BASE = `http://127.0.0.1:${monitoringPort}/monitoring-preview.html`
    env.MONITORING_ARTIFACT_DIR = path.relative(root,path.join(out,'monitoring'))
    monitoringPreview=spawn(process.execPath,['node_modules/vite/bin/vite.js','preview','--config','vite.monitoring-preview.config.js','--host','127.0.0.1','--port',String(monitoringPort),'--strictPort'],{cwd:path.join(root,'frontend'),env,stdio:['ignore',log.fd,log.fd]})
    await ready(env.MONITORING_FIXTURE_BASE)
    await run(process.execPath,['frontend/tests/monitoring-browser.cjs'],['ignore',browserLog.fd,browserLog.fd])
    console.log(await fs.readFile(path.join(out,'monitoring','result.json'),'utf8'))
  }catch(error){console.error(error.message);process.exitCode=1;await fs.writeFile(path.join(out,'runner-failure.json'),JSON.stringify({status:'failed',scope:'Runner startup or browser regression; consult browser evidence for executed checks',error:error.message,completed_at:new Date().toISOString()},null,2))}
  finally{preview?.kill('SIGTERM');monitoringPreview?.kill('SIGTERM');if(composeAttempted)await run(docker,[...compose,'down','--volumes','--remove-orphans'],['ignore',log.fd,log.fd]).catch(()=>{process.exitCode=1});await log.close();await browserLog.close()}
})()
