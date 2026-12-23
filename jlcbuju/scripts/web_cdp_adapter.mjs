/**
 * 网页端通道 · 第二段：对上提供和桥接服务相同的接口（49620 端口），对下调用 web_cdp_proxy。
 * 平时由 connect.py web 启动，不用手动运行。网页端自带 window._EXTAPI_ROOT_，不需要装任何扩展。
 *
 * Pure Browser CDP / Frontend Automation Adapter for EasyEDA Pro Web (pro.lceda.cn)
 *
 * Connects ONLY to local `web_cdp_proxy.mjs` (default http://127.0.0.1:3457) over Chrome DevTools Protocol.
 * Zero EasyEDA `.eext` extension required: executes `eda.*` APIs via EasyEDA web's native `window._EXTAPI_ROOT_`
 * (119 namespaces available even on cold reload with zero third-party extensions installed).
 *
 * Usage:
 *   node web_cdp_adapter.mjs [--port 49620] [--cdp http://127.0.0.1:3457] [--project <projectUuid>] [--target <targetId>]
 *
 * Exposes:
 *   - Full `edabridge.py`-compatible API:
 *       GET  /health
 *       GET  /eda-windows
 *       POST /eda-windows/select
 *       POST /execute            (runs async JS with native `eda = window._EXTAPI_ROOT_`, blocks place*Order)
 *   - Pure CDP Frontend Automation endpoints (for non-API dialogs such as Teardrop / Edit Footprint):
 *       GET  /cdp/targets
 *       POST /cdp/eval
 *       POST /cdp/clickxy
 *       POST /cdp/hoverxy
 *       POST /cdp/key
 *       GET  /cdp/screenshot?file=...
 */

import http from 'node:http';

function parseArgs(argv) {
  const out = { port: 49620, cdp: 'http://127.0.0.1:3457', target: '', project: '' };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--port' && argv[i + 1]) out.port = Number(argv[++i]);
    else if (a === '--cdp' && argv[i + 1]) out.cdp = argv[++i];
    else if (a === '--target' && argv[i + 1]) out.target = argv[++i];
    else if (a === '--project' && argv[i + 1]) out.project = argv[++i];
  }
  return out;
}

const ARGS = parseArgs(process.argv);
const PORT = Number(process.env.PORT || ARGS.port || 49620);
const CDP_PROXY = (process.env.CDP_PROXY || ARGS.cdp || 'http://127.0.0.1:3457').replace(/\/+$/, '');
const PREFERRED_TARGET = process.env.PREFERRED_TARGET || ARGS.target || '';
const PREFERRED_URL_HINT = process.env.PREFERRED_URL_HINT || ARGS.project || '';

// Safety guard: never allow EasyEDA order-placement APIs
const FORBIDDEN_ORDER_RE = /\bplace\w*Order\b/i;

let activeWindowId = null;

// 只接受本机脚本发来的请求。浏览器里的网页访问本机端口时会带 Origin 或 Sec-Fetch-Site，一律拒绝，
// 否则随便一个网站都能借这个端口在编辑器里执行代码；再核对 Host，挡住域名重绑定。
function isLocalScript(req) {
  if (req.headers.origin || (req.headers['sec-fetch-site'] && req.headers['sec-fetch-site'] !== 'none')) return false;
  return [`127.0.0.1:${PORT}`, `localhost:${PORT}`].includes(req.headers.host);
}

function httpRequest(urlStr, { method = 'GET', body = null, headers = {}, timeoutMs = 65000 } = {}) {
  return new Promise((resolve, reject) => {
    const u = new URL(urlStr);
    const req = http.request(
      {
        hostname: u.hostname,
        port: u.port,
        path: u.pathname + u.search,
        method,
        headers,
        timeout: timeoutMs,
      },
      (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          resolve({ status: res.statusCode || 0, text: Buffer.concat(chunks).toString('utf8') });
        });
      }
    );
    req.on('timeout', () => req.destroy(new Error(`HTTP timeout (${timeoutMs}ms): ${method} ${urlStr}`)));
    req.on('error', reject);
    if (body !== null && body !== undefined) req.write(body);
    req.end();
  });
}

async function getCdpHealth() {
  try {
    const r = await httpRequest(`${CDP_PROXY}/health`, { timeoutMs: 3000 });
    return JSON.parse(r.text);
  } catch (e) {
    return { ok: false, connected: false, error: String(e) };
  }
}

async function listEdaWindows() {
  const r = await httpRequest(`${CDP_PROXY}/targets`, { timeoutMs: 5000 });
  if (r.status !== 200) throw new Error(`CDP proxy /targets HTTP ${r.status}: ${r.text}`);
  const targets = JSON.parse(r.text);
  const edaPages = targets.filter(
    (t) => t.type === 'page' && typeof t.url === 'string' && /pro\.(lceda\.cn|easyeda\.com)\/editor/i.test(t.url)
  );

  if (!activeWindowId || !edaPages.some((t) => t.targetId === activeWindowId)) {
    const byId = PREFERRED_TARGET ? edaPages.find((t) => t.targetId === PREFERRED_TARGET) : null;
    const byUrl = PREFERRED_URL_HINT ? edaPages.find((t) => t.url.includes(PREFERRED_URL_HINT)) : null;
    const pick = byId || byUrl || (edaPages.length === 1 ? edaPages[0] : null) || edaPages[0] || null;
    activeWindowId = pick ? pick.targetId : null;
  }

  return edaPages.map((t) => ({
    windowId: t.targetId,
    title: t.title || '',
    url: t.url || '',
    connected: true,
    active: t.targetId === activeWindowId,
    transport: 'pure-cdp',
  }));
}

async function cdpEvalRaw(targetId, expression, timeoutMs = 60000) {
  const qs = `target=${encodeURIComponent(targetId)}&timeoutMs=${encodeURIComponent(timeoutMs)}`;
  const r = await httpRequest(`${CDP_PROXY}/eval?${qs}`, {
    method: 'POST',
    body: expression,
    headers: { 'Content-Type': 'text/plain; charset=utf-8' },
    timeoutMs: timeoutMs + 5000,
  });
  if (r.status !== 200) throw new Error(`CDP /eval HTTP ${r.status}: ${r.text}`);
  return JSON.parse(r.text);
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => {
      const text = Buffer.concat(chunks).toString('utf8').trim();
      if (!text) return resolve({});
      try {
        resolve(JSON.parse(text));
      } catch (e) {
        reject(new Error(`Invalid JSON body: ${e.message}`));
      }
    });
    req.on('error', reject);
  });
}

function sendJson(res, status, obj) {
  res.statusCode = status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.end(JSON.stringify(obj));
}

const server = http.createServer(async (req, res) => {
  if (!isLocalScript(req)) return sendJson(res, 403, { success: false, error: 'Local scripts only' });
  try {
    const u = new URL(req.url, `http://127.0.0.1:${PORT}`);

    if (u.pathname === '/health' && req.method === 'GET') {
      const cdpH = await getCdpHealth();
      let windows = [];
      if (cdpH.connected) {
        try {
          windows = await listEdaWindows();
        } catch (_) {
          windows = [];
        }
      }
      const activeWin = windows.find((w) => w.windowId === activeWindowId) || null;
      return sendJson(res, 200, {
        service: 'easyeda-bridge',
        status: 'ok',
        transport: 'pure-cdp',
        extensionRequired: false,
        cdpProxy: CDP_PROXY,
        cdpConnected: Boolean(cdpH.connected),
        edaConnected: Boolean(cdpH.connected && windows.length > 0),
        edaWindowCount: windows.length,
        activeWindowId,
        activeWindowTitle: activeWin ? activeWin.title : null,
        activeWindowUrl: activeWin ? activeWin.url : null,
      });
    }

    if (u.pathname === '/eda-windows' && req.method === 'GET') {
      const windows = await listEdaWindows();
      return sendJson(res, 200, { activeWindowId, transport: 'pure-cdp', windows });
    }

    if (u.pathname === '/eda-windows/select' && req.method === 'POST') {
      const body = await readJsonBody(req);
      const wid = body.windowId;
      const windows = await listEdaWindows();
      const found = windows.find((w) => w.windowId === wid);
      if (!found) {
        return sendJson(res, 404, { success: false, error: `Window ${wid} not found`, windows });
      }
      activeWindowId = found.windowId;
      return sendJson(res, 200, { success: true, activeWindowId, window: found });
    }

    if (u.pathname === '/execute' && req.method === 'POST') {
      const body = await readJsonBody(req);
      const code = body.code;
      if (typeof code !== 'string') {
        return sendJson(res, 400, { success: false, error: 'Missing string field: code' });
      }
      if (FORBIDDEN_ORDER_RE.test(code)) {
        return sendJson(res, 403, { success: false, error: 'Blocked: order-placement APIs (place*Order) are forbidden' });
      }
      const windows = await listEdaWindows();
      const targetId = body.windowId || activeWindowId;
      if (!targetId || !windows.some((w) => w.windowId === targetId)) {
        return sendJson(res, 503, { success: false, error: 'No connected EasyEDA editor tab found via pure CDP' });
      }

      const timeoutMs = Math.max(5000, Math.min(Number(body.timeoutMs || 60000), 300000));
      const wrappedExpr = `(async () => {
  const eda = window._EXTAPI_ROOT_;
  if (!eda) {
    throw new Error('window._EXTAPI_ROOT_ is unavailable (EasyEDA web editor may still be loading)');
  }
  const __res = await (async () => {
${code}
  })();
  if (__res === undefined) return null;
  if (__res === null || typeof __res !== 'object') return __res;
  try {
    return JSON.parse(JSON.stringify(__res));
  } catch (_) {
    return __res;
  }
})()`;

      const evalOut = await cdpEvalRaw(targetId, wrappedExpr, timeoutMs);
      if (evalOut.exceptionDetails) {
        const desc =
          evalOut.exceptionDetails.exception?.description ||
          evalOut.exceptionDetails.exception?.value ||
          evalOut.exceptionDetails.text ||
          JSON.stringify(evalOut.exceptionDetails);
        return sendJson(res, 500, { success: false, error: String(desc) });
      }
      const val =
        evalOut.result && Object.prototype.hasOwnProperty.call(evalOut.result, 'value')
          ? evalOut.result.value
          : null;
      return sendJson(res, 200, { success: true, result: val });
    }

    // --- Pure CDP Frontend Automation endpoints ---
    if (u.pathname === '/cdp/targets' && req.method === 'GET') {
      const r = await httpRequest(`${CDP_PROXY}/targets`, { timeoutMs: 5000 });
      res.statusCode = r.status;
      res.setHeader('Content-Type', 'application/json; charset=utf-8');
      return res.end(r.text);
    }

    if (u.pathname === '/cdp/eval' && req.method === 'POST') {
      const body = await readJsonBody(req);
      await listEdaWindows();
      const targetId = body.windowId || activeWindowId;
      if (!targetId) return sendJson(res, 503, { success: false, error: 'No active EasyEDA CDP target' });
      const evalOut = await cdpEvalRaw(targetId, String(body.expression || ''), Number(body.timeoutMs || 60000));
      if (evalOut.exceptionDetails) {
        const desc =
          evalOut.exceptionDetails.exception?.description ||
          evalOut.exceptionDetails.text ||
          JSON.stringify(evalOut.exceptionDetails);
        return sendJson(res, 500, { success: false, error: String(desc) });
      }
      return sendJson(res, 200, { success: true, result: evalOut.result?.value ?? null });
    }

    if ((u.pathname === '/cdp/clickxy' || u.pathname === '/cdp/hoverxy' || u.pathname === '/cdp/key') && req.method === 'POST') {
      const body = await readJsonBody(req);
      await listEdaWindows();
      const targetId = body.windowId || activeWindowId;
      if (!targetId) return sendJson(res, 503, { success: false, error: 'No active EasyEDA CDP target' });
      const sub = u.pathname.replace(/^\/cdp/, '');
      const r = await httpRequest(`${CDP_PROXY}${sub}?target=${encodeURIComponent(targetId)}`, {
        method: 'POST',
        body: JSON.stringify(body),
        headers: { 'Content-Type': 'application/json' },
        timeoutMs: 15000,
      });
      res.statusCode = r.status;
      res.setHeader('Content-Type', 'application/json; charset=utf-8');
      return res.end(r.text);
    }

    if (u.pathname === '/cdp/screenshot' && req.method === 'GET') {
      await listEdaWindows();
      const targetId = u.searchParams.get('windowId') || activeWindowId;
      const file = u.searchParams.get('file') || '';
      if (!targetId) return sendJson(res, 503, { success: false, error: 'No active EasyEDA CDP target' });
      const qs = `target=${encodeURIComponent(targetId)}` + (file ? `&file=${encodeURIComponent(file)}` : '');
      const r = await httpRequest(`${CDP_PROXY}/screenshot?${qs}`, { timeoutMs: 25000 });
      res.statusCode = r.status;
      res.setHeader('Content-Type', 'application/json; charset=utf-8');
      return res.end(r.text);
    }

    return sendJson(res, 404, { success: false, error: `Not found: ${req.method} ${u.pathname}` });
  } catch (e) {
    return sendJson(res, 500, { success: false, error: String(e?.message || e) });
  }
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`[PureCDP-EDA] Adapter listening on http://127.0.0.1:${PORT} -> CDP proxy ${CDP_PROXY}`);
});
