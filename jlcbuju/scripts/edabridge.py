"""和运行中的嘉立创EDA专业版通信：把一段 JS（eda.* 接口）发过去执行，返回结果。其他脚本都走这里。

三种本机通道，对上层脚本完全一样，由 connect.py 选好并写进 <work>/connection.json：
  cli     桌面客户端自带命令行（V4.1.70 起），不用装任何扩展，推荐
  bridge  桥接服务 127.0.0.1:49620-49629：网页端用本技能的 web_cdp_proxy + web_cdp_adapter；
          桌面旧版本用 easyeda-api 技能的 bridge-server + Run API Gateway 扩展

用法：
    python edabridge.py --health                 # 看连的是哪个窗口、哪个工程
    python edabridge.py -e "return 1+1"          # 执行一行代码
    python edabridge.py some.js [--timeout 300]  # 执行 JS 文件
在其他脚本里：from edabridge import run; run("return await eda.pcb_PrimitiveVia.getAll();")

工程锁：connection.json 里记了目标工程，执行前会核对当前窗口是不是它，不是就停下，防止写错板子。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


def fix_console():
    """中文 Windows 控制台多是 GBK，个别符号打不出来用 ? 代替；英文系统的编码根本没有中文，改用 UTF-8。"""
    for s in (sys.stdout, sys.stderr):
        if not hasattr(s, "reconfigure"):
            continue
        try:
            "中".encode(s.encoding or "ascii")
            s.reconfigure(errors="replace")
        except (UnicodeEncodeError, LookupError):
            s.reconfigure(encoding="utf-8", errors="replace")


fix_console()

PORTS = range(49620, 49630)
DOC_TYPES = {"sch": 1, "pcb": 3}   # getCurrentDocumentInfo().documentType：1 = 原理图页，3 = PCB
CONN = {}                          # 当前连接（configure 读入）
_BASE = None
_CHECKED = False
# 绕过系统代理，避免 127.0.0.1 的请求被代理软件劫持
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def configure(work):
    """读 <work>/connection.json（connect.py use 写的）。没有就按环境变量或自动发现。"""
    global CONN, _BASE, _CHECKED
    path = Path(work) / "connection.json"
    CONN = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not CONN and os.environ.get("JLCEDA_SESSION"):
        CONN = {"channel": "cli", "session": os.environ["JLCEDA_SESSION"]}
    _BASE, _CHECKED = None, False
    return CONN


# ---------------- 通道一：客户端命令行 ----------------
def find_cli():
    """找 lceda-pro（国内版）或 easyeda-pro（海外版）。可用环境变量 JLCEDA_CLI 指定。"""
    local, prog = os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")
    cand = [CONN.get("cli"), os.environ.get("JLCEDA_CLI"), shutil.which("lceda-pro"), shutil.which("easyeda-pro")]
    for name in ("lceda-pro", "easyeda-pro"):
        cand += [os.path.join(root, *sub, name, name + ".exe") for root, sub in ((local, ("Programs",)), (prog, ())) if root]
        cand += ["/Applications/%s.app/Contents/MacOS/%s" % (name, name), "/opt/%s/%s" % (name, name)]
    return next((c for c in cand if c and os.path.isfile(c)), None)


def cli(*args, timeout=60):
    """执行一条客户端命令，返回 value。客户端可能在 JSON 前后打印提示行，取最后一行能解析的 JSON。"""
    exe = find_cli()
    if not exe:
        raise RuntimeError("找不到嘉立创EDA专业版客户端。设环境变量 JLCEDA_CLI 指向 lceda-pro.exe，或改用网页端")
    done = subprocess.run([exe, *map(str, args)], capture_output=True, timeout=timeout, creationflags=_NO_WINDOW)
    text = done.stdout.decode("utf-8", "replace")
    res = None
    for line in reversed(text.splitlines()):
        if line.strip().startswith("{"):
            try:
                res = json.loads(line)
                break
            except ValueError:
                continue
    if res is None:
        raise RuntimeError("客户端没有返回结果（需要 V4.1.70 以上）：%s" % (text.strip() or done.stderr.decode("utf-8", "replace").strip())[:300])
    if not res.get("ok"):
        err = res.get("error") or {}
        raise RuntimeError("%s: %s" % (err.get("code", "ERROR"), err.get("message", ""))[:2000])
    return res.get("value")


def cli_sessions():
    """客户端里活着的窗口：[{sessionId, origin, path, title, ...}]"""
    rows = cli("session", "list") or []
    return [r for r in rows if r.get("sessionId") and r.get("status", "alive") == "alive"]


def _run_cli(code, timeout):
    fd, path = tempfile.mkstemp(suffix=".js", prefix="jlcbuju-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        return cli("invoke", "--session", CONN["session"], "--code-file", path, "--timeout", int(timeout * 1000), timeout=timeout + 30)
    finally:
        os.unlink(path)


# ---------------- 通道二：本机桥接服务 ----------------
def _get(url, timeout=2):
    with _OPENER.open(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _post(url, data, timeout):
    req = urllib.request.Request(url, data=json.dumps(data).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with _OPENER.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def bridges():
    """正在运行的桥接服务：[(地址, health)]"""
    out = []
    for p in PORTS:
        url = "http://127.0.0.1:%d" % p
        try:
            h = _get(url + "/health", timeout=0.6)
        except Exception:
            continue
        if isinstance(h, dict) and h.get("service") == "easyeda-bridge":
            out.append((url, h))
    return out


def base():
    """正在运行且已连上 EDA 的桥接地址。"""
    global _BASE
    if _BASE:
        return _BASE
    if CONN.get("url"):
        _BASE = CONN["url"]
        return _BASE
    seen = bridges()
    for url, h in seen:
        if h.get("edaConnected"):
            _BASE = url
            return url
    if seen:
        raise RuntimeError("桥接服务在 %s 运行，但嘉立创EDA 没连上：网页端确认编辑页已打开；桌面端确认 Run API Gateway 扩展已勾选「允许外部交互」" % seen[0][0])
    raise RuntimeError("还没连接嘉立创EDA。先运行 python scripts/connect.py list 看有哪些窗口，再 connect.py use 选定一个")


def _run_bridge(code, timeout):
    # timeoutMs：导出、DRC、重铺这类慢操作要跟着放宽（部分旧版桥接写死 30 秒，见 references/connect.md）
    body = {"code": code, "timeoutMs": int(timeout * 1000)}
    if CONN.get("windowId"):
        body["windowId"] = CONN["windowId"]
    try:
        res = _post(base() + "/execute", body, timeout)
    except urllib.error.HTTPError as e:
        raise RuntimeError("HTTP %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:2000]))
    if not res.get("success", True) and "error" in res:
        raise RuntimeError(res["error"])
    return res.get("result", res)


# ---------------- 对外 ----------------
JS_PROJECT = "const p = await eda.dmt_Project.getCurrentProjectInfo(); return p ? {uuid: p.uuid, name: p.friendlyName || p.name || ''} : null;"


def _raw(code, timeout):
    return _run_cli(code, timeout) if CONN.get("channel") == "cli" else _run_bridge(code, timeout)


def run(code, timeout=120):
    """执行 JS（可用 await，最后 return 结果）。失败抛 RuntimeError。"""
    global _CHECKED
    if re.search(r"\bplace\w*Order\b", code, re.I):
        raise SystemExit("已拦下：本技能不调用下单接口，下单请在嘉立创界面里自己操作")
    want = (CONN.get("project") or {}).get("uuid")
    if want and not _CHECKED:
        now = _raw(JS_PROJECT, 60) or {}
        if now.get("uuid") != want:
            raise SystemExit("已停下：当前窗口打开的工程是「%s」，锁定的是「%s」。切回目标工程，或重新运行 connect.py use" % (now.get("name") or "无", CONN["project"].get("name")))
        _CHECKED = True
    return _raw(code, timeout)


def health():
    info = {"channel": CONN.get("channel") or "bridge（自动发现）", "locked": CONN.get("project")}
    if CONN.get("channel") == "cli":
        info["session"] = CONN["session"]
    else:
        info["url"] = base()
        info["bridge"] = _get(info["url"] + "/health")
    info["project"] = run(JS_PROJECT, 60)
    info["document"] = run("return await eda.dmt_SelectControl.getCurrentDocumentInfo();", 60)
    return info


def select_window(window_id):
    """桥接连着多个窗口时，切换活动窗口。"""
    return _post(base() + "/eda-windows/select", {"windowId": window_id}, 10)


def doc_info():
    return run("return await eda.dmt_SelectControl.getCurrentDocumentInfo();") or {}


def open_doc(uuid):
    """打开文档并等它加载完。"""
    run("const ok = await eda.dmt_EditorControl.openDocument(%s);"
        "if (eda.dmt_EditorControl.waitForDocumentReady) { try { await eda.dmt_EditorControl.waitForDocumentReady(%s, 60000); } catch (e) {} }"
        "await new Promise(r => setTimeout(r, 1500)); return !!ok;" % (json.dumps(uuid), json.dumps(uuid)), timeout=120)


def auto_window(kind=None, uuid=None):
    """桥接自动发现时，当前活动窗口不是要的文档（常见：开始页抢成了活动窗口），逐个窗口找。
    用 connect.py use 锁定过窗口或走命令行通道时不需要，直接返回 None。"""
    if CONN.get("channel") == "cli" or CONN.get("windowId"):
        return None
    try:
        ws = [w["windowId"] for w in _get(base() + "/eda-windows").get("windows", []) if w.get("connected")]
    except Exception:
        return None
    for w in ws:
        try:
            select_window(w)
            info = doc_info()
        except Exception:
            continue
        if (uuid and info.get("uuid") == uuid) or (not uuid and kind and info.get("documentType") == DOC_TYPES[kind]):
            return w
    return None


def only_doc(kind):
    """工程里只有一份 PCB（或一页原理图）时返回它的 uuid，否则 None。"""
    js = ("return (await eda.dmt_Pcb.getAllPcbsInfo() || []).map(p => p.uuid);" if kind == "pcb" else
          "return (await eda.dmt_Schematic.getAllSchematicPagesInfo() || []).map(p => p.uuid);")
    try:
        ids = run(js, 60) or []
    except RuntimeError:
        return None
    return ids[0] if len(ids) == 1 else None


def require_doc(kind, uuid=None):
    """确保当前文档是原理图页（'sch'）或 PCB（'pcb'）。给了 uuid 就打开它；没给而工程里只有一份就自动打开那份。"""
    info = doc_info()
    ok = info.get("uuid") == uuid if uuid else info.get("documentType") == DOC_TYPES[kind]
    if not ok:
        w = auto_window(kind, uuid)
        if w:
            print("（已切到 EDA 窗口 %s）" % w[:8], file=sys.stderr)
        else:
            target = uuid or only_doc(kind)
            if target:
                open_doc(target)
        info = doc_info()
    if info.get("documentType") != DOC_TYPES[kind] or (uuid and info.get("uuid") != uuid):
        raise SystemExit("当前打开的不是要操作的%s（documentType=%s, uuid=%s）。先在 EDA 里切到对应标签页，或用 --doc 传文档 uuid。"
                         % ("原理图页" if kind == "sch" else "PCB", info.get("documentType"), info.get("uuid")))
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="要执行的 .js 文件")
    ap.add_argument("-e", "--expr", help="直接执行的 JS 代码")
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--work", default="_work", help="工作目录（读里面的 connection.json）")
    ap.add_argument("--health", action="store_true")
    a = ap.parse_args()
    configure(a.work)
    if a.health:
        print(json.dumps(health(), ensure_ascii=False, indent=1))
        return
    code = a.expr if a.expr else (open(a.file, encoding="utf-8").read() if a.file else sys.stdin.read())
    print(json.dumps(run(code, a.timeout), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
