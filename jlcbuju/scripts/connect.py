"""连接嘉立创EDA专业版：看有哪些窗口 → 选定目标工程并锁住 → 其他脚本就都对着它干活。

用法：
  python connect.py list                      # 列出能连的窗口（桌面客户端 + 网页端 / 扩展桥接）
  python connect.py use [--name 工程名] [--session ID | --window ID] [--work _work]
                                              # 选定一个窗口，写 <work>/connection.json；只有一个时不用给参数
  python connect.py open 工程.eprj3 [--hidden]  # 用桌面客户端打开一个本地工程并锁定
  python connect.py web [--browser edge|chrome] [--daily]
                                              # 启动网页端通道：默认开一个独立配置的浏览器窗口，登录一次后以后都记得
  python connect.py check                     # 核对现在锁定的工程和打开的文档
  python connect.py stop                      # 关掉 connect.py web 启动的后台进程

桌面客户端 V4.1.70 以上自带命令行，装好客户端、打开工程就能连，不用装扩展。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import edabridge

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "jlcbuju"
EDITOR = "https://pro.lceda.cn/editor"
WEB_PORT, PROXY_PORT = 49620, 3457


def windows():
    """[{channel, id, url, title, project}]。读不到工程信息的窗口（开始页、正在加载）project 为 None。"""
    out = []
    if edabridge.find_cli():
        try:
            for s in edabridge.cli_sessions():
                out.append({"channel": "cli", "session": s["sessionId"], "title": s.get("title") or "", "origin": s.get("origin")})
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
            print("（桌面客户端命令行暂时用不了：%s）" % str(e)[:160], file=sys.stderr)
    for url, h in edabridge.bridges():
        try:
            ws = edabridge._get(url + "/eda-windows", timeout=5).get("windows", [])
        except Exception:
            ws = []
        for w in ws:
            if w.get("connected"):
                out.append({"channel": "bridge", "url": url, "windowId": w["windowId"], "title": w.get("title") or ""})
    for w in out:
        edabridge.CONN = {k: w[k] for k in ("channel", "session", "url", "windowId") if k in w}
        edabridge._BASE = None
        try:
            w["project"] = edabridge._raw(edabridge.JS_PROJECT, 20)
        except Exception:
            w["project"] = None
    edabridge.CONN, edabridge._BASE = {}, None
    return out


def show(ws):
    if not ws:
        print("没有找到能连的窗口。桌面端：打开嘉立创EDA专业版并打开工程；网页端：python connect.py web")
    for i, w in enumerate(ws, 1):
        p = w["project"]
        print("%d. [%s] 工程：%s   窗口：%s" % (i, "桌面命令行" if w["channel"] == "cli" else "桥接/网页", p["name"] if p else "（没打开工程）", w["title"][:60]))
        print("     %s" % ("--session " + w["session"] if w["channel"] == "cli" else "--window " + w["windowId"]))


def lock(w, work):
    conn = {k: w[k] for k in ("channel", "session", "url", "windowId", "project") if w.get(k)}
    if w["channel"] == "cli":
        conn["cli"] = edabridge.find_cli()
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    (work / "connection.json").write_text(json.dumps(conn, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已锁定工程「%s」→ %s" % (w["project"]["name"], work / "connection.json"))
    print("之后的脚本都只对这个工程操作；换工程请重新 use。")


def use(a):
    ws = [w for w in windows() if w["project"]]
    pick = [w for w in ws if (not a.session or w.get("session") == a.session) and (not a.window or w.get("windowId") == a.window)
            and (not a.name or a.name.lower() in w["project"]["name"].lower())]
    exact = [w for w in pick if a.name and w["project"]["name"].lower() == a.name.lower()]
    pick = exact or pick
    # 同一个窗口可能同时出现在两条通道里：优先命令行
    if len({w["project"]["uuid"] for w in pick}) == 1 and len(pick) > 1:
        first = [w for w in pick if w["channel"] == "cli"]
        pick = first if len(first) == 1 else pick
    if len(pick) != 1:
        show(ws)
        raise SystemExit("需要正好选中一个窗口，现在符合的有 %d 个：用 --name、--session 或 --window 指定" % len(pick))
    lock(pick[0], a.work)


def open_project(a):
    path = Path(a.path).resolve(strict=True)
    for s in edabridge.cli_sessions():
        if s.get("path") and Path(s["path"]).resolve() == path:
            sid = s["sessionId"]
            break
    else:
        sid = edabridge.cli("open", "--path", path.as_posix(), *(["--headless", "true"] if a.hidden else []), timeout=180)["sessionId"]
    edabridge.CONN = {"channel": "cli", "session": sid}
    for _ in range(30):
        try:
            p = edabridge._raw(edabridge.JS_PROJECT, 30)
        except RuntimeError:
            p = None
        if p:
            return lock({"channel": "cli", "session": sid, "project": p, "title": ""}, a.work)
        time.sleep(2)
    raise SystemExit("工程没有打开成功，会话 %s" % sid)


# ---------------- 网页端 ----------------
def spawn(name, args):
    STATE.mkdir(parents=True, exist_ok=True)
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    with open(STATE / (name + ".log"), "wb") as log:
        p = subprocess.Popen([str(x) for x in args], stdout=log, stderr=log, stdin=subprocess.DEVNULL, creationflags=flags,
                             start_new_session=os.name != "nt")
    pids = load_pids()
    pids[name] = p.pid
    (STATE / "pids.json").write_text(json.dumps(pids), encoding="utf-8")
    return p


def load_pids():
    try:
        return json.loads((STATE / "pids.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def find_browser(kind):
    env = os.environ
    names = {"edge": ("Microsoft/Edge/Application/msedge.exe", "msedge", "microsoft-edge"),
             "chrome": ("Google/Chrome/Application/chrome.exe", "chrome", "google-chrome")}[kind]
    for root in (env.get("ProgramFiles(x86)"), env.get("ProgramFiles"), env.get("LOCALAPPDATA")):
        if root and (Path(root) / names[0]).is_file():
            return str(Path(root) / names[0])
    return next((p for p in map(shutil.which, names[1:]) if p), None)


def http(url, timeout=3):
    try:
        return edabridge._get(url, timeout)
    except Exception:
        return None


def running(pid):
    """进程还在不在。"""
    if os.name == "nt":
        q = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="ignore").stdout
        return '"%d"' % pid in q
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def debug_port_alive(port_file):
    """独立浏览器是不是已经开着：端口文件在，而且端口有回应。"""
    try:
        port = int(port_file.read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return False
    return http("http://127.0.0.1:%d/json/version" % port) is not None


def web(a):
    node = shutil.which("node")
    if not node:
        raise SystemExit("网页端通道需要 Node.js 22 以上：https://nodejs.org/")
    proxy, bridge = "http://127.0.0.1:%d" % PROXY_PORT, "http://127.0.0.1:%d" % WEB_PORT
    extra = []
    if not a.daily:
        profile = STATE / ("browser-" + a.browser)
        port_file = profile / "DevToolsActivePort"
        if not debug_port_alive(port_file):
            exe = find_browser(a.browser)
            if not exe:
                raise SystemExit("找不到浏览器 %s，换 --browser chrome 或 edge" % a.browser)
            port_file.unlink(missing_ok=True)
            spawn("browser", [exe, "--remote-debugging-port=0", "--user-data-dir=" + str(profile), "--no-first-run", EDITOR])
            for _ in range(30):
                if port_file.exists():
                    break
                time.sleep(0.5)
            else:
                raise SystemExit("浏览器没有开启调试端口（可能被系统策略禁止）。可改用桌面客户端")
        extra = ["--devtools-file", port_file]
    if http(proxy + "/health") is None:
        spawn("proxy", [node, HERE / "web_cdp_proxy.mjs", "--browser", a.browser, "--port", PROXY_PORT, *extra])
    else:
        http(proxy + "/reconnect")
    if (http(bridge + "/health") or {}).get("transport") != "pure-cdp":
        spawn("adapter", [node, HERE / "web_cdp_adapter.mjs", "--port", WEB_PORT, "--cdp", proxy])
    end = time.time() + a.wait
    while time.time() < end:
        h = http(bridge + "/health") or {}
        if h.get("edaConnected"):
            print("网页端已连上。在那个浏览器窗口里登录并打开目标工程，然后运行 connect.py use")
            return
        time.sleep(1)
    print("后台进程已启动，但还没看到嘉立创编辑页。" + ("在日常浏览器里打开远程调试（edge://inspect/#devices），出现提示时点允许，" if a.daily else "")
          + "打开 %s 后运行 connect.py list。日志在 %s" % (EDITOR, STATE))


def stop():
    pids = load_pids()
    left = []
    # 先请独立浏览器自己退出，登录状态才能存好；然后才停两个后台进程
    if pids.get("browser") and running(pids["browser"]):
        try:
            edabridge._post("http://127.0.0.1:%d/close-browser" % PROXY_PORT, {}, 10)
        except Exception:
            pass                       # 没响应就走下面的强制结束
    for name in ("browser", "adapter", "proxy"):
        pid = pids.pop(name, None)
        if not pid:
            continue
        for _ in range(16 if name == "browser" else 0):
            if not running(pid):
                break
            time.sleep(0.5)
        if running(pid):
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
            else:
                os.kill(pid, 15)
            time.sleep(0.8)
        if running(pid):
            left.append("%s（进程 %d）" % (name, pid))
            pids[name] = pid
        else:
            print("已停止", {"browser": "独立浏览器", "adapter": "网页通道", "proxy": "浏览器代理"}[name])
    if STATE.exists():
        (STATE / "pids.json").write_text(json.dumps(pids), encoding="utf-8")
    if left:
        raise SystemExit("没能停掉：%s，请在任务管理器里结束" % "、".join(left))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default="_work", help="工作目录（默认 ./_work）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    s = sub.add_parser("use")
    s.add_argument("--name"); s.add_argument("--session"); s.add_argument("--window")
    s = sub.add_parser("open")
    s.add_argument("path"); s.add_argument("--hidden", action="store_true", help="不显示窗口")
    s = sub.add_parser("web")
    s.add_argument("--browser", choices=["edge", "chrome"], default="edge")
    s.add_argument("--daily", action="store_true", help="连日常浏览器（要自己先打开远程调试），默认用独立配置")
    s.add_argument("--wait", type=int, default=40)
    sub.add_parser("check")
    sub.add_parser("stop")
    a = ap.parse_args()
    if a.cmd == "list":
        show(windows())
    elif a.cmd == "use":
        use(a)
    elif a.cmd == "open":
        open_project(a)
    elif a.cmd == "web":
        web(a)
    elif a.cmd == "stop":
        stop()
    else:
        edabridge.configure(a.work)
        h = edabridge.health()
        d = h.get("document") or {}
        print("通道 %s；工程「%s」；当前文档 %s" % (h["channel"], (h.get("project") or {}).get("name"),
              {1: "原理图页", 3: "PCB"}.get(d.get("documentType"), "其他（documentType=%s）" % d.get("documentType"))))
        if not h.get("locked"):
            print("还没锁定工程：写入前先 connect.py use")


if __name__ == "__main__":
    main()
