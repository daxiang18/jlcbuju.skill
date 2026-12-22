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

export async function inspectDrc(eda) {
  if (!eda?.dmt_SelectControl || !eda?.pcb_Drc) throw Error('EDA API unavailable')
  const current = () => eda.dmt_SelectControl.getCurrentDocumentInfo()
  const doc = await current()
  if (!doc?.uuid || doc.documentType !== 3) throw Error('Open a PCB document first')
  const raw = await eda.pcb_Drc.check(true, false, true)
  if (!Array.isArray(raw)) throw Error('Unknown DRC response')
  const items = []
  const groups = []
  for (const top of raw) {
    let n = 0
    for (const grp of top?.list || []) {
      const list = Array.isArray(grp?.list) ? grp.list : []
      for (const it of list) {
        n++
        const ed = it?.explanation?.errData || {}
        items.push({
          type: top?.name || '',
          group: grp?.name || '',
          rule: it?.ruleName || '',
          layer: it?.layer || '',
          obj1: (it?.obj1?.typeName || '') + (it?.obj1?.suffix || ''),
          obj2: it?.obj2 ? (it.obj2.typeName || '') + (it.obj2.suffix || '') : '',
          pos: ed.position || null,
          param: it?.explanation?.param || null
        })
      }
    }
    groups.push([top?.name || '', n])
  }
  if ((await current())?.uuid !== doc.uuid) throw Error('Document changed')
  return { documentType: 3, total: items.length, groups, items }
}

export async function inspectNetlist(eda) {
  if (!eda?.dmt_SelectControl || !eda?.pcb_PrimitiveComponent) throw Error('EDA API unavailable')
  const current = () => eda.dmt_SelectControl.getCurrentDocumentInfo()
  const doc = await current()
  if (!doc?.uuid || doc.documentType !== 3) throw Error('Open a PCB document first')
  const comps = await eda.pcb_PrimitiveComponent.getAll()
  if (!Array.isArray(comps)) throw Error('Invalid components')
  const pairs = []
  for (const c of comps) {
    const ref = c.designator || (c.getState_Designator && c.getState_Designator())
    const cid = c.primitiveId || (c.getState_PrimitiveId && c.getState_PrimitiveId())
    if (!ref || !cid) continue
    const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(cid)
    if (!Array.isArray(pins)) continue
    for (const p of pins) {
      const num = p.padNumber ?? (p.getState_PadNumber && p.getState_PadNumber())
      const net = p.net ?? (p.getState_Net && p.getState_Net())
      if (num === undefined || num === null || num === '') continue
      pairs.push([ref + '.' + String(num), net ? String(net) : null])
    }
  }
  if ((await current())?.uuid !== doc.uuid) throw Error('Document changed')
  pairs.sort((a, b) => a[0].localeCompare(b[0]))
  const map = {}
  for (const [k, v] of pairs) {
    if (!(k in map) || (map[k] === null && v !== null)) map[k] = v
  }
  return map
}

export async function inspectDump(eda) {
  if (!eda?.dmt_SelectControl || !eda?.pcb_PrimitiveComponent) throw Error('EDA API unavailable')
  const current = () => eda.dmt_SelectControl.getCurrentDocumentInfo()
  const doc = await current()
  if (!doc?.uuid || doc.documentType !== 3) throw Error('Open a PCB document first')
  const proj = eda.dmt_Project?.getCurrentProjectInfo ? await eda.dmt_Project.getCurrentProjectInfo() : null
  const comps = await eda.pcb_PrimitiveComponent.getAll()
  const lines = await eda.pcb_PrimitiveLine.getAll()
  const vias = await eda.pcb_PrimitiveVia.getAll()
  const pours = eda.pcb_PrimitivePour ? await eda.pcb_PrimitivePour.getAll() : []
  const padList = []
  for (const c of comps || []) {
    const ref = c.designator || (c.getState_Designator && c.getState_Designator()) || ''
    const cid = c.primitiveId || (c.getState_PrimitiveId && c.getState_PrimitiveId())
    if (!cid) continue
    const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(cid)
    for (const p of pins || []) {
      padList.push({
        ref,
        num: String(p.padNumber ?? (p.getState_PadNumber && p.getState_PadNumber()) ?? ''),
        net: p.net ?? (p.getState_Net && p.getState_Net()) ?? '',
        x: p.x ?? (p.getState_X && p.getState_X()) ?? 0,
        y: p.y ?? (p.getState_Y && p.getState_Y()) ?? 0,
        layer: p.layer ?? (p.getState_Layer && p.getState_Layer()) ?? 1,
        shape: p.pad ?? (p.getState_Pad && p.getState_Pad()) ?? ['RECT', 20, 20],
        hole: p.hole ?? (p.getState_Hole && p.getState_Hole()) ?? null,
        rot: p.rotation ?? (p.getState_Rotation && p.getState_Rotation()) ?? 0
      })
    }
  }
  let teardrops = null
  try {
    if (eda.sys_FileManager?.getDocumentSource) {
      const src = await eda.sys_FileManager.getDocumentSource()
      teardrops = (src.match(/"type":"TEARDROP"/g) || []).length
    }
  } catch {}
  let drc = { total: 0, groups: [], items: [] }
  try {
    if (eda.pcb_Drc?.check) {
      const raw = await eda.pcb_Drc.check(true, false, true)
      if (Array.isArray(raw)) {
        for (const top of raw) {
          let n = 0
          for (const grp of top?.list || []) {
            for (const it of Array.isArray(grp?.list) ? grp.list : []) {
              n++
              drc.items.push({
                type: top?.name || '',
                group: grp?.name || '',
                rule: it?.ruleName || '',
                layer: it?.layer || '',
                obj1: (it?.obj1?.typeName || '') + (it?.obj1?.suffix || ''),
                obj2: it?.obj2 ? (it.obj2.typeName || '') + (it.obj2.suffix || '') : ''
              })
            }
          }
          drc.groups.push([top?.name || '', n])
        }
        drc.total = drc.items.length
      }
    }
  } catch {}
  if ((await current())?.uuid !== doc.uuid) throw Error('Document changed')
  return {
    documentType: 3,
    project: proj?.friendlyName || proj?.name || '',
    comps: (comps || []).map(c => ({
      des: c.designator || (c.getState_Designator && c.getState_Designator()) || '',
      x: c.x ?? (c.getState_X && c.getState_X()) ?? 0,
      y: c.y ?? (c.getState_Y && c.getState_Y()) ?? 0,
      rot: c.rotation ?? (c.getState_Rotation && c.getState_Rotation()) ?? 0,
      layer: c.layer ?? (c.getState_Layer && c.getState_Layer()) ?? 1,
      lock: !!(c.primitiveLock ?? (c.getState_PrimitiveLock && c.getState_PrimitiveLock()))
    })),
    pads: padList,
    lines: (lines || []).map(l => ({
      net: l.net ?? (l.getState_Net && l.getState_Net()) ?? '',
      layer: l.layer ?? (l.getState_Layer && l.getState_Layer()) ?? 1,
      x1: l.startX ?? (l.getState_StartX && l.getState_StartX()) ?? 0,
      y1: l.startY ?? (l.getState_StartY && l.getState_StartY()) ?? 0,
      x2: l.endX ?? (l.getState_EndX && l.getState_EndX()) ?? 0,
      y2: l.endY ?? (l.getState_EndY && l.getState_EndY()) ?? 0,
      w: l.lineWidth ?? (l.getState_LineWidth && l.getState_LineWidth()) ?? 10
    })),
    vias: (vias || []).map(v => ({
      net: v.net ?? (v.getState_Net && v.getState_Net()) ?? '',
      x: v.x ?? (v.getState_X && v.getState_X()) ?? 0,
      y: v.y ?? (v.getState_Y && v.getState_Y()) ?? 0,
      od: v.diameter ?? (v.getState_Diameter && v.getState_Diameter()) ?? 24,
      id_: v.holeDiameter ?? (v.getState_HoleDiameter && v.getState_HoleDiameter()) ?? 12
    })),
    pours: (pours || []).map(p => ({
      net: p.net ?? (p.getState_Net && p.getState_Net()) ?? '',
      layer: p.layer ?? (p.getState_Layer && p.getState_Layer()) ?? 1
    })),
    teardrops,
    drc
  }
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
  const args = process.argv.slice(2)
  const mode = args[0]
  const actions = { info: inspect, drc: inspectDrc, netlist: inspectNetlist, dump: inspectDump }
  let action = 'info', portArg = args[1]
  if (args[1] && Object.hasOwn(actions, args[1])) {
    action = args[1]
    portArg = args[2]
  }
  const port = portArg ?? String(mode === 'web' ? WEB_PORT : DESKTOP_PORT)
  try {
    if (!['web','desktop'].includes(mode) || !/^\d{1,5}$/.test(port) || +port < 1 || +port > 65535)
      throw Error('Usage: node connect.mjs web|desktop [info|drc|netlist|dump] [port]')
    const value = await (mode === 'web' ? web : desktop)('http://127.0.0.1:' + port, actions[action].toString())
    if (action === 'info') {
      if (!Number.isInteger(value?.documentType)) throw Error('Unexpected EDA response')
      console.log(JSON.stringify(value,['documentType','components','lines','vias'],2))
    } else {
      console.log(JSON.stringify(value,null,2))
    }
  } catch (err) {
    console.error(err.message)
    process.exitCode = 1
  }
}
