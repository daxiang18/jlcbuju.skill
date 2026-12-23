"""原理图收口工具：导出 PDF、导出网表、网表对拍 PCB、与参考 PDF 逐字比对、电源标识文字横排、属性挪位、选中对象。

用法（先在 EDA 里打开原理图页，或用 --page <uuid> 自动打开）：
  python sch_tools.py export-pdf 原理图.pdf          # 注意：导出读的是「已保存」版本，先保存
  python sch_tools.py netlist                        # → _work/sch_netlist.json {网络: ["R1-2", ...]}（读已保存版本）
  python sch_tools.py vs-pcb                         # 原理图网表 vs _work/pcb_dump.json 焊盘网络，逐脚对拍
  python sch_tools.py compare 参考.pdf 导出.pdf       # 文字方向/位置/缺失/多余 + 我方文字互相重叠 → _work/sch_compare.json
  python sch_tools.py flags                          # 列出电源/地标识及其名称文字方向
  python sch_tools.py flags --horizontal power [--apply]      # 把转了 90° 的电源标识文字改回横排（也可给 ID 列表）
  python sch_tools.py attr <属性ID> --x 387 [--y 520] [--rot 0] [--align 3] [--apply]
  python sch_tools.py texts                          # 列出自由文字（找多余/重复的标题文字）
  python sch_tools.py select <ID> [<ID>...]          # 在画布上选中对象，然后用界面「编辑 → 删除 → 已选」删除
  python sch_tools.py save

对齐方式：modify() 时传 3 = 文字在锚点右上（左下角对齐），9 = 文字在锚点左上（右下角对齐）；
回读的 alignMode 数值和传入的不一样（3→6、9→8），以导出图为准。
"""
import argparse
import base64
import itertools
import json
import re

import boardcfg
from edabridge import require_doc, run


def ensure_page(page):
    if page:
        run("await eda.dmt_EditorControl.openDocument(%s); await new Promise(r => setTimeout(r, 2000)); return true;" % json.dumps(page))


def export_pdf(out):
    js = r'''
const f = await eda.sch_ManufactureData.getExportDocumentFile('sch', 'PDF', {theme: 'Default'}, 'Current Schematic Page');
if (!f) return null;
const buf = new Uint8Array(await f.arrayBuffer()); let s = ''; const CH = 0x8000;
for (let i = 0; i < buf.length; i += CH) s += String.fromCharCode.apply(null, buf.subarray(i, i + CH));
return [f.name, btoa(s)];'''
    r = run(js, timeout=300)
    if not r:
        raise RuntimeError("导出失败")
    with open(out, "wb") as f:
        f.write(base64.b64decode(r[1]))
    return out


def netlist():
    txt = run("const f = await eda.sch_ManufactureData.getNetlistFile('nl', 'Protel2'); return f ? await f.text() : null;", timeout=300)
    nets = {}
    for m in re.finditer(r"\(\s*\n(.*?)\n\)", txt, re.S):
        lines = [l.strip() for l in m.group(1).split("\n") if l.strip()]
        if lines:
            nets[lines[0]] = sorted(l.split()[0] for l in lines[1:])
    return nets, txt


def vs_pcb(nets, dump):
    s = {}
    for net, mem in nets.items():
        for rp in mem:
            ref, pin = rp.rsplit("-", 1)
            s[(ref, pin)] = net
    p = {}
    for c in dump["comps"]:
        for pad in c["pads"]:
            if pad[3]:
                p[(c["d"], str(pad[0]))] = pad[3]
    only_s = sorted(k for k in s if k not in p)
    only_p = sorted(k for k in p if k not in s)
    diff = sorted((k, s[k], p[k]) for k in s if k in p and s[k] != p[k])

    def groups(m):
        g = {}
        for k, n in m.items():
            g.setdefault(n, set()).add(k)
        return sorted(tuple(sorted(v)) for v in g.values())
    same_grouping = groups(s) == groups({k: v for k, v in p.items() if k in s})
    return {"sch_pins": len(s), "pcb_pins": len(p), "only_sch": only_s, "only_pcb": only_p, "net_name_diff": diff, "same_grouping": same_grouping}


def _spans(path):
    import fitz
    pg = fitz.open(path)[0]
    W, H = pg.rect.width, pg.rect.height
    out = []
    for b in pg.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            dx, dy = l["dir"]
            t = "".join(s["text"] for s in l["spans"]).strip()
            if t:
                out.append({"t": t, "o": "H" if abs(dx) > 0.9 else "V", "r": fitz.Rect(l["bbox"]), "W": W, "H": H})
    return out


def compare(ref_pdf, ours_pdf, ignore_prefixes=()):
    o, m = _spans(ref_pdf), _spans(ours_pdf)
    c = lambda s: ((s["r"].x0 + s["r"].x1) / 2 / s["W"], (s["r"].y0 + s["r"].y1) / 2 / s["H"])
    used, diffs = set(), []
    for s in o:
        if any(s["t"].startswith(p) for p in ignore_prefixes):
            continue
        best = None
        for j, t in enumerate(m):
            if t["t"] != s["t"] or j in used:
                continue
            a, b = c(s), c(t)
            dd = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
            if best is None or dd < best[0]:
                best = (dd, j)
        if best is None:
            diffs.append({"kind": "参考有我方无", "text": s["t"], "ref_pos": c(s)})
            continue
        used.add(best[1]); t = m[best[1]]
        if t["o"] != s["o"]:
            diffs.append({"kind": "方向不同", "text": s["t"], "ref": s["o"], "ours": t["o"], "ref_pos": c(s), "ours_pos": c(t)})
        elif best[0] > 0.04:
            diffs.append({"kind": "位置偏远", "text": s["t"], "dist": round(best[0], 3), "ref_pos": c(s), "ours_pos": c(t)})
    extra = [{"kind": "我方多出", "text": m[j]["t"], "ours_pos": c(m[j])} for j in range(len(m)) if j not in used]
    ov = []
    for a, b in itertools.combinations(m, 2):
        i = a["r"] & b["r"]
        if i.is_valid and not i.is_empty and i.width > 0.6 and i.height > 0.6 and (a["t"] == b["t"] or abs(a["r"].y0 - b["r"].y0) < 2.5):
            ov.append({"a": a["t"], "b": b["t"], "w": round(i.width, 1), "h": round(i.height, 1)})
    return diffs, extra, ov


JS_FLAGS = r'''
const cs = await eda.sch_PrimitiveComponent.getAll(); const out = [];
for (const f of cs.filter(c => c.componentType === 'netflag')) {
  const as = await eda.sch_PrimitiveAttribute.getAll(f.primitiveId);
  const nm = (as || []).find(a => a.key === 'Name');
  out.push([f.primitiveId, f.net, f.x, f.y, f.rotation, (f.component || {}).name || '', nm ? [nm.primitiveId, nm.x, nm.y, nm.rotation, nm.alignMode] : null]);
}
return out;'''


def flag_targets(flags, which):
    """电源标识（竖杠）：rot270 指向右 → 文字放右侧左对齐；rot90 指向左 → 文字放左侧右对齐。
    地标识：rot270 横杠在左 → 文字放左；rot90 在右 → 文字放右。y 下移 3 使文字与导线居中。"""
    out = []
    for fid, net, x, y, rot, cname, nm in flags:
        if not nm or round(rot) % 180 != 90 or round(nm[3] or 0) % 180 == 0:
            continue
        is_gnd = "Ground" in cname or net == "GND"
        if which == "power" and is_gnd:
            continue
        if which not in ("power", "all") and fid not in which and nm[0] not in which:
            continue
        right = (round(rot) % 360 == 270) != is_gnd
        off = 22 if is_gnd else 12
        out.append((nm[0], {"rotation": 0, "alignMode": 3 if right else 9, "x": x + off if right else x - off, "y": y - 3}, net, (x, y, rot)))
    return out


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("--page", default=None, help="原理图页 uuid（给了就先打开它）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("export-pdf"); s.add_argument("out")
    sub.add_parser("netlist")
    s = sub.add_parser("vs-pcb"); s.add_argument("--dump", default="pcb_dump.json")
    s = sub.add_parser("compare"); s.add_argument("ref"); s.add_argument("ours"); s.add_argument("--ignore", default="")
    s = sub.add_parser("flags"); s.add_argument("--horizontal", default=None, help="power | all | 逗号分隔的标识/属性 ID"); s.add_argument("--apply", action="store_true")
    s = sub.add_parser("attr"); s.add_argument("id"); s.add_argument("--x", type=float); s.add_argument("--y", type=float)
    s.add_argument("--rot", type=float); s.add_argument("--align", type=int); s.add_argument("--apply", action="store_true")
    sub.add_parser("texts")
    s = sub.add_parser("select"); s.add_argument("ids", nargs="+")
    sub.add_parser("save")
    a = ap.parse_args()
    boardcfg.setup(a)
    if a.cmd not in ("compare", "vs-pcb"):
        require_doc("sch", a.page or a.doc)
    if a.cmd == "export-pdf":
        print("已导出（已保存版本）：", export_pdf(a.out))
    elif a.cmd == "netlist":
        nets, txt = netlist()
        boardcfg.write_json(boardcfg.wpath(a, "sch_netlist.json"), nets, indent=0)
        with open(boardcfg.wpath(a, "sch_netlist.net"), "w", encoding="utf-8") as f:
            f.write(txt)
        print("网络 %d 个，引脚 %d 个 → %s" % (len(nets), sum(len(v) for v in nets.values()), boardcfg.wpath(a, "sch_netlist.json")))
    elif a.cmd == "vs-pcb":
        nets = boardcfg.read_json(boardcfg.wpath(a, "sch_netlist.json"))
        dump = boardcfg.read_json(boardcfg.wpath(a, a.dump))
        r = vs_pcb(nets, dump)
        print("原理图引脚 %d / PCB 有网络焊盘 %d；只在原理图 %d；只在 PCB %d；网络名不同 %d；分组一致 %s" % (
            r["sch_pins"], r["pcb_pins"], len(r["only_sch"]), len(r["only_pcb"]), len(r["net_name_diff"]), r["same_grouping"]))
        for k in ("only_sch", "only_pcb", "net_name_diff"):
            if r[k]:
                print("  %s: %s" % (k, r[k][:20]))
    elif a.cmd == "compare":
        diffs, extra, ov = compare(a.ref, a.ours, [x for x in a.ignore.split(",") if x])
        boardcfg.write_json(boardcfg.wpath(a, "sch_compare.json"), {"diffs": diffs, "extra": extra, "overlaps": ov}, indent=1)
        for k in ("方向不同", "位置偏远", "参考有我方无"):
            L = [x for x in diffs if x["kind"] == k]
            print("%s：%d %s" % (k, len(L), [x["text"] for x in L][:30]))
        print("我方多出：%d %s" % (len(extra), [x["text"] for x in extra][:30]))
        print("我方文字重叠：%d %s" % (len(ov), ov[:20]))
        print("说明：库符号自带的引脚名/编号与 PDF 不同会表现为「参考有我方无/我方多出」，属正常；重点看方向不同、重叠、位置偏远。")
    elif a.cmd == "flags":
        flags = run(JS_FLAGS, timeout=180)
        if not a.horizontal:
            for f in flags:
                nm = f[6]
                v = nm and round(nm[3] or 0) % 180 == 90
                print("%s %-6s (%g,%g) 符号旋转 %s %s 名称文字%s" % (f[0], f[1], f[2], f[3], f[4], f[5], "竖排" if v else "横排"))
            return
        which = a.horizontal if a.horizontal in ("power", "all") else set(a.horizontal.split(","))
        T = flag_targets(flags, which)
        for aid, p, net, pos in T:
            print("  %s %s@%s → %s" % (aid, net, pos, p))
        if a.apply and T:
            js = "const T = %s; const out = []; for (const [id, p] of T) { const ok = await eda.sch_PrimitiveAttribute.modify(id, p); out.push(!!ok); } return out;" % json.dumps([[t[0], t[1]] for t in T])
            print("已修改：", run(js, timeout=120), "——记得 save 并重新导出 PDF 看效果")
        elif T:
            print("预览：%d 个，加 --apply 执行" % len(T))
        else:
            print("没有需要改成横排的标识（竖排的都是本来就竖着的，或已改过）")
    elif a.cmd == "attr":
        p = {k: v for k, v in (("x", a.x), ("y", a.y), ("rotation", a.rot), ("alignMode", a.align)) if v is not None}
        if not a.apply:
            print("预览：modify(%s, %s)，加 --apply 执行" % (a.id, p)); return
        print(run("const ok = await eda.sch_PrimitiveAttribute.modify(%s, %s); const x = await eda.sch_PrimitiveAttribute.get(%s); return [!!ok, x.value, x.x, x.y, x.rotation];" % (
            json.dumps(a.id), json.dumps(p), json.dumps(a.id))))
    elif a.cmd == "texts":
        for t in run("return (await eda.sch_PrimitiveText.getAll()).map(t => [t.primitiveId, t.content, t.x, t.y, t.fontSize]);"):
            print(t)
    elif a.cmd == "select":
        print(run("await eda.sch_SelectControl.clearSelected(); await eda.sch_SelectControl.doSelectPrimitives(%s); return await eda.sch_SelectControl.getAllSelectedPrimitives_PrimitiveId();" % json.dumps(a.ids)))
        print("已选中。请在界面上用「编辑 → 删除 → 已选」删除，再「文件 → 保存全部」，标签页 * 消失才算存上。")
    elif a.cmd == "save":
        print("save", run("return await eda.sch_Document.save();", timeout=120), "（API 删除不会标脏，删除类改动请用界面保存）")


if __name__ == "__main__":
    main()
