"""Build the allowlisted skill bundle, check it, and smoke-test the extracted copy.

Usage: python tools/build.py [output directory, default dist]
"""
import hashlib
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
references/checklist.md references/connect.md references/input-format.md references/practice.md
scripts/audit.py scripts/compare.py scripts/connect.mjs scripts/layout.py scripts/plan.py
scripts/practice.mjs scripts/setup.py scripts/teardrop.ps1
examples/README.md examples/audit-demo.json examples/demo.json examples/reference.json examples/fault.json
examples/case-locked.json examples/case-blocked.json examples/case-typec-ldo.json
examples/board-mil.json examples/rules.json
""".split()
# Things that must never ship: merge leftovers, keys, tokens, personal paths, LAN addresses.
FORBIDDEN = re.compile(
    rb"<<<<<<< |>>>>>>> |PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}"
    rb"|[A-Za-z]:\\Users\\|/home/[a-z]|\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def version():
    text = (SKILL / "jlcbuju.py").read_text(encoding="utf8")
    return re.search(r'^VERSION = "(\d+\.\d+\.\d+)"$', text, re.M).group(1)


def check_tree():
    """Every file in the skill folder is either shipped or deliberately ignored."""
    present = {p.relative_to(SKILL).as_posix() for p in SKILL.rglob("*")
               if p.is_file() and "__pycache__" not in p.parts}
    extra, missing = present - set(FILES), set(FILES) - present
    if extra or missing:
        raise SystemExit("File list out of date. Unlisted: %s. Missing: %s." % (sorted(extra), sorted(missing)))


def check_skill():
    text = (SKILL / "SKILL.md").read_text(encoding="utf8")
    head = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not head:
        raise SystemExit("SKILL.md needs front matter")
    fields = dict(line.split(": ", 1) for line in head.group(1).splitlines())
    if fields.get("name") != SKILL.name or not 0 < len(fields.get("description", "")) <= 1024:
        raise SystemExit("SKILL.md name must match the folder and description must be 1-1024 characters")
    for name in FILES:
        if not name.endswith(".md"):
            continue
        base = (SKILL / name).parent
        for target in LINK.findall((SKILL / name).read_text(encoding="utf8")):
            if "://" in target or target.startswith("mailto:"):
                continue
            path = (base / target).resolve()
            if not path.is_file() or path.relative_to(SKILL.resolve()).as_posix() not in FILES:
                raise SystemExit("%s links to %s, which is not in the bundle" % (name, target))


def check_versions(number):
    for name, pattern in (("README.md", r"badge/v%s-" % re.escape(number)),
                          ("CHANGELOG.md", r"^## %s " % re.escape(number))):
        if not re.search(pattern, (ROOT / name).read_text(encoding="utf8"), re.M):
            raise SystemExit("%s does not mention version %s" % (name, number))


def build(out):
    number = version()
    check_tree()
    check_skill()
    check_versions(number)
    out.mkdir(parents=True, exist_ok=True)
    package = out / "jlcbuju.zip"
    with zipfile.ZipFile(package, "w") as bundle:
        for name in sorted(FILES + ["LICENSE"]):
            path = (ROOT if name == "LICENSE" else SKILL) / name
            data = path.read_bytes().replace(b"\r\n", b"\n")
            if name.endswith(".json"):
                json.loads(data)
            if name.endswith(".py"):
                compile(data, name, "exec")
            if name.endswith(".mjs"):
                subprocess.run(["node", "--check", str(path)], check=True)
            if FORBIDDEN.search(data):
                raise SystemExit("Forbidden content in " + name)
            if name.endswith(".ps1"):
                # Windows PowerShell 5.1 needs the BOM and CRLF to read Chinese text.
                data = path.read_bytes()
            # Fixed timestamp, host system and permissions keep the archive the same on every machine.
            info = zipfile.ZipInfo("jlcbuju/" + name)
            info.create_system = 3
            info.external_attr = 0o644 << 16
            bundle.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(package) as bundle:
        if bundle.testzip():
            raise SystemExit("Invalid archive")
        bundle.extractall(temp)
        subprocess.run([sys.executable, "jlcbuju/jlcbuju.py", "demo", "results"], cwd=temp, check=True)
    skill = out / "jlcbuju.skill"
    shutil.copyfile(package, skill)
    chat = out / "jlcbuju-chat.txt"
    chat.write_bytes((SKILL / "CHAT.txt").read_bytes().replace(b"\r\n", b"\n"))
    (out / "SHA256SUMS.txt").write_bytes("".join(
        hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name + "\n" for f in (package, skill, chat)).encode())
    print("Built jlcbuju", number, "in", out)


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist")
