// 网页端通道：只对嘉立创编辑页开放、只接受本机脚本、下单接口拦截、执行结果原样返回
import test from 'node:test'
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs'
import { createServer } from 'node:http'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { request } from 'node:http'
import { WebSocketServer } from 'ws'

const scripts = new URL('../jlcbuju/scripts/', import.meta.url)
const freePort = () => new Promise(r => { const s = createServer().listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => r(p)) }) })
const call = (port, path, { method = 'GET', body, headers = {} } = {}) => new Promise((resolve, reject) => {
  const req = request({ host: '127.0.0.1', port, path, method, headers }, res => {
    let t = ''; res.on('data', c => t += c); res.on('end', () => resolve({ status: res.statusCode, json: JSON.parse(t) }))
  })
  req.on('error', reject); req.end(body)
})
const until = async f => { for (let i = 0; i < 80; i++) { try { const v = await f(); if (v) return v } catch {} await new Promise(r => setTimeout(r, 100)) } throw Error('timeout') }

test('web channel', async t => {
  const pages = [
    { targetId: 'eda', type: 'page', url: 'https://pro.lceda.cn/editor#id=1', title: 'EDA' },
    { targetId: 'bank', type: 'page', url: 'https://example.com/?next=https://pro.lceda.cn/editor', title: 'other' }]
  const evaluated = []
  const wss = new WebSocketServer({ port: 0, host: '127.0.0.1' })
  await new Promise(r => wss.on('listening', r))
  wss.on('connection', s => s.on('message', raw => {
    const { id, method, params } = JSON.parse(raw)
    let result = {}
    if (method === 'Target.getTargets') result = { targetInfos: pages }
    if (method === 'Target.attachToTarget') result = { sessionId: 's-' + params.targetId }
    if (method === 'Runtime.evaluate') { evaluated.push(params.expression); result = { result: { value: { n: 2 } } } }
    s.send(JSON.stringify({ id, result }))
  }))
  const dir = mkdtempSync(join(tmpdir(), 'jlcbuju-'))
  writeFileSync(join(dir, 'DevToolsActivePort'), wss.address().port + '\n/devtools/browser/x')
  const proxy = await freePort(), adapter = await freePort()
  const run = (name, ...args) => spawn(process.execPath, [new URL(name, scripts).pathname.replace(/^\/(\w:)/, '$1'), ...args], { stdio: 'ignore' })
  const kids = [run('web_cdp_proxy.mjs', '--port', proxy, '--devtools-file', join(dir, 'DevToolsActivePort')),
    run('web_cdp_adapter.mjs', '--port', adapter, '--cdp', 'http://127.0.0.1:' + proxy)]
  t.after(() => { kids.forEach(k => k.kill()); wss.close(); wss.clients.forEach(c => c.terminate()); rmSync(dir, { recursive: true, force: true }) })
  await until(async () => (await call(adapter, '/health')).json.edaConnected)

  // 只看得到嘉立创编辑页，也不能指定别的标签页
  assert.deepEqual((await call(proxy, '/targets')).json.map(p => p.targetId), ['eda'])
  assert.equal((await call(proxy, '/eval?target=bank', { method: 'POST', body: '1' })).status, 500)
  assert.equal((await call(adapter, '/health')).json.edaWindowCount, 1)

  // 网页发来的请求一律拒绝
  const post = { method: 'POST', body: JSON.stringify({ code: 'return 1' }) }
  for (const headers of [{ Origin: 'https://evil.example' }, { 'Sec-Fetch-Site': 'cross-site' }, { Host: 'evil.example' }]) {
    assert.equal((await call(adapter, '/execute', { ...post, headers })).status, 403)
    assert.equal((await call(proxy, '/targets', { headers })).status, 403)
    assert.equal((await call(proxy, '/close-browser', { method: 'POST', headers })).status, 403)
  }
  assert.equal(evaluated.length, 0)

  // 本机脚本可以执行；下单接口拦下
  assert.deepEqual((await call(adapter, '/execute', post)).json, { success: true, result: { n: 2 } })
  assert.match(evaluated[0], /_EXTAPI_ROOT_/)
  assert.equal((await call(adapter, '/execute', { method: 'POST', body: JSON.stringify({ code: 'eda.x.placePcbOrder()' }) })).status, 403)
  assert.equal(evaluated.length, 1)
})
