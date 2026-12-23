/**
 * 网页端通道 · 第一段：保持一条到浏览器的调试连接（CDP），只对嘉立创EDA专业版编辑页开放。
 * 平时由 connect.py web 启动，不用手动运行。思路参考 web-access 的 cdp-proxy（MIT，见 NOTICE）。
 *
 * Persistent Browser CDP Proxy for EasyEDA Pro Web (pro.lceda.cn)
 *
 * Reads the active browser's DevToolsActivePort (Edge or Chrome) instead of hardcoding port 9222,
 * maintains a single persistent WebSocket session so the browser only prompts "Allow Remote Debugging" once.
 *
 * Usage:
 *   node web_cdp_proxy.mjs [--browser edge|chrome] [--port 3457] [--devtools-file <path>]
 *
 * Endpoints (127.0.0.1:<port>):
 *   GET  /health
 *   GET  /reconnect
 *   GET  /targets
 *   POST /close-browser                       (only for the dedicated profile opened by connect.py)
 *   POST /eval?target=<id>&timeoutMs=<ms>      (body: JS expression; awaitPromise + returnByValue)
 *   POST /clickxy?target=<id>                  (body: {"x":..,"y":..,"button":"left|right","clickCount":1})
 *   POST /hoverxy?target=<id>                  (body: {"x":..,"y":..})
 *   POST /key?target=<id>                      (body: {"key":"Escape","code":"Escape","windowsVirtualKeyCode":27})
 *   GET  /screenshot?target=<id>&file=<path>   (optional file path; returns PNG base64 bytes count)
 */

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

function parseArgs(argv) {
  const out = { browser: 'edge', port: 3457, devtoolsFile: '' };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--browser' && argv[i + 1]) out.browser = argv[++i].toLowerCase();
    else if (a === '--port' && argv[i + 1]) out.port = Number(argv[++i]);
    else if (a === '--devtools-file' && argv[i + 1]) out.devtoolsFile = argv[++i];
  }
  return out;
}

const ARGS = parseArgs(process.argv);
const PORT = Number(process.env.CDP_PROXY_PORT || ARGS.port || 3457);

function resolveDevToolsFile() {
  if (ARGS.devtoolsFile || process.env.DEVTOOLS_ACTIVE_PORT) {
    return ARGS.devtoolsFile || process.env.DEVTOOLS_ACTIVE_PORT;
  }
  const localAppData = process.env.LOCALAPPDATA || '';
  if (ARGS.browser === 'chrome') {
    return path.join(localAppData, 'Google', 'Chrome', 'User Data', 'DevToolsActivePort');
  }
  return path.join(localAppData, 'Microsoft', 'Edge', 'User Data', 'DevToolsActivePort');
}

const DEVTOOLS_FILE = resolveDevToolsFile();

let ws = null;
let connected = false;
let seq = 1;
const pending = new Map();
const sessions = new Map();
const EDITOR_RE = /^https:\/\/pro\.(lceda\.cn|easyeda\.com)\/editor/i;

// 只接受本机脚本发来的请求。浏览器里的网页访问本机端口时会带 Origin 或 Sec-Fetch-Site，一律拒绝，
// 否则随便一个网站都能借这个端口在编辑器里执行代码；再核对 Host，挡住域名重绑定。
function isLocalScript(req) {
  if (req.headers.origin || (req.headers['sec-fetch-site'] && req.headers['sec-fetch-site'] !== 'none')) return false;
  return [`127.0.0.1:${PORT}`, `localhost:${PORT}`].includes(req.headers.host);
}

function readWsUrl() {
  if (!fs.existsSync(DEVTOOLS_FILE)) {
    throw new Error(`DevToolsActivePort not found: ${DEVTOOLS_FILE} (ensure browser remote debugging is enabled)`);
  }
  const lines = fs.readFileSync(DEVTOOLS_FILE, 'utf8').trim().split(/\r?\n/);
  if (lines.length < 2) {
    throw new Error(`Invalid DevToolsActivePort format: ${DEVTOOLS_FILE}`);
  }
  return `ws://127.0.0.1:${lines[0]}${lines[1]}`;
}

function connectBrowser() {
  if (ws && (ws.readyState === 0 || ws.readyState === 1)) return;
  let wsUrl;
  try {
    wsUrl = readWsUrl();
  } catch (e) {
    console.error(`[WebCDP] ${e.message}`);
    return;
  }
  console.log(`[WebCDP] Connecting (${ARGS.browser}):`, wsUrl);
  ws = new WebSocket(wsUrl);
  ws.onopen = () => {
    connected = true;
    console.log(`[WebCDP] Connected (${ARGS.browser})`);
  };
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data.toString());
    if (m.id && pending.has(m.id)) {
      const { resolve, reject, timer } = pending.get(m.id);
      clearTimeout(timer);
      pending.delete(m.id);
      if (m.error) reject(new Error(JSON.stringify(m.error)));
      else resolve(m.result);
    }
  };
  ws.onerror = (e) => {
    console.error('[WebCDP] Error:', e.message || e);
  };
  ws.onclose = (e) => {
    connected = false;
    sessions.clear();
    for (const [, p] of pending) {
      clearTimeout(p.timer);
      p.reject(new Error(`CDP socket closed (${e.code})`));
    }
    pending.clear();
    console.log('[WebCDP] Closed:', e.code, e.reason);
  };
}

function cdp(method, params = {}, sessionId = null, timeoutMs = 30000) {
  return new Promise((resolve, reject) => {
    if (!ws || ws.readyState !== 1) return reject(new Error('Browser CDP not connected'));
    const id = seq++;
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`CDP timeout (${timeoutMs}ms): ${method}`));
    }, timeoutMs);
    pending.set(id, { resolve, reject, timer });
    const msg = { id, method, params };
    if (sessionId) msg.sessionId = sessionId;
    ws.send(JSON.stringify(msg));
  });
}

async function editorPages() {
  const r = await cdp('Target.getTargets');
  return r.targetInfos.filter((t) => t.type === 'page' && EDITOR_RE.test(t.url || ''));
}

async function ensureSession(targetId) {
  if (!targetId) throw new Error('Missing query parameter: target');
  // 每次都核对：标签页可能已经跳到别的网站
  if (!(await editorPages()).some((t) => t.targetId === targetId)) {
    sessions.delete(targetId);
    throw new Error('Target is not an EasyEDA Pro editor page');
  }
  if (sessions.has(targetId)) return sessions.get(targetId);
  const { sessionId } = await cdp('Target.attachToTarget', { targetId, flatten: true });
  sessions.set(targetId, sessionId);
  return sessionId;
}

async function readBody(req) {
  let body = '';
  for await (const ch of req) body += ch;
  return body;
}

const server = http.createServer(async (req, res) => {
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  if (!isLocalScript(req)) {
    res.statusCode = 403;
    return res.end(JSON.stringify({ ok: false, error: 'Local scripts only' }));
  }
  try {
    const u = new URL(req.url, `http://127.0.0.1:${PORT}`);
    if (u.pathname === '/health') {
      return res.end(JSON.stringify({
        ok: true,
        browser: ARGS.browser,
        devtoolsFile: DEVTOOLS_FILE,
        connected,
        sessions: sessions.size,
      }));
    }
    if (u.pathname === '/reconnect') {
      connectBrowser();
      return res.end(JSON.stringify({ ok: true, connecting: true }));
    }
    if (!connected) {
      res.statusCode = 503;
      return res.end(JSON.stringify({
        ok: false,
        error: `Browser CDP (${ARGS.browser}) not connected; enable remote debugging and approve prompt in browser`,
      }));
    }
    if (u.pathname === '/close-browser' && req.method === 'POST') {
      // 只关 connect.py 开的独立浏览器，绝不关日常浏览器
      if (!ARGS.devtoolsFile) throw new Error('Only the dedicated browser can be closed');
      await cdp('Browser.close', {}, null, 8000);
      return res.end(JSON.stringify({ ok: true }));
    }
    if (u.pathname === '/targets') {
      return res.end(JSON.stringify(await editorPages()));
    }
    const target = u.searchParams.get('target');
    if (u.pathname === '/eval' && req.method === 'POST') {
      const body = await readBody(req);
      const timeoutMs = Math.max(5000, Math.min(Number(u.searchParams.get('timeoutMs') || 60000), 300000));
      const sid = await ensureSession(target);
      try {
        const r = await cdp(
          'Runtime.evaluate',
          { expression: body, awaitPromise: true, returnByValue: true },
          sid,
          timeoutMs
        );
        return res.end(JSON.stringify(r));
      } catch (e) {
        if (String(e).includes('Session with given id not found') || String(e).includes('No target with given id')) {
          sessions.delete(target);
        }
        throw e;
      }
    }
    if (u.pathname === '/clickxy' && req.method === 'POST') {
      const { x, y, button = 'left', clickCount = 1, activate = true } = JSON.parse(await readBody(req));
      const sid = await ensureSession(target);
      if (activate) await cdp('Target.activateTarget', { targetId: target });
      await cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none' }, sid);
      await cdp('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button, clickCount }, sid);
      await cdp('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button, clickCount }, sid);
      return res.end(JSON.stringify({ ok: true, x, y, button, clickCount }));
    }
    if (u.pathname === '/hoverxy' && req.method === 'POST') {
      const { x, y } = JSON.parse(await readBody(req));
      const sid = await ensureSession(target);
      await cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none' }, sid);
      return res.end(JSON.stringify({ ok: true, x, y }));
    }
    if (u.pathname === '/key' && req.method === 'POST') {
      const { key, code, windowsVirtualKeyCode = 0, modifiers = 0 } = JSON.parse(await readBody(req));
      const sid = await ensureSession(target);
      await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key, code, windowsVirtualKeyCode, modifiers }, sid);
      await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key, code, windowsVirtualKeyCode, modifiers }, sid);
      return res.end(JSON.stringify({ ok: true, key }));
    }
    if (u.pathname === '/screenshot') {
      const file = u.searchParams.get('file');
      const sid = await ensureSession(target);
      const r = await cdp('Page.captureScreenshot', { format: 'png' }, sid, 30000);
      if (file) fs.writeFileSync(file, Buffer.from(r.data, 'base64'));
      return res.end(JSON.stringify({ ok: true, file: file || null, bytes: r.data.length }));
    }
    res.statusCode = 404;
    res.end(JSON.stringify({ error: 'not found' }));
  } catch (e) {
    res.statusCode = 500;
    res.end(JSON.stringify({ error: String(e) }));
  }
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`[WebCDP] Proxy listening on http://127.0.0.1:${PORT} (browser=${ARGS.browser})`);
  connectBrowser();
});
