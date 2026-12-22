/** Local, fixed read-only inspection. Node.js 22.4+. */
import { pathToFileURL } from 'node:url'

// 3457 is taken by the easyeda-api web proxy, so the dedicated browser uses its own port.
export const WEB_PORT = 9333
export const DESKTOP_PORT = 49620

export async function inspect(eda) {
  if (!eda?.dmt_SelectControl) throw Error('EDA API unavailable')
  const current = () => eda.dmt_SelectControl.getCurrentDocumentInfo()
  const doc = await current()
  if (!doc?.uuid) throw Error('Open an EDA document first')
  const result = { documentType: doc.documentType }
  if (doc.documentType === 3) {
    for (const [key, api] of Object.entries({
      components: 'pcb_PrimitiveComponent', lines: 'pcb_PrimitiveLine', vias: 'pcb_PrimitiveVia'
    })) {
      const items = await eda[api].getAll()
      if (!Array.isArray(items)) throw Error('Invalid ' + key)
      result[key] = items.length
    }
  }
  if ((await current())?.uuid !== doc.uuid) throw Error('Document changed')
  return result
}

async function request(base, path, body) {
  const options = { redirect: 'error', signal: AbortSignal.timeout(330000) }
  if (body) Object.assign(options, { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body) })
  const res = await fetch(base + path, options)
  if (!res.ok) {
    // The bridge reports failures as HTTP 500 with a JSON body. Keep its message.
    const detail = await res.json().then(data => data?.error, () => null)
    throw Error(path + ' HTTP ' + res.status + (detail ? ' ' + String(detail).slice(0,300) : ''))
  }
  return res.json()
}

export async function desktop(base,source=inspect.toString()) {
  const health = await request(base, '/health')
  if (health.service !== 'easyeda-bridge' || !health.edaConnected) throw Error('Check Run API Gateway')
  const {windows} = await request(base, '/eda-windows')
  if (windows.length !== 1 || !windows[0].connected || !windows[0].windowId)
    throw Error('Keep exactly one connected EDA window')
  const response = await request(base, '/execute', {
    windowId:windows[0].windowId, timeoutMs:300000, code:'return await (' + source + ')(eda);'
  })
  if (!response.success) throw Error('Gateway inspection failed')
  return response.result
}

export async function web(base,source=inspect.toString()) {
  const origins = ['https://pro.lceda.cn','https://pro.easyeda.com']
  const pages = (await request(base, '/json/list')).filter(t =>
    t.type === 'page' && origins.some(o => t.url.startsWith(o + '/')))
  if (pages.length !== 1) throw Error('Keep exactly one EasyEDA editor tab')
  const url = new URL(pages[0].webSocketDebuggerUrl)
  if (url.protocol !== 'ws:' || url.host !== new URL(base).host || !url.pathname.startsWith('/devtools/page/'))
    throw Error('Unexpected CDP endpoint')
  return new Promise((resolve,reject) => {
    const socket = new WebSocket(url)
    const finish = (err,value) => {
      clearTimeout(timer)
      socket.close()
      if (err) reject(err)
      else resolve(value)
    }
    const timer = setTimeout(() => finish(Error('CDP timeout')),330000)
    socket.onerror = () => finish(Error('CDP unavailable'))
    socket.onclose = () => { clearTimeout(timer); reject(Error('CDP closed')) }
    socket.onopen = () => socket.send(JSON.stringify({
      id:1, method:'Runtime.evaluate', params:{
        expression:'(' + JSON.stringify(origins) + '.includes(location.origin) ? (' +
          source + ')(window._EXTAPI_ROOT_) : null)', awaitPromise:true, returnByValue:true
      }
    }))
    socket.onmessage = event => {
      try {
        const msg = JSON.parse(event.data)
        if (msg.id !== 1) return
        const value = msg.result?.result?.value
        const failure = msg.result?.exceptionDetails
        if (failure) throw Error(String(failure.exception?.description || failure.text || 'Editor script failed').split('\n')[0].slice(0,300))
        if (!value) throw Error('Check editor tab and web API availability')
        finish(null,value)
      } catch (err) { finish(err) }
    }
  })
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [mode,port = String(mode === 'web' ? WEB_PORT : DESKTOP_PORT)] = process.argv.slice(2)
  try {
    if (!['web','desktop'].includes(mode) || !/^\d{1,5}$/.test(port) || +port < 1 || +port > 65535)
      throw Error('Usage: node connect.mjs web|desktop [port]')
    const value = await (mode === 'web' ? web : desktop)('http://127.0.0.1:' + port)
    if (!Number.isInteger(value?.documentType)) throw Error('Unexpected EDA response')
    console.log(JSON.stringify(value,['documentType','components','lines','vias'],2))
  } catch (err) {
    console.error(err.message)
    process.exitCode = 1
  }
}
