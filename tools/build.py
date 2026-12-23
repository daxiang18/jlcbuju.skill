"""打包发布文件：按清单收文件 → 查版本、链接、敏感内容 → 打包 → 解压后跑一遍自检。

用法：python tools/build.py [输出目录，默认 dist]
"""
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "jlcbuju"
FILES = """
SKILL.md CHAT.txt jlcbuju.py requirements.txt
assets/notes-template.md
references/board-json.md references/connect.md references/eda-api.md references/finishing.md
references/layout.md references/routing.md references/schematic.md
scripts/audit.py scripts/boardcfg.py scripts/compare.py scripts/connect.py scripts/drc.py scripts/dump_pcb.py
scripts/edabridge.py scripts/edagui.ps1 scripts/geom.py scripts/hplib.py scripts/init_board.py scripts/maze.py
scripts/pcb_ops.py scripts/persist_check.py scripts/place.py scripts/pours.py scripts/projfile.py scripts/quality.py
scripts/render_pcb.py scripts/sch_tools.py scripts/setup_pcb.py scripts/silk.py scripts/teardrop.ps1 scripts/topo.py
scripts/web_cdp_adapter.mjs scripts/web_cdp_proxy.mjs
examples/demo-board/README.md examples/demo-board/board.json examples/demo-board/place_pos.json
examples/demo-board/sch_netlist.json examples/demo-board/dump_start.json examples/demo-board/dump_final.json
examples/demo-board/stage_power.py examples/demo-board/stage_signal.py
""".split()
SHARED = ["LICENSE", "NOTICE"]
# 绝不能发出去的：合并残留、密钥令牌、个人目录、内网地址
FORBIDDEN = re.compile(
    rb"<<<<<<< |>>>>>>> |PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9-]{16,}|AKIA[0-9A-Z]{16}"
    rb"|[A-Za-z]:[\\\\/]+Users[\\\\/]+(?!\xe4\xbd\xa0)[A-Za-z0-9]|/home/[a-z]|(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])")
# 工程文件里的账号标识必须清成 0
OWNER = re.compile(rb'"(?:owner|creator|modifier)_uuid"\s*:\s*"(?!0{32}"|")')
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def fail(text):
    raise SystemExit("打包失败：" + text)


def version():
    return re.search(r'^VERSION = "(\d+\.\d+\.\d+)"$', (SKILL / "jlcbuju.py").read_text(encoding="utf8"), re.M).group(1)


def check_tree():
    present = {p.relative_to(SKILL).as_posix() for p in SKILL.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    if present != set(FILES):
        fail("清单和目录不一致。多出 %s，缺少 %s" % (sorted(present - set(FILES)), sorted(set(FILES) - present)))


def check_skill():
    text = (SKILL / "SKILL.md").read_text(encoding="utf8")
    head = re.match(r"---\n(.*?)\n---\n", text, re.S)
    fields = dict(line.split(": ", 1) for line in head.group(1).splitlines()) if head else {}
    if fields.get("name") != SKILL.name or not 0 < len(fields.get("description", "")) <= 1024:
        fail("SKILL.md 的 name 要和文件夹同名，description 要在 1024 字以内")


def check_links():
    pages = [ROOT / n for n in ("README.md", "CONTRIBUTING.md", "SECURITY.md", "CHANGELOG.md")] + list((ROOT / "docs").glob("*.md")) + list(SKILL.rglob("*.md"))
    for page in pages:
        for target in LINK.findall(page.read_text(encoding="utf8")):
            if "://" in target or target.startswith("mailto:"):
                continue
            path = (page.parent / target).resolve()
            if not path.exists():
                fail("%s 里的链接 %s 打不开" % (page.relative_to(ROOT), target))
            if SKILL in page.parents and path.relative_to(SKILL.resolve()).as_posix() not in FILES:
                fail("%s 链接到了发布包以外的 %s" % (page.relative_to(ROOT), target))


def check_versions(number):
    readme = (ROOT / "README.md").read_text(encoding="utf8")
    if set(re.findall(r"releases/(?:download|tag)/v(\d+\.\d+\.\d+)", readme)) != {number} or "badge/v%s-" % number not in readme:
        fail("README 里的版本号不是 %s" % number)
    if not re.search(r"^## %s " % re.escape(number), (ROOT / "CHANGELOG.md").read_text(encoding="utf8"), re.M):
        fail("CHANGELOG 没有 %s" % number)


def check_demo_projects():
    for path in sorted((ROOT / "demo").glob("*.zip")):
        with zipfile.ZipFile(io.BytesIO(path.read_bytes())) as z:
            for name in z.namelist():
                data = z.read(name)
                if FORBIDDEN.search(data) or OWNER.search(data):
                    fail("%s 里的 %s 含个人信息" % (path.name, name))


def content(name):
    path = (ROOT if name in SHARED else SKILL) / name
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if name.endswith(".json"):
        json.loads(data)
    if name.endswith(".py"):
        compile(data, name, "exec")
    if name.endswith(".mjs"):
        subprocess.run(["node", "--check", str(path)], check=True)
    if FORBIDDEN.search(data):
        fail("%s 含密钥、个人路径或内网地址" % name)
    if name.endswith(".ps1"):
        # Windows PowerShell 5.1 要有 BOM 和 CRLF 才能正确读中文
        if not data.isascii() and not data.startswith(b"\xef\xbb\xbf"):
            fail("%s 含中文但没有 BOM" % name)
        data = data.replace(b"\n", b"\r\n")
    return data


def build(out):
    number = version()
    check_tree()
    check_skill()
    check_links()
    check_versions(number)
    check_demo_projects()
    out.mkdir(parents=True, exist_ok=True)
    package = out / "jlcbuju.zip"
    with zipfile.ZipFile(package, "w") as bundle:
        for name in sorted(FILES + SHARED):
            info = zipfile.ZipInfo("jlcbuju/" + name)       # 固定时间和权限，同样的内容打出来的包完全一样
            info.create_system, info.external_attr = 3, 0o644 << 16
            bundle.writestr(info, content(name), compress_type=zipfile.ZIP_DEFLATED)
    with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(package) as bundle:
        bundle.extractall(temp)
        subprocess.run([sys.executable, "jlcbuju/jlcbuju.py", "demo", "out"], cwd=temp, check=True)
    skill, chat = out / "jlcbuju.skill", out / "jlcbuju-chat.txt"
    shutil.copyfile(package, skill)
    chat.write_bytes(content("CHAT.txt"))
    (out / "SHA256SUMS.txt").write_bytes("".join(
        hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name + "\n" for f in (package, skill, chat)).encode())
    print("已打包 %s → %s" % (number, out))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist")
