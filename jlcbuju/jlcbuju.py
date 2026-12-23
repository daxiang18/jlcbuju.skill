"""jlcbuju 统一入口。

  python jlcbuju.py doctor           看电脑上缺什么（Python 库、嘉立创客户端、Node.js）
  python jlcbuju.py demo <新目录>     不连嘉立创，用自带示例板把离线部分跑一遍，确认装好了
  python jlcbuju.py <命令> [参数]     转给 scripts 里对应的脚本，例如 connect list、audit、drc
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT / "scripts"
DEMO = ROOT / "examples" / "demo-board"
COMMANDS = {
    "connect": ("connect.py", "连接嘉立创EDA：list / use / open / web / check / stop"),
    "init": ("init_board.py", "从当前 PCB 生成 board.json 草稿"),
    "setup": ("setup_pcb.py", "规则、板框、固定坐标、禁布区、从原理图更新"),
    "place": ("place.py", "布局：init / suggest-decaps / preview / apply"),
    "topo": ("topo.py", "布线前体检：哪些线会交叉、谁挡路"),
    "dump": ("dump_pcb.py", "导出 PCB 现状"),
    "check": ("geom.py", "离线查间距和连通"),
    "drc": ("drc.py", "跑官方 DRC（--sch 查原理图）"),
    "ops": ("pcb_ops.py", "删线、找线、移器件、刷新连接、保存"),
    "pours": ("pours.py", "铺铜、孤岛、缝合孔、泪滴"),
    "silk": ("silk.py", "丝印：plan / apply / verify / pdf"),
    "sch": ("sch_tools.py", "原理图：网表、和 PCB 对拍、导出"),
    "audit": ("audit.py", "审板，出中文报告"),
    "persist": ("persist_check.py", "核对有没有真的存进文件，--reopen 关掉重开再比"),
    "render": ("render_pcb.py", "把现状或规划画成图片"),
    "compare": ("compare.py", "比对两份引脚表"),
}
LIBS = (("shapely", "几何计算，必须"), ("numpy", "自动找路和几何计算，必须"), ("PIL", "画预览图，必须（安装名 pillow）"),
        ("fitz", "导出丝印图、比对原理图 PDF 时才用，可选（安装名 pymupdf）"))


def doctor():
    sys.path.insert(0, str(SCRIPTS))
    import edabridge
    print("jlcbuju", VERSION)
    print("Python %s（需要 3.9 以上）" % sys.version.split()[0])
    missing = []
    for name, note in LIBS:
        ok = importlib.util.find_spec(name) is not None
        print("  %-8s %s · %s" % (name, "已安装" if ok else "没装", note))
        if not ok and "可选" not in note:
            missing.append(name)
    exe = edabridge.find_cli()
    print("嘉立创EDA专业版客户端：%s" % (exe or "没找到（桌面端需要；装在别处可设环境变量 JLCEDA_CLI）"))
    print("Node.js：%s" % (shutil.which("node") or "没找到（只有网页端需要，22 以上）"))
    if missing:
        print("\n缺少必须的库，运行：\n  %s -m pip install -r \"%s\"" % (sys.executable, ROOT / "requirements.txt"))
        return 1
    print("\n环境没问题。没连嘉立创也能先跑：python jlcbuju.py demo out")
    return 0


def script(name, *args, env=None):
    done = subprocess.run([sys.executable, str(name), *map(str, args)], capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8", **(env or {})})
    return done.returncode, done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")


def demo(out):
    """自带示例板走一遍离线流程：布局 → 拓扑体检 → 布线检查 → 审板 → 网表核对，再故意弄坏几处看能不能抓到。"""
    sys.path.insert(0, str(SCRIPTS))
    import boardcfg
    import geom
    import place
    import sch_tools
    import topo
    work = out / "_work"
    work.mkdir(parents=True)
    for f in ("board.json", "place_pos.json"):
        shutil.copy(DEMO / f, work / f)
    cfg = boardcfg.load(str(work / "board.json"))
    geom.configure(cfg)
    read = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    write = lambda name, d: (work / name).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    start, final = read(DEMO / "dump_start.json"), read(DEMO / "dump_final.json")
    env = {"JLCBUJU_WORK": str(work)}
    results = []

    def step(title, ok, note):
        results.append({"step": title, "ok": bool(ok), "note": note})
        print("[%s] %s：%s" % ("通过" if ok else "失败", title, note))

    before = place.check(start, cfg)
    placed = place.transform(start, read(work / "place_pos.json"))
    after = place.check(placed, cfg)
    step("布局检查", before and not after, "起始状态查出 %d 处出板或重叠，按位置表摆好后 %d 处" % (len(before), len(after)))
    write("pcb_dump.json", placed)

    fix = sorted(topo.analyze(cfg, placed, "U2")["fix"])
    step("布线前体检", fix == ["RX", "SWIO", "TX"], "提前指出会交叉的网络：%s" % "、".join(fix))

    _, log = script(DEMO / "stage_power.py", env=env)
    ok1 = "离线 DRC 违例 0" in log
    write("pcb_dump.json", read(work / "pcb_plan_power.json"))
    _, log2 = script(DEMO / "stage_signal.py", env=env)
    ok2 = "离线 DRC 违例 0" in log2
    write("pcb_dump.json", read(work / "pcb_plan_signal.json"))
    items, _, d = geom.load_items(str(work / "pcb_dump.json"))
    step("布线规划", ok1 and ok2 and not geom.connectivity(items), "%d 段线、%d 个过孔，间距冲突 0，信号和电源全部连通" % (len(d["tracks"]), len(d["vias"])))

    write("pcb_dump.json", final)
    code, log = script(SCRIPTS / "audit.py", "--work", work, "--offline")
    step("审板（离线项）", code == 0, log.strip().splitlines()[-1].split(" → ")[0] if log.strip() else "没有输出")

    r = sch_tools.vs_pcb(read(DEMO / "sch_netlist.json"), final)
    step("原理图和 PCB 逐脚核对", not (r["only_sch"] or r["only_pcb"] or r["net_name_diff"]), "%d 只引脚全部一致" % r["sch_pins"])

    broken = json.loads(json.dumps(final))
    broken["vias"].append(["bad", "GND", *[v for v in next([t[3], t[4]] for t in final["tracks"] if t[1] == "PC3")], 12, 24])
    pad = next(p for c in broken["comps"] if c["d"] == "R1" for p in c["pads"] if p[3] == "CC1")
    pad[3] = "CC2"
    broken["tracks"] = [t for t in broken["tracks"] if t[1] != "SWIO" or t[2] != 2]
    write("pcb_dump_broken.json", broken)
    items, _, _ = geom.load_items(str(work / "pcb_dump_broken.json"))
    short, split = geom.drc(items), geom.connectivity(items)
    wrong = sch_tools.vs_pcb(read(DEMO / "sch_netlist.json"), broken)["net_name_diff"]
    step("故意弄坏再查", short and "SWIO" in split and len(wrong) == 1, "短路 %d 处、断线 %s、接错的脚 %s" % (
        len(short), "、".join(sorted(split)), "、".join("%s.%s（应为 %s，实为 %s）" % (*k, a, b) for k, a, b in wrong)))

    from render_pcb import render
    render(cfg, final, str(out / "demo.png"), S=22.0)
    failed = [r for r in results if not r["ok"]]
    (out / "summary.json").write_text(json.dumps({"version": VERSION, "passed": not failed, "steps": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n%s。预览图：%s" % ("全部通过" if not failed else "有 %d 项失败" % len(failed), out / "demo.png"))
    print("这一步只验证离线计算；规则、铺铜、泪滴、官方 DRC 要连上嘉立创EDA才能做。")
    return 1 if failed else 0


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        for k, (_, note) in COMMANDS.items():
            print("  %-9s %s" % (k, note))
        return 0
    if args[0] in ("--version", "version"):
        print("jlcbuju", VERSION)
        return 0
    if args[0] == "doctor":
        return doctor()
    if args[0] == "demo":
        if len(args) != 2 or Path(args[1]).exists():
            print("用法：python jlcbuju.py demo <还不存在的目录>")
            return 2
        lost = [n for n, note in LIBS if "可选" not in note and importlib.util.find_spec(n) is None]
        if lost:
            print("缺少库 %s，先运行：%s -m pip install -r \"%s\"" % ("、".join(lost), sys.executable, ROOT / "requirements.txt"))
            return 2
        return demo(Path(args[1]))
    if args[0] not in COMMANDS:
        print("没有这个命令：%s。运行 python jlcbuju.py --help 看有哪些" % args[0])
        return 2
    return subprocess.call([sys.executable, str(SCRIPTS / COMMANDS[args[0]][0]), *args[1:]])


if __name__ == "__main__":
    sys.exit(main())
