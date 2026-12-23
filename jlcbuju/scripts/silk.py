"""丝印：规划位号与功能文字 → 写入 EDA → 校验。

用法：
  python silk.py plan [--allow-kill]    # 生成 _work/silk_plan.json（不改 EDA）
  python silk.py apply [--apply] [--replace-texts]
  python silk.py verify                 # 字体/字号/朝向/层 + 压焊盘/压过孔/互相重叠/出板

常见要求：字体字号统一、顶层丝印、朝向不超过两个、接口处有提示文字、不压焊盘。具体值写在 board.json 的 silk 里。
规划规则：
  * board.json → silk.header_labels：排针按行生成网络丝印（"PC0 PC1"…），rename 可改写显示的名字；
  * silk.texts：固定位置的功能文字（UART、USB…）；silk.near_part_texts：贴着某器件一侧的文字（KEY/RST/BOOT0）；
  * silk.designator_overrides：手工指定的位号位置；silk.hide_designators：允许隐藏的位号（Type-C、按键、螺丝孔）；
  * 其余位号自动在器件四周找不冲突的位置（先 0° 后 90°，越近越好，尽量不压别的器件外形）。
  --allow-kill：允许删除挡路的缝合地过孔（没有导线接着的 GND 过孔）来给丝印让位。
"""
import argparse
import json
import math
import os

from shapely.geometry import box

import boardcfg
import geom
from edabridge import require_doc, run

MIL = boardcfg.MIL


def _tw(cfg, text):
    return cfg["silk"]["char_w_mm"] * len(text) + 0.1


def _tbox(cfg, cx, cy, text, rot):
    H, w = cfg["silk"]["char_h_mm"], _tw(cfg, text)
    if rot % 180 == 90:
        return box(cx - H / 2, cy - w / 2, cx + H / 2, cy + w / 2)
    return box(cx - w / 2, cy - H / 2, cx + w / 2, cy + H / 2)


def header_rows(cfg, comp, hl):
    """排针每一排焊盘生成一条标签 → [(文字, x, y, 旋转)]。按焊盘的实际位置分组，和引脚怎么编号无关，单排双排都行。
    文字：给了 pin_names（{"1": "RXD", …}）就用它，否则用网络名（rename 可改写，例如 {"+3V3": "3V3"}）。
    排针竖放 → 每行一条横排标签，放 side（left/right，默认 left），从左到右写；x_left 可指定标签列左边界，
    below_last 把最下面一行放到排针下方。排针横放 → 每列一条竖排标签，放 side（top/bottom，默认 top），从下到上写。"""
    MILc = boardcfg.MIL
    names, ren = hl.get("pin_names") or {}, hl.get("rename", {})
    pads = [(p[1] * MILc, p[2] * MILc, str(p[0]), p[3]) for p in comp["pads"]]
    xs, ys = [p[0] for p in pads], [p[1] for p in pads]
    vertical = max(ys) - min(ys) >= max(xs) - min(xs)
    k = 1 if vertical else 0
    groups = []
    for p in sorted(pads, key=lambda p: -p[1] if vertical else p[0]):
        if groups and abs(groups[-1][0][k] - p[k]) < 0.6:
            groups[-1].append(p)
        else:
            groups.append([p])
    label = lambda p: names.get(p[2], "") if names else ren.get(p[3], p[3] or "")
    out, gap = [], hl.get("gap", 1.2)
    for n, g in enumerate(groups):
        text = " ".join(t for t in (label(p) for p in sorted(g, key=lambda p: p[1 - k])) if t)
        if not text:
            continue
        w = _tw(cfg, text)
        if vertical:
            y = g[0][1]
            if n == len(groups) - 1 and hl.get("below_last"):
                out.append((text, hl.get("below_x", sum(xs) / len(xs)), min(ys) - 1.9, 0))
            elif hl.get("side", "left") == "right":
                out.append((text, max(xs) + gap + w / 2, y, 0))
            else:
                out.append((text, hl.get("x_left", min(xs) - gap - w) + w / 2, y, 0))
        elif hl.get("side", "top") == "bottom":
            out.append((text, g[0][0], min(ys) - gap - w / 2, 90))
        else:
            out.append((text, g[0][0], max(ys) + gap + w / 2, 90))
    return out


def plan(cfg, dump_path, allow_kill):
    geom.configure(cfg)
    items, pads, d = geom.load_items(dump_path)
    comps = {c["d"]: c for c in d["comps"]}
    S = cfg["silk"]
    H = S["char_h_mm"]
    # 缝合过孔：地过孔且没有任何地导线端点落在它上面
    ends, grounds = [], boardcfg.ground_nets(cfg)
    for it in items:
        if it.kind == "track" and it.net in grounds:
            x1, y1, x2, y2 = it.seg
            ends += [(x1, y1), (x2, y2)]
    hard, soft = [], []
    for it in items:
        if it.kind in ("pad", "hole"):
            hard.append(it.g.buffer(0.15))
        elif it.kind == "via":
            c = it.g.centroid
            if it.net in grounds and not any(math.hypot(c.x - x, c.y - y) < 0.4 for x, y in ends):
                soft.append((it.ref, it.g.buffer(0.05)))
            else:
                hard.append(it.g.buffer(0.05))
    edge = geom.board_poly().buffer(-0.35)
    placed, kill, fail = [], set(), []
    res = {"designators": {}, "texts": [], "hide": sorted(S["hide_designators"]), "kill_vias": [], "fail": fail}

    def check(b):
        if not edge.contains(b) or any(b.intersects(h) for h in hard) or any(b.distance(p[4]) < 0.15 for p in placed):
            return False, None
        ks = set()
        for ref, g in soft:
            if ref in kill or not b.intersects(g):
                continue
            if not allow_kill:
                return False, None
            ks.add(ref)
        return True, ks

    def put(text, x, y, rot, kind, ref):
        b = _tbox(cfg, x, y, text, rot)
        ok, ks = check(b)
        if not ok:
            return False
        kill.update(ks)
        placed.append((text, x, y, rot, b, kind, ref))
        return True

    # 1) 排针丝印（header_labels）
    for hl in S["header_labels"]:
        ref = hl["ref"]
        for text, x, yy, rot in header_rows(cfg, comps[ref], hl):
            if not put(text, x, yy, rot, "txt", ref):
                fail.append(("排针丝印", text))
        if hl.get("designator_at"):
            x, y, r = hl["designator_at"]
            if put(ref, x, y, r, "des", ref):
                res["designators"][ref] = [x, y, r]
            else:
                fail.append(("位号", ref))
    # 2) 固定文字
    for t in S["texts"]:
        if not put(t["text"], t["x"], t["y"], t.get("rot", 0), "txt", "fixed"):
            fail.append(("文字", t["text"]))
    # 3) 贴器件的功能文字
    for t in S["near_part_texts"]:
        c = comps[t["ref"]]
        px = [p[1] * MIL for p in c["pads"]]; py = [p[2] * MIL for p in c["pads"]]
        gap, rot, side = t.get("gap", 0.85), t.get("rot", 90), t.get("side", "left")
        half = (H if rot % 180 == 90 else _tw(cfg, t["text"])) / 2
        halfy = (_tw(cfg, t["text"]) if rot % 180 == 90 else H) / 2
        cx, cy = (min(px) + max(px)) / 2, (min(py) + max(py)) / 2
        pos = {"left": (min(px) - gap - half, cy), "right": (max(px) + gap + half, cy),
               "top": (cx, max(py) + gap + halfy), "bottom": (cx, min(py) - gap - halfy)}[side]
        if not put(t["text"], pos[0], pos[1], rot, "txt", t["ref"]):
            fail.append(("功能文字", t["text"]))
    # 4) 指定位置的位号
    for ref, (x, y, r) in S["designator_overrides"].items():
        if put(ref, x, y, r, "des", ref):
            res["designators"][ref] = [x, y, r]
        else:
            fail.append(("指定位号", ref))
    # 5) 其余位号自动找位置
    soft_boxes = {n: box(*[v * MIL for v in c["bb"]]) for n, c in comps.items()}
    rots = S["rotations"]
    order = [n for n in comps if n not in S["hide_designators"] and n not in res["designators"]
             and not any(n == h.get("ref") and h.get("designator_at") for h in S["header_labels"])]
    order.sort(key=lambda n: -(comps[n]["bb"][2] - comps[n]["bb"][0]) * (comps[n]["bb"][3] - comps[n]["bb"][1]))
    for n in order:
        bx0, by0, bx1, by1 = [v * MIL for v in comps[n]["bb"]]
        cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
        best = None
        for rot in rots:
            w = _tw(cfg, n)
            tw_, th_ = (H, w) if rot % 180 == 90 else (w, H)
            for g in (0.1, 0.4, 0.8, 1.3, 1.9, 2.6):
                for (x, y) in [(cx, by1 + th_ / 2 + g), (cx, by0 - th_ / 2 - g), (bx0 - tw_ / 2 - g, cy), (bx1 + tw_ / 2 + g, cy),
                               (bx0 + tw_ / 2, by1 + th_ / 2 + g), (bx1 - tw_ / 2, by1 + th_ / 2 + g),
                               (bx0 + tw_ / 2, by0 - th_ / 2 - g), (bx1 - tw_ / 2, by0 - th_ / 2 - g)]:
                    b = _tbox(cfg, x, y, n, rot)
                    ok, ks = check(b)
                    if not ok:
                        continue
                    pen = sum(b.intersection(sb).area for m, sb in soft_boxes.items() if m != n and b.intersects(sb))
                    score = math.hypot(x - cx, y - cy) + 6 * pen + 0.8 * len(ks) + (0.5 if rot != rots[0] else 0)
                    if best is None or score < best[0]:
                        best = (score, x, y, rot)
        if best is None:
            fail.append(("位号", n))
            continue
        _, x, y, rot = best
        put(n, x, y, rot, "des", n)
        res["designators"][n] = [round(x, 3), round(y, 3), rot]
    res["texts"] = [[p[0], round(p[1], 3), round(p[2], 3), p[3]] for p in placed if p[5] == "txt"]
    res["kill_vias"] = sorted(kill)
    return res


def apply_plan(cfg, plan_json, replace_texts):
    S = dict(cfg["silk"], font=cfg["silk"]["font"] or "Arial", size_mil=cfg["silk"]["size_mil"] or 45)
    out = []
    if plan_json["kill_vias"]:
        out.append(("删除让位过孔", run("await eda.pcb_PrimitiveVia.delete(%s); return %d;" % (json.dumps(plan_json["kill_vias"]), len(plan_json["kill_vias"])), timeout=120)))
    des = {k: [v[0] / MIL, v[1] / MIL, v[2]] for k, v in plan_json["designators"].items()}
    js = r'''
const DES = __D__; const HIDE = new Set(__H__); const F = __F__; const SZ = __S__; const LW = __LW__;
const cs = await eda.pcb_PrimitiveComponent.getAll(); let n = 0, hidden = 0;
for (const c of cs) {
  const as = await eda.pcb_PrimitiveAttribute.getAll(c.primitiveId);
  const a = as.find(q => q.key === 'Designator'); if (!a) continue;
  const s = a.toAsync(); s.setState_FontFamily(F); s.setState_FontSize(SZ); s.setState_LineWidth(LW); s.setState_AlignMode(5);
  if (HIDE.has(c.designator)) { s.setState_ValueVisible(false); hidden++; }
  else if (DES[c.designator]) { const [x, y, r] = DES[c.designator]; s.setState_ValueVisible(true); s.setState_X(x); s.setState_Y(y); s.setState_Rotation(r); n++; }
  await s.done();
}
return [n, hidden];'''.replace("__D__", json.dumps(des)).replace("__H__", json.dumps(plan_json["hide"])).replace("__F__", json.dumps(S["font"])) \
        .replace("__S__", str(S["size_mil"])).replace("__LW__", str(S["line_width_mil"]))
    out.append(("位号 [定位, 隐藏]", run(js, timeout=300)))
    existing = run("return (await eda.pcb_PrimitiveString.getAll(%d)).map(s => [s.primitiveId, s.text, s.x, s.y]);" % S["layer"]) or []
    T = plan_json["texts"]
    if replace_texts and existing:
        out.append(("删除原有顶层丝印文字", run("const ss = await eda.pcb_PrimitiveString.getAll(%d); await eda.pcb_PrimitiveString.delete(ss.map(s => s.primitiveId)); return ss.length;" % S["layer"], timeout=120)))
    else:
        keep = []
        for t in T:
            if any(e[1] == t[0] and math.hypot(e[2] * MIL - t[1], e[3] * MIL - t[2]) < 0.5 for e in existing):
                continue
            keep.append(t)
        T = keep
    js = r'''
const T = __T__; const ids = [];
for (const [text, x, y, r] of T) { const s = await eda.pcb_PrimitiveString.create(__L__, x, y, text, __F__, __S__, __LW__, 5, r, false, 0, false, false); ids.push(s ? s.primitiveId : null); }
return ids;'''.replace("__T__", json.dumps([[t[0], t[1] / MIL, t[2] / MIL, t[3]] for t in T], ensure_ascii=False)).replace("__L__", str(S["layer"])) \
        .replace("__F__", json.dumps(S["font"])).replace("__S__", str(S["size_mil"])).replace("__LW__", str(S["line_width_mil"]))
    ids = run(js, timeout=300) if T else []
    out.append(("新建文字", "%d 个，失败 %d" % (len(ids), sum(1 for x in ids if not x))))
    return out


def verify(cfg, dump_path):
    geom.configure(cfg)
    S = cfg["silk"]
    r = run(r'''
const out = []; const cs = await eda.pcb_PrimitiveComponent.getAll();
for (const c of cs) { const as = await eda.pcb_PrimitiveAttribute.getAll(c.primitiveId);
  for (const a of as) { if (!a.valueVisible && !a.keyVisible) continue; const bb = await eda.pcb_Primitive.getPrimitivesBBox([a.primitiveId]);
    out.push(['attr', c.designator, a.key, a.value, a.fontFamily, a.fontSize, a.rotation, a.layer, bb]); } }
const ss = await eda.pcb_PrimitiveString.getAll();
for (const s of ss) { const bb = await eda.pcb_Primitive.getPrimitivesBBox([s.primitiveId]); out.push(['str', '', '', s.text, s.fontFamily, s.fontSize, s.rotation, s.layer, bb]); }
return out;''', timeout=600)
    items, pads, d = geom.load_items(dump_path)
    obst = [it for it in items if it.kind in ("pad", "via", "hole")]
    # 器件外形框（含本体丝印）：文字压进别的器件的框里，常常就是压到了它的本体图形（例如功能字压在按键圆圈上）
    cbox = {c["d"]: box(*[v * MIL for v in c["bb"]]) for c in d["comps"]}
    edge = geom.board_poly()
    issues, boxes = [], []
    rots, fonts, sizes, layers = set(), set(), set(), set()
    for e in r:
        bb = e[8]
        b = box(bb["minX"] * MIL, bb["minY"] * MIL, bb["maxX"] * MIL, bb["maxY"] * MIL)
        label = e[3] if e[0] == "str" else e[1]
        rots.add(round(e[6] or 0) % 360); fonts.add(e[4]); sizes.add(e[5]); layers.add(e[7])
        if not edge.contains(b):
            issues.append(("出板", label))
        for it in obst:
            dd = b.distance(it.g)
            if dd < (0.1 if it.kind != "via" else 0.02):
                issues.append(("压/贴%s" % {"pad": "焊盘", "via": "过孔", "hole": "孔"}[it.kind], label, it.net, it.ref if it.kind == "pad" else "", round(dd, 3)))
        owner = e[1] if e[0] == "attr" else None
        for ref, cb in cbox.items():
            if ref == owner:
                continue
            ov = b.intersection(cb).area
            if ov >= 0.5:
                issues.append(("叠器件外形框", label, ref, round(ov, 2)))
        boxes.append((label, b))
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if boxes[i][1].distance(boxes[j][1]) < 0.05:
                issues.append(("文字重叠", boxes[i][0], boxes[j][0]))
    norm_rots = set(rots)                     # 按阅读方向算：0/90/180/270 是四个方向
    rule = []
    if S["font"] and fonts - {S["font"]}:
        rule.append("字体不全是 %s：%s" % (S["font"], fonts))
    known = [x for x in sizes if x is not None]
    if None in sizes:
        rule.append("有字号未知的丝印（接口没返回 fontSize），人工核对")
    if known and S["size_mil"] and min(known) < S["size_mil"]:
        rule.append("字号小于 %smil：%s" % (S["size_mil"], sizes))
    if len(norm_rots) > 2:
        rule.append("朝向超过两个：%s" % rots)
    if layers - {S["layer"]}:
        rule.append("有不在顶层丝印层（%d）的文字：%s" % (S["layer"], layers))
    return {"count": len(boxes), "rotations": sorted(rots), "fonts": sorted(fonts, key=str), "sizes": sorted(sizes, key=str),
            "layers": sorted(layers, key=str), "rule_problems": rule, "issues": issues}


def export_silk_png(cfg, work, dpi=300):
    """导出嘉立创的 PCB PDF，找出自由文字最多的那一页（顶层 + 丝印），渲染成 PNG 给人看。
    丝印压没压到器件本体图形，最后还是要看这张图——接口拿不到器件本体图形。
    EDA 窗口在后台被别的窗口完全挡住时，导出会卡住不返回：把 EDA 窗口切到前面再跑。"""
    import base64
    import fitz
    r = run(r'''const f = await eda.pcb_ManufactureData.getPdfFile('PCB'); if (!f) return null;
const buf = new Uint8Array(await f.arrayBuffer()); let s = ''; const CH = 0x8000;
for (let i = 0; i < buf.length; i += CH) s += String.fromCharCode.apply(null, buf.subarray(i, i + CH));
return [f.name, btoa(s)];''', timeout=150)
    if not r:
        raise RuntimeError("PCB PDF 导出失败")
    pdf = os.path.join(work, "pcb_export.pdf")
    with open(pdf, "wb") as f:
        f.write(base64.b64decode(r[1]))
    doc = fitz.open(pdf)
    want = [t["text"] for t in cfg["silk"].get("texts", [])] + [t["text"] for t in cfg["silk"].get("near_part_texts", [])]
    best = max(range(doc.page_count), key=lambda k: sum(1 for w in want if w in doc[k].get_text()) * 1000 + len(doc[k].get_text()))
    png = os.path.join(work, "silk_check.png")
    doc[best].get_pixmap(dpi=dpi).save(png)
    return pdf, best + 1, png


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("what", choices=["plan", "apply", "verify", "pdf"])
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--allow-kill", action="store_true")
    ap.add_argument("--replace-texts", action="store_true", help="先删掉顶层丝印上所有自由文字再按计划重建")
    ap.add_argument("--dump", default="pcb_dump.json")
    ap.add_argument("--no-dump", action="store_true", help="不重新导出 PCB 现状（默认先 dump，避免看不见刚打的缝合孔）")
    a = ap.parse_args()
    cfg = boardcfg.setup(a)
    dump_path = boardcfg.wpath(a, a.dump)
    require_doc("pcb", a.doc)
    if not a.no_dump and a.what in ("plan", "verify"):
        import dump_pcb
        dump_pcb.dump(dump_path)
    if a.what == "plan":
        p = plan(cfg, dump_path, a.allow_kill)
        boardcfg.write_json(boardcfg.wpath(a, "silk_plan.json"), p, indent=1)
        print("位号 %d 个，文字 %d 个，让位过孔 %d 个，失败 %s" % (len(p["designators"]), len(p["texts"]), len(p["kill_vias"]), p["fail"]))
    elif a.what == "apply":
        p = boardcfg.read_json(boardcfg.wpath(a, "silk_plan.json"))
        if not a.apply:
            print("预览：将定位位号 %d 个、隐藏 %d 个、写文字 %d 个、删让位过孔 %d 个。加 --apply 执行。" % (
                len(p["designators"]), len(p["hide"]), len(p["texts"]), len(p["kill_vias"])))
            return
        for k, v in apply_plan(cfg, p, a.replace_texts):
            print(k, v)
    elif a.what == "pdf":
        pdf, page, png = export_silk_png(cfg, a.work)
        print("已导出 %s，顶层丝印在第 %d 页 → %s（看文字有没有压到器件本体图形）" % (pdf, page, png))
    else:
        v = verify(cfg, dump_path)
        boardcfg.write_json(boardcfg.wpath(a, "silk_verify.json"), v, indent=1)
        print("丝印 %d 个；朝向 %s；字体 %s；字号 %s；层 %s" % (v["count"], v["rotations"], v["fonts"], v["sizes"], v["layers"]))
        for x in v["rule_problems"]:
            print("  ×", x)
        print("  冲突 %d 处" % len(v["issues"]))
        for x in v["issues"][:30]:
            print("   ", x)


if __name__ == "__main__":
    main()
