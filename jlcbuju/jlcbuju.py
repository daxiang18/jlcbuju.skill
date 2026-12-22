"""jlcbuju 统一入口。

demo 和 doctor 只在本机做离线计算和环境检查，不连接任何编辑器。
只有显式写出 setup / connect / practice 子命令时才会接触嘉立创 EDA。
"""
import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

VERSION = "0.5.0"
ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT / "scripts"
EXAMPLES = ROOT / "examples"
NODE_COMMANDS = ("connect", "practice")
PYTHON_COMMANDS = ("audit", "plan", "compare", "layout", "setup")


def has_router_deps():
    return all(importlib.util.find_spec(name) for name in ("numpy", "skimage"))


def run(script, *args):
    """Run one bundled script and return (exit code, stdout text)."""
    done = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True, encoding="utf8", errors="replace")
    return done.returncode, done.stdout, done.stderr


def expect(ok, message):
    if not ok:
        raise AssertionError(message)


def case_demo_layout(out):
    code, _, err = run("plan.py", EXAMPLES / "demo.json", out, "--layout")
    expect(code == 0, err)
    plan = json.loads((out / "plan.json").read_text(encoding="utf8"))
    expect(len(plan["centers"]) == 4 and plan["unrouted"] is None, "demo layout")
    return "4 个器件全部落位"


def case_demo_routing(out):
    code, _, err = run("plan.py", EXAMPLES / "demo.json", out)
    expect(code == 0, err)
    plan = json.loads((out / "plan.json").read_text(encoding="utf8"))
    expect(plan["unrouted"] == [] and plan["unassigned"] == ["U1.4"], "demo routing")
    return "4 个网络连通，U1.4 按设计悬空"


def case_locked(out):
    code, _, err = run("plan.py", EXAMPLES / "case-locked.json", out, "--layout")
    expect(code == 0, err)
    centers = json.loads((out / "plan.json").read_text(encoding="utf8"))["centers"]
    expect(centers["J1"] == [4, 12] and centers["J2"] == [32, 12], "locked parts moved")
    expect(centers["U1"] != [4, 12] and centers["C1"] != [32, 12], "overlap kept")
    return "J1、J2 保持锁定，U1 让位到 %s" % centers["U1"]


def case_blocked(out):
    code, _, _ = run("plan.py", EXAMPLES / "case-blocked.json", out)
    expect(code == 2, "blocked board must exit 2")
    unrouted = json.loads((out / "plan.json").read_text(encoding="utf8"))["unrouted"]
    expect("J2.1" in unrouted, "J2.1 should be unrouted")
    return "禁区隔断后如实报告未通引脚 %s" % ", ".join(sorted(unrouted))


def case_typec(out):
    code, _, err = run("plan.py", EXAMPLES / "case-typec-ldo.json", out)
    expect(code == 0, err)
    plan = json.loads((out / "plan.json").read_text(encoding="utf8"))
    expect(len(plan["centers"]) == 9 and plan["unrouted"] == [] and plan["unassigned"] == [], "typec")
    return "9 个器件、6 个网络连通，输入输出电容满足距离上限"


def case_compare(out):
    out.mkdir(parents=True)
    code, text, _ = run("compare.py", EXAMPLES / "reference.json", EXAMPLES / "fault.json")
    expect(code == 2 and len(json.loads(text)) == 4, "expected four differences")
    (out / "differences.json").write_text(text, encoding="utf8")
    code, text, _ = run("compare.py", EXAMPLES / "reference.json", EXAMPLES / "reference.json")
    expect(code == 0 and json.loads(text) == [], "identical maps must match")
    return "查出 4 处错脚，相同输入返回空表"


def case_router(out):
    if not has_router_deps():
        return None
    out.mkdir(parents=True)
    target = out / "candidate.json"
    code, _, err = run("layout.py", "route", EXAMPLES / "board-mil.json", EXAMPLES / "rules.json", target)
    expect(code == 0, err)
    plan = json.loads(target.read_text(encoding="utf8"))
    expect(plan["lines"] and len(plan["vias"]) == 5 and not plan["failed"] and len(plan["pours"]) == 2,
           "mil router")
    return "%d 段走线、%d 个回流过孔、2 块铺铜，无失败连接" % (len(plan["lines"]), len(plan["vias"]))


def case_audit(out):
    out.mkdir(parents=True)
    code, _, err = run("audit.py", EXAMPLES / "audit-demo.json", "--out", out / "audit.md", "--json", out / "audit.json")
    expect(code == 2, err or "audit demo should report issues")
    rep = json.loads((out / "audit.json").read_text(encoding="utf8"))
    expect(rep["total_issues"] >= 6, "expected audit findings")
    return "检出 %d 项问题（含重孔/板外孔/直角/断头/超宽线/DRC）" % rep["total_issues"]


CASES = [
    ("audit", "一键审板 · 10 项几何与 DRC 检查", case_audit),
    ("compare", "逐脚比对 · 采样错网与接口错脚", case_compare),
    ("router-mil", "双层 45° 布线 · 真实 mil 规划与回流过孔", case_router),
    ("typec-ldo", "布局草案 · Type-C 稳压小板", case_typec),
    ("locked", "布局草案 · 锁定接口与冲突让位", case_locked),
    ("blocked", "布局草案 · 禁区阻断如实报告", case_blocked),
    ("layout", "布局草案 · 基础示例板", case_demo_layout),
    ("routing", "布局草案 · 网格连通示例", case_demo_routing),
]


def demo(output):
    output.mkdir(parents=True, exist_ok=False)
    report = {"version": VERSION, "cases": {}, "eda_drc": "unverified"}
    failed = 0
    for key, title, check in CASES:
        try:
            note = check(output / key)
            status = "skipped" if note is None else "passed"
            note = note or "未安装 numpy 和 scikit-image，运行 setup offline --install 后再试"
        except (AssertionError, OSError, ValueError, KeyError) as error:
            status, note = "failed", str(error).strip() or type(error).__name__
            failed += 1
        report["cases"][key] = {"title": title, "status": status, "note": note}
        print("[%s] %s  %s" % ({"passed": "通过", "skipped": "跳过", "failed": "失败"}[status], title, note))
    report["passed"] = not failed
    (output / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print("结果已写入", output / "summary.json")
    print("以上均为离线计算，不代表嘉立创 EDA 的 DRC 结果。")
    return 1 if failed else 0


def doctor():
    print("jlcbuju", VERSION)
    print("Python", sys.version.split()[0], "(需要 3.10 及以上)")
    for tools, note in ((("node",), "只读接入和实验写入需要 22.4 及以上"),
                        (("lceda-pro", "easyeda-pro"), "嘉立创 EDA 专业版自带 CLI，可用 JLCEDA_CLI 指定路径"),
                        (("pwsh", "powershell"), "桌面泪滴脚本需要 PowerShell")):
        found = next((path for path in map(shutil.which, tools) if path), None)
        print(tools[0], found or "未在 PATH 中找到", "·", note)
    for library in ("numpy", "skimage"):
        found = importlib.util.find_spec(library)
        print(library, "已安装" if found else "未安装（只有 layout 实验规划需要）")
    return 0


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(
        prog="jlcbuju", description="嘉立创 EDA PCB Layout 练习助手 " + VERSION,
        epilog="demo 自检离线案例；doctor 查看环境；其余子命令原样转给 scripts 下的同名脚本。")
    parser.add_argument("--version", action="version", version="jlcbuju " + VERSION)
    parser.add_argument("command", choices=["demo", "doctor", *PYTHON_COMMANDS, *NODE_COMMANDS])
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command == "doctor":
        return doctor()
    if args.command == "demo":
        if len(args.arguments) != 1:
            parser.error("demo 需要一个尚不存在的输出目录")
        if Path(args.arguments[0]).exists():
            parser.error("输出目录已存在，请换一个新目录")
        return demo(Path(args.arguments[0]))
    if args.command in NODE_COMMANDS:
        engine = shutil.which("node")
        if not engine:
            parser.error("需要 Node.js 22.4 及以上，可先运行 setup")
        return subprocess.call([engine, str(SCRIPTS / (args.command + ".mjs")), *args.arguments])
    return subprocess.call([sys.executable, str(SCRIPTS / (args.command + ".py")), *args.arguments])


if __name__ == "__main__":
    sys.exit(main())
