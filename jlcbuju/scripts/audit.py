"""审板：把当前 PCB 和 board.json 里的约束逐项核对，输出 _work/audit.md 和 audit.json。只读。

用法：python audit.py [--stage place|route] [--offline] [--no-dump] [--no-drc] [--no-proj] [--no-pours]
  默认先 dump 一次当前 PCB、跑官方 DRC、下载已保存工程文件统计泪滴、读取铺铜做地铜连通分析。
适用两种场景：
  * AI 画完板的交付前验收；
  * 用户手工画的板，帮他逐项找问题（board.json 至少填 board/power_nets，其他项缺省则跳过对应检查）。
自动判断不了的（布局是否美观、电源流向是否清晰）只给数据，标「人工看」。
"""
import argparse
import collections
import math

from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

import boardcfg
import dump_pcb
import geom
import quality
from edabridge import require_doc, run

MIL = boardcfg.MIL
OK, WARN, BAD, INFO = "✅", "⚠️", "❌", "👀"
LABEL = {OK: "通过", WARN: "提醒", BAD: "不通过", INFO: "人工看"}      # 控制台用文字，报告文件用符号


class Report:
    def __init__(self):
        self.rows = []

    def add(self, cat, item, status, detail):
        self.rows.append({"cat": cat, "item": item, "status": status, "detail": detail})


def check_rules(cfg, rep):
    """规则核对。board.json 的 rules 里某一项留 null（没有指定要求）时，那一项只列 EDA 现值，不判对错。"""
    R = cfg.get("rules") or {}
    c = run("return await eda.pcb_Drc.getCurrentRuleConfiguration();", timeout=120)["config"]
    sr = boardcfg.spacing_rule(c)[1]
    tt = next(iter(sr["tables"].values()))["content"][0][0] * boardcfg.unit_mm(sr) / MIL
    want = R.get("track_clearance_mil")
    if want is None:
        rep.add("设计规则", "安全间距 导线-导线（未指定要求，只列现值）", INFO, "当前 %.2f mil" % tt)
    else:
        rep.add("设计规则", "安全间距 导线-导线 %smil" % want, OK if abs(tt - want) < 0.05 else BAD, "当前 %.2f mil" % tt)
    dr = boardcfg.track_rule(c)[1]
    tr = list(dr["form"]["data"].values())[0]
    mn, df = (tr[k] * boardcfg.unit_mm(dr) / MIL for k in ("minValue", "defaultValue"))
    want_mn, want_df = R.get("track_min_mil"), R.get("track_default_mil")
    if want_mn is None:
        rep.add("设计规则", "导线宽度 最小/默认（未指定要求，只列现值）", INFO, "当前 %.2f / %.2f mil" % (mn, df))
    else:
        rep.add("设计规则", "导线宽度 最小/默认 %s/%smil" % (want_mn, want_df if want_df is not None else "不要求"), OK if abs(mn - want_mn) < 0.05 and (want_df is None or abs(df - want_df) < 0.05) else BAD, "当前 %.2f / %.2f mil" % (mn, df))
    tracks = c["Physics"]["Track"]
    pr, nc = R.get("pwr_rule"), (R.get("net_class") or {"name": "", "nets": []})
    if not pr:
        names = []
        for k, v in tracks.items():
            f, u = list(v["form"]["data"].values())[0], boardcfg.unit_mm(v) / MIL
            names.append("%s 默认/最小 %.2f/%.2f mil" % (k, (f.get("defaultValue") or 0) * u, (f.get("minValue") or 0) * u))
        rep.add("设计规则", "导线规则一览（未指定电源规则要求，只列现值）", INFO, "；".join(names))
    else:
        detail, st = [], OK
        if pr["name"] in tracks:
            v, u = list(tracks[pr["name"]]["form"]["data"].values())[0], boardcfg.unit_mm(tracks[pr["name"]]) / MIL
            pd, pm = v["defaultValue"] * u, v["minValue"] * u
            detail.append("%s 默认/最小 %.2f/%.2f mil" % (pr["name"], pd, pm))
            if abs(pd - pr["default_mil"]) > 0.05 or abs(pm - pr["min_mil"]) > 0.05:
                st = BAD
        else:
            detail.append("没有 %s 导线规则" % pr["name"]); st = BAD
        classes = run("return await eda.pcb_Drc.getAllNetClasses();") or []
        cl = next((x for x in classes if x.get("name") == nc["name"]), None)
        if not nc["name"]:
            detail.append("没配网络类：人工核对电源规则已在网络规则里逐个应用到电源/地网络")
        elif not cl:
            detail.append("没有网络类 %s" % nc["name"]); st = BAD
        else:
            detail.append("%s = %s" % (nc["name"], cl.get("nets")))
            if nc["nets"] and sorted(cl.get("nets", [])) != sorted(nc["nets"]):
                detail.append("与 board.json 期望 %s 不同" % nc["nets"]); st = WARN if st == OK else st
        nr = run("return (await eda.pcb_Drc.getNetRules()).filter(r => r.type === 'netClass').map(r => [r.name, r.Track]);") or []
        asg = dict((n, t) for n, t in nr)
        if nc["name"] and asg.get(nc["name"]) != pr["name"]:
            detail.append("网络类没有分配 %s 规则（当前 %s）" % (pr["name"], asg.get(nc["name"]))); st = BAD
        rep.add("设计规则", "%s 导线规则%s" % (pr["name"], " + %s 网络类并分配" % nc["name"] if nc["name"] else ""), st, "；".join(detail))
    vr = c["Physics"]["Via Size"]["viaSize"]
    vo, vi = (vr["form"][k] * boardcfg.unit_mm(vr) / MIL for k in ("viaOuterdiameterMin", "viaInnerdiameterMin"))
    wv = R.get("via")
    if not wv:
        rep.add("设计规则", "过孔外径/内径最小（未指定要求，只列现值）", INFO, "当前 %.2f / %.2f mil" % (vo, vi))
    else:
        rep.add("设计规则", "过孔外径/内径最小 %s/%smil" % (wv["outer_min_mil"], wv["inner_min_mil"]), OK if abs(vo - wv["outer_min_mil"]) < 0.05 and abs(vi - wv["inner_min_mil"]) < 0.05 else BAD, "当前 %.2f / %.2f mil" % (vo, vi))


def check_outline(cfg, rep):
    b = cfg["board"]
    info = run(r'''
const pls = await eda.pcb_PrimitivePolyline.getAll(); const out = [];
for (const p of pls) { if (p.layer !== 11) continue; const bb = await eda.pcb_Primitive.getPrimitivesBBox([p.primitiveId]);
  out.push({ lock: p.primitiveLock, w: p.lineWidth, bb: [bb.minX, bb.minY, bb.maxX, bb.maxY], src: p.polygon ? p.polygon.getSource() : null }); }
return { o: out, origin: await eda.pcb_Document.getCanvasOrigin() };''')
    title = "%g×%g、R%g、线宽 %g、锁定" % (b["width"], b["height"], b["radius"], b["outline_width"])
    if not info["o"]:
        rep.add("板框", title, BAD, "板框层（11）上没有折线；手画的线段+圆弧板框请人工核对")
        return
    area = lambda o: (o["bb"][2] - o["bb"][0]) * (o["bb"][3] - o["bb"][1])
    objs = sorted(info["o"], key=area, reverse=True)
    o, extra = objs[0], objs[1:]
    w = o["w"] * MIL
    bb = [v * MIL for v in o["bb"]]
    size = (bb[2] - bb[0] - w, bb[3] - bb[1] - w)
    src = o.get("src") or []
    r = src[6] * MIL if len(src) >= 7 and src[0] == "R" else None
    ll = (bb[0] + w / 2, bb[1] + w / 2)
    org = info["origin"] or {}
    probs, notes = [], []
    if abs(size[0] - b["width"]) > 0.01 or abs(size[1] - b["height"]) > 0.01:
        probs.append("尺寸 %.3f×%.3f" % size)
    if r is None:
        notes.append("不是圆角矩形对象，圆角人工核对")
    elif abs(r - b["radius"]) > 0.01:
        probs.append("圆角 %.2f" % r)
    if abs(w - b["outline_width"]) > 0.001:
        probs.append("线宽 %.3f" % w)
    if not o["lock"]:
        probs.append("未锁定")
    want = b.get("origin") or (0, 0)
    if any(want):
        notes.append("原点不在板框左下角（左下角在 %s），按 board.json 的 origin 处理" % (tuple(round(v, 2) for v in ll),))
    elif abs(ll[0]) > 0.01 or abs(ll[1]) > 0.01 or abs(org.get("offsetX", 0)) > 0.01 or abs(org.get("offsetY", 0)) > 0.01:
        probs.append("原点不在左下角（板框左下 %s，画布偏移 %s）" % (tuple(round(v, 3) for v in ll), org))
    if extra:
        notes.append("板框层另有 %d 个对象（开槽？人工看）" % len(extra))
    rep.add("板框", title, BAD if probs else (WARN if notes else OK),
            "；".join(probs + notes) or "尺寸 %.2f×%.2f，R%.2f，线宽 %.3f，已锁定" % (size[0], size[1], r or 0, w))


def check_fixed(cfg, d, rep):
    cm = {c["d"]: c for c in d["comps"]}
    groups = collections.OrderedDict()
    for f in cfg["fixed"]:
        groups.setdefault(f.get("group", f["ref"]), []).append(f)
    for g, fs in groups.items():
        probs = []
        for f in fs:
            c = cm.get(f["ref"])
            if not c:
                probs.append("%s 不存在" % f["ref"]); continue
            x, y, r = c["x"] * MIL, c["y"] * MIL, round(c["r"]) % 360
            fx, fy = f.get("x"), f.get("y")
            if (fx is not None and abs(x - fx) > 0.01) or (fy is not None and abs(y - fy) > 0.01):
                probs.append("%s 在 (%.3f,%.3f) 应为 (%s,%s)" % (f["ref"], x, y, "不限" if fx is None else fx, "不限" if fy is None else fy))
            if f.get("rot") is not None and r != f["rot"] % 360:
                probs.append("%s 角度 %s 应为 %s" % (f["ref"], r, f["rot"]))
            if f.get("lock", True) and not c["lock"]:
                probs.append("%s 未锁定" % f["ref"])
        rep.add("指定坐标", "%s 坐标/角度/锁定" % g, BAD if probs else OK, "；".join(probs) or "、".join(f["ref"] for f in fs) + " 全部正确")


def check_components(cfg, d, items, rep):
    bp = geom.board_poly()
    bottom = [c["d"] for c in d["comps"] if c["layer"] != 1]
    rep.add("硬约束", "器件全部在顶层", BAD if bottom else OK, "底层器件：%s" % bottom if bottom else "%d 个器件全在顶层" % len(d["comps"]))
    out_pads, out_bb = [], []
    allow = set(cfg.get("allow_outside", []))
    tol = cfg["board"]["outline_width"] / 2 + 0.01
    X0, Y0, X1, Y1 = boardcfg.bounds(cfg)
    rect = box(X0 - tol, Y0 - tol, X1 + tol, Y1 + tol)
    for c in d["comps"]:
        if c["d"] in allow:
            continue
        pg = [it.g for it in items if it.kind in ("pad", "hole") and it.ref and it.ref[0] == c["d"]]
        if pg and not bp.contains(unary_union(pg)):
            out_pads.append(c["d"])
        if not rect.contains(box(*[v * MIL for v in c["bb"]])):
            out_bb.append(c["d"])
    rep.add("硬约束", "器件不超出板外", BAD if out_pads else (WARN if out_bb else OK),
            ("焊盘出板：%s" % out_pads) if out_pads else ("外形框超出板框：%s（确认是否允许出板，允许的写进 board.json 的 allow_outside）" % out_bb if out_bb else "全部在板内" + ("（已允许出板：%s）" % sorted(allow) if allow else "")))
    names = sorted(c["d"] for c in d["comps"])
    bb = {c["d"]: [v * MIL for v in c["bb"]] for c in d["comps"]}
    ov = []
    for i, a in enumerate(names):
        for b2 in names[i + 1:]:
            A, B = bb[a], bb[b2]
            ox = min(A[2], B[2]) - max(A[0], B[0]); oy = min(A[3], B[3]) - max(A[1], B[1])
            if ox > 0.05 and oy > 0.05:
                ov.append("%s-%s(%.2f)" % (a, b2, min(ox, oy)))
    rep.add("整体设计", "器件不重叠（外形框）", WARN if ov else OK, ("重叠：" + "、".join(ov[:15])) if ov else "0 处")


def check_routing(cfg, d, items, rep, gnd_components):
    grounds = boardcfg.ground_nets(cfg)
    segs = quality.tracks_mm(d)
    split = geom.connectivity(items)
    plane = set(cfg.get("plane_nets") or [])          # 靠内层平面 / 铺铜连通的电源网络（多层板）：这里只看导线，不判它们
    split = {n: v for n, v in split.items() if n not in plane} if isinstance(split, dict) else [n for n in split if n not in plane]
    msg = "信号和电源网络全部连通" if not split else "未连通：%s" % list(split)[:12]
    if plane:
        msg += "；平面网络 %s 靠铺铜连通，用 pours.py islands --net <网络> 查" % sorted(plane)
    if gnd_components is not None:
        msg += "；地连通分量最多 %d" % gnd_components
    rep.add("布线", "布通率 100%", BAD if split or (gnd_components or 1) > 1 else OK, msg)
    vc = quality.vias_per_net(d)
    pw = set(cfg["power_nets"])
    over = {n: c for n, c in vc.items() if n not in pw and c > cfg["signal_via_budget"]}
    used = {n: c for n, c in vc.items() if n not in pw}
    rep.add("布线", "信号线过孔不超过 %d 个" % cfg["signal_via_budget"], BAD if over else OK,
            ("超标：%s" % over) if over else "用过孔的信号网络 %d 个，最多 %d 个" % (len(used), max(used.values()) if used else 0))
    top = cfg["top_only_nets"]
    if top:
        bad = []
        for n in top:
            ls = [s for s in segs if s[0] == n]
            if any(s[1] != 1 for s in ls) or vc.get(n, 0):
                bad.append("%s(底层段 %d, 过孔 %d)" % (n, sum(1 for s in ls if s[1] != 1), vc.get(n, 0)))
        rep.add("布线", "指定网络只走顶层、不打孔", BAD if bad else OK, "；".join(bad) or "%d 个网络全部顶层 0 过孔" % len(top))
    acute, right = quality.corners(segs)
    odd = quality.non45(segs)
    rep.add("整体设计", "无直角、锐角；只用 45° 线", BAD if (acute or right) else (WARN if odd else OK),
            "锐角 %d、直角 %d、非 45° 线段 %d %s" % (len(acute), len(right), len(odd), (acute + right)[:6]))
    ws = quality.width_summary(segs, pw)
    _pr = cfg["rules"].get("pwr_rule") or {}
    pmin = _pr["min_mil"] * MIL if _pr.get("min_mil") else cfg["widths_mm"]["power_min"]   # 没给电源规则（自定板）时用 widths_mm.power_min
    # 信号线最细按 board.json rules.track_min_mil；没填才用 widths_mm.signal_min
    smin = cfg["rules"]["track_min_mil"] * MIL if cfg["rules"].get("track_min_mil") else cfg["widths_mm"]["signal_min"]
    low = {n: v for n, v in ws["power_min"].items() if v < pmin - 1e-4}
    rep.add("布线", "信号线 ≥%gmm，电源线 ≥%gmm" % (smin, pmin), BAD if (ws["signal_min"] is not None and ws["signal_min"] < smin - 1e-4) or low else INFO,
            "信号最细 %s mm；电源各网络最细 %s；电源线宽分布 %s（人工看电源流向是否清晰）" % (ws["signal_min"], ws["power_min"], ws["power_hist"]))
    # 走线穿焊盘、过孔打在焊盘上
    pads = [it for it in items if it.kind == "pad"]
    ptree = STRtree([p.g for p in pads])
    through, vinpad = [], []
    for it in items:
        if it.kind == "track":
            x1, y1, x2, y2 = it.seg
            for j in ptree.query(it.g):
                p = pads[int(j)]
                if p.net != it.net or not (p.layers & it.layers):
                    continue
                inner = p.g.buffer(-0.02)
                if inner.is_empty:
                    continue
                line = LineString([(x1, y1), (x2, y2)])
                if line.intersects(inner) and not inner.contains(Point(x1, y1)) and not inner.contains(Point(x2, y2)) \
                        and line.intersection(inner).length > 0.05:
                    through.append("%s %s.%s" % (it.net, p.ref[0], p.ref[1]))
        elif it.kind == "via":
            for j in ptree.query(it.g):
                p = pads[int(j)]
                if p.g.intersects(it.g):
                    vinpad.append("%s@%s.%s" % (it.net, p.ref[0], p.ref[1]))
    rep.add("整体设计", "走线不从焊盘中间穿过", BAD if through else OK, "；".join(sorted(set(through))[:12]) or "0 处")
    allow = set(cfg.get("via_in_pad_ok", []))          # 允许打孔的焊盘，例如芯片底部散热焊盘 ["U2.33"]
    # 自动认出 QFN/QFP 底部的接地散热焊盘（≥16 脚器件上面积 ≥2mm² 的 GND 焊盘）：它往往是芯片唯一的地脚，只能在焊盘里打接地孔
    npads = collections.Counter(p.ref[0] for p in pads)
    thermal = {"%s.%s" % p.ref for p in pads if p.net in grounds and npads[p.ref[0]] >= 16 and p.g.area >= 2.0}
    epv = [v for v in vinpad if v.split("@", 1)[1] in thermal and v.split("@", 1)[0] in grounds]
    vinpad = [v for v in vinpad if v.split("@", 1)[1] not in allow and v not in epv]
    rep.add("整体设计", "过孔不打在焊盘上", BAD if vinpad else OK, "；".join(vinpad[:12]) or "0 处")
    if epv:
        rep.add("整体设计", "散热焊盘里的接地过孔", INFO, "%d 个（%s）：QFN 底部焊盘接地必需，属正常" % (len(epv), "、".join(sorted(set(v.split("@", 1)[1] for v in epv)))))
    # 线宽不大于所连焊盘宽度（允许超出 2mil）
    wide, dangling = [], []
    for it in items:
        if it.kind != "track":
            continue
        x1, y1, x2, y2 = it.seg
        for (px, py) in ((x1, y1), (x2, y2)):
            pt = Point(px, py)
            for j in ptree.query(pt.buffer(0.01)):
                p = pads[int(j)]
                if p.net == it.net and (p.layers & it.layers) and p.g.contains(pt):
                    b = p.g.minimum_rotated_rectangle.exterior.coords
                    e1 = math.dist(b[0], b[1]); e2 = math.dist(b[1], b[2])
                    if it.w > min(e1, e2) + 2 * MIL + 1e-4:
                        wide.append("%s %s.%s 线宽%.3f>焊盘宽%.3f" % (it.net, p.ref[0], p.ref[1], it.w, min(e1, e2)))
    rep.add("整体设计", "导线宽度不大于焊盘宽度（+2mil 以内）", BAD if wide else OK, "；".join(sorted(set(wide))[:10]) or "0 处")
    # 断头线：导线端点碰不到同网络的任何焊盘/过孔/别的导线
    same = collections.defaultdict(list)
    for it in items:
        if it.kind in ("track", "via", "pad", "hole"):
            same[it.net].append(it)
    for it in items:
        if it.kind != "track" or it.net in grounds:
            continue
        x1, y1, x2, y2 = it.seg
        for (px, py) in ((x1, y1), (x2, y2)):
            pt = Point(px, py).buffer(max((it.w or 0) / 2, 0.02))   # 线头那一圈碰到别的铜就算接上
            if not any(o is not it and (o.layers & it.layers) and o.g.intersects(pt) for o in same[it.net]):
                dangling.append("%s@(%.2f,%.2f)" % (it.net, px, py))
    _plane = set(cfg.get("plane_nets") or [])            # 多层板：靠铺铜 / 平面连通的电源网络，线头落在铺铜里不算断头（这里没有填充数据，不查）
    dangling = [x for x in dangling if x.split("@")[0] not in _plane]
    rep.add("整体设计", "没有断头线（导线端点悬空）", BAD if dangling else OK, "；".join(dangling[:10]) or "0 处（地%s 靠铺铜，不查）" % ("".join("、" + n for n in sorted(_plane))))


def _dist_to_edge(cfg, pts):
    e = geom.board_poly().exterior
    return min(e.distance(Point(p)) for p in pts)


def check_blocks(cfg, d, items, rep, top_gnd_fill):
    grounds = boardcfg.ground_nets(cfg)
    P = {}
    for c in d["comps"]:
        for p in c["pads"]:
            P[(c["d"], str(p[0]))] = (p[1] * MIL, p[2] * MIL, p[3])
    cm = {c["d"]: c for c in d["comps"]}
    # 晶振
    for x in cfg.get("crystals", []):
        if x["ref"] not in cm:
            continue
        cx, cy = cm[x["ref"]]["x"] * MIL, cm[x["ref"]]["y"] * MIL
        pp = [P.get((x["mcu"], str(n))) for n in x["pins"]]
        if not all(pp):
            rep.add("晶振", "%s 靠近 MCU" % x["ref"], WARN, "board.json crystals 里的 MCU 引脚 %s 不存在" % x["pins"]); continue
        dm = min(math.hypot(cx - q[0], cy - q[1]) for q in pp)
        de = _dist_to_edge(cfg, [(p[1] * MIL, p[2] * MIL) for p in cm[x["ref"]]["pads"]])
        rep.add("晶振", "%s 靠近 MCU、不在板边" % x["ref"], WARN if dm > 10 or de < 2 else OK, "到 MCU 晶振脚 %.1f mm，到板边 %.1f mm" % (dm, de))
    if cfg.get("crystals"):
        xb = [box(*[v * MIL for v in cm[x["ref"]]["bb"]]) for x in cfg["crystals"] if x["ref"] in cm]
        kz = [k for k in cfg["keepouts"] if k["layer"] == 2 and 5 in k.get("rules", [5]) and any(box(*k["rect"]).intersects(b) for b in xb)]
        rep.add("晶振", "晶振区底层禁走线（避免底层走线）、顶层包地", OK if kz else WARN, "禁走线区 %s；顶层包地人工看铺铜图" % [k.get("name") for k in kz])
    # DC-DC
    dc = cfg.get("dcdc")
    if dc and dc.get("ic") in cm and (dc["ic"], str(dc.get("in_pin"))) not in P:
        rep.add("DC-DC", "DC-DC 布局", WARN, "board.json dcdc.in_pin=%s 在 %s 上不存在" % (dc.get("in_pin"), dc["ic"]))
    elif dc and dc.get("ic") in cm:
        ic = dc["ic"]
        pin_in = P[(ic, str(dc["in_pin"]))]
        ins = ["%s→IN %.1fmm" % (c, min(math.hypot(P[(c, k)][0] - pin_in[0], P[(c, k)][1] - pin_in[1]) for k in ("1", "2"))) for c in dc.get("in_caps", []) if (c, "1") in P]
        lx = (cm[dc["inductor"]]["x"] * MIL, cm[dc["inductor"]]["y"] * MIL) if dc.get("inductor") in cm else None
        outs = ["%s→L %.1fmm" % (c, math.hypot(cm[c]["x"] * MIL - lx[0], cm[c]["y"] * MIL - lx[1])) for c in dc.get("out_caps", []) if c in cm and lx]
        ind = cm.get(dc.get("inductor"))
        kz = []
        if ind:
            ib = box(*[v * MIL for v in ind["bb"]])
            kz = [(k.get("name"), k["layer"]) for k in cfg["keepouts"] if box(*k["rect"]).intersects(ib)]
        gnd_ok = "未检查"
        if top_gnd_fill is not None and dc.get("gnd_pin"):
            gnd_pads = [P[(c, k)] for c in dc.get("in_caps", []) + dc.get("out_caps", []) for k in ("1", "2") if (c, k) in P and P[(c, k)][2] in grounds]
            ic_g = P.get((ic, str(dc["gnd_pin"])), (0, 0, None))
            objs = [g for g in top_gnd_fill.geoms] if hasattr(top_gnd_fill, "geoms") else [top_gnd_fill]
            objs += [it.g for it in items if it.net in grounds and it.kind == "track" and 1 in it.layers]
            un = unary_union(objs)
            parts = list(un.geoms) if hasattr(un, "geoms") else [un]
            def comp_of(pt):
                for k, g in enumerate(parts):
                    if g.distance(Point(pt[0], pt[1])) < 0.05:
                        return k
                return None
            ci = comp_of(ic_g)
            bad = [i for i, g in enumerate(gnd_pads) if comp_of(g) != ci]
            gnd_ok = "电容地与芯片地在顶层连通" if ci is not None and not bad else "有 %d 个电容地焊盘在顶层与芯片地不连通" % len(bad)
        rep.add("DC-DC", "输入电容靠 IN、电感净空、输出电容靠电感、先大后小、地在顶层回流", INFO,
                "；".join(ins + outs) + "；电感净空区 %s；%s（先大后小看电流方向，人工确认）" % (kz, gnd_ok))
    # 去耦
    dec = cfg.get("decaps", [])
    if dec:
        res = []
        bad = 0
        for e in dec:
            pin = P.get((e["ref"], str(e["pin"])))
            if not pin or (e["cap"], "1") not in P:
                continue
            dist = min(math.hypot(P[(e["cap"], k)][0] - pin[0], P[(e["cap"], k)][1] - pin[1]) for k in ("1", "2"))
            thru = _through_cap(items, e, dec, P)
            if not thru:
                bad += 1
            res.append("%s→%s.%s %.1fmm%s" % (e["cap"], e["ref"], e["pin"], dist, "" if thru else "（电源没先经过电容）"))
        rep.add("去耦", "靠近引脚摆放，电源先经过电容再进引脚", BAD if bad else OK, "；".join(res))
    # LED
    leds = [c for c in d["comps"] if c["d"].startswith("LED")]
    if len(leds) > 1:
        xs = {round(c["x"] * MIL, 1) for c in leds}; ys = {round(c["y"] * MIL, 1) for c in leds}
        rep.add("布局", "LED 摆放整齐", OK if len(xs) == 1 or len(ys) == 1 else WARN, "x=%s y=%s" % (sorted(xs), sorted(ys)))


def _through_cap(items, e, dec, P):
    """电源是否先经过电容再进引脚：把该网络所有去耦电容焊盘「挖掉」（导线在焊盘里的部分也去掉），
    看引脚还能不能够到过孔或别的器件。够不着 = 电源只能从电容焊盘过来 = 合格。
    （导线落在电容焊盘里互相碰到属于正常连接方式，必须挖掉焊盘区域再判断，否则会误报。）"""
    net = P[(e["ref"], str(e["pin"]))][2]
    caps = {x["cap"] for x in dec}
    cap_polys = {l: unary_union([it.g for it in items if it.kind == "pad" and it.net == net and it.ref[0] in caps and l in it.layers]) for l in sorted({l for it in items for l in it.layers})}   # 所有铜层（多层板的内层也有导线）
    nodes = []
    for it in items:
        if it.net != net or (it.kind == "pad" and it.ref[0] in caps):
            continue
        if it.kind == "track":
            l = next(iter(it.layers))
            g = it.g.difference(cap_polys[l]) if not cap_polys[l].is_empty else it.g
            for part in (g.geoms if hasattr(g, "geoms") else [g]):
                if not part.is_empty:
                    nodes.append((it.kind, it.layers, part, it.ref))
        else:
            nodes.append((it.kind, it.layers, it.g, it.ref))
    start = next((i for i, n in enumerate(nodes) if n[0] == "pad" and n[3][0] == e["ref"] and str(n[3][1]) == str(e["pin"])), None)
    if start is None:
        return True
    tree = STRtree([n[2] for n in nodes])
    seen, stack = {start}, [start]
    while stack:
        i = stack.pop()
        for j in tree.query(nodes[i][2]):
            j = int(j)
            if j in seen or not (nodes[i][1] & nodes[j][1]) or not nodes[i][2].intersects(nodes[j][2]):
                continue
            seen.add(j); stack.append(j)
    for i in seen:
        k, layers, g, ref = nodes[i]
        if k == "via" or (k == "pad" and ref[0] != e["ref"]):
            return False
    return True


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("--no-dump", action="store_true"); ap.add_argument("--no-drc", action="store_true")
    ap.add_argument("--no-proj", action="store_true"); ap.add_argument("--no-pours", action="store_true")
    ap.add_argument("--stage", choices=["place", "route", "full"], default="full",
                    help="place：布局完就查（规则/板框/固定坐标/重叠/晶振/DC-DC/去耦距离），route：布线完再查（加连通/过孔/拐角/线宽/穿焊盘），full：全部")
    ap.add_argument("--offline", action="store_true", help="不连 EDA，只用 work 目录里已有的 pcb_dump.json 查几何项（规则、铺铜、泪滴、丝印、官方 DRC 都不查）")
    a = ap.parse_args()
    if a.stage != "full" or a.offline:
        a.no_drc = a.no_proj = a.no_pours = True
    cfg = boardcfg.setup(a, require=True)
    if a.offline:
        a.no_dump = True
    else:
        require_doc("pcb", a.doc)
    if not cfg["power_nets"]:
        nc = cfg["rules"].get("net_class") or {}
        cfg["power_nets"] = sorted(set(boardcfg.ground_nets(cfg)) | set(nc.get("nets") or []))
        print("注意：board.json 没填 power_nets，按地网络 + 网络类成员处理：%s（开关节点等请补进 power_nets）" % cfg["power_nets"])
    geom.configure(cfg)
    dp = boardcfg.wpath(a, "pcb_dump.json")
    if not a.no_dump:
        dump_pcb.dump(dp)
    items, pads, d = geom.load_items(dp)
    rep = Report()
    if d.get("arcs"):
        rep.add("提示", "含圆弧导线", WARN, "%d 段圆弧没参与连通/角度/线宽检查，人工看" % len(d["arcs"]))
    if not a.offline:
        check_rules(cfg, rep)
        check_outline(cfg, rep)
    check_fixed(cfg, d, rep)
    check_components(cfg, d, items, rep)
    gnd_n, top_fill = None, None
    if not a.no_pours:
        import pours
        try:
            tops = []
            for net in boardcfg.ground_nets(cfg):
                n, _, isl = pours.islands(cfg, dp, net=net)
                layers = collections.Counter(l for l, _, _, _ in isl)
                want = {p["layer"] for p in cfg["pours"] if p["net"] == net}
                rep.add("铺铜", "%s 按要求铺铜、连成一片" % net, OK if all(layers.get(l) for l in want) and n == 1 else BAD,
                        "各层填充块 %s；连通分量 %d" % (dict(layers), n))
                tops += [g for l, g, _, _ in isl if l == 1]
                gnd_n = max(gnd_n or 0, n)
            top_fill = unary_union(tops)
        except Exception as e:
            rep.add("铺铜", "地铺铜", WARN, "读取铺铜失败：%s" % e)
    if a.stage != "place":
        check_routing(cfg, d, items, rep, gnd_n)
    check_blocks(cfg, d, items, rep, top_fill)
    if a.stage != "full" or a.offline:
        if a.offline:
            rep.add("提示", "离线模式", INFO, "规则、板框、铺铜、泪滴、丝印和官方 DRC 没有检查，连上 EDA 再跑一次完整审板")
        return _finish(a, cfg, rep)
    if not a.no_proj:
        import projfile
        try:
            _, data = projfile.download()
            u, doc = projfile.pcb_doc(projfile.documents(data))
            t = projfile.teardrop_report(doc, d)
            rep.add("泪滴", "添加圆弧或线条泪滴", OK if t["teardrops"] and not t["vias_without_teardrop"] else (WARN if t["teardrops"] else BAD),
                    "已保存文件里泪滴 %d 个；接导线却没泪滴的过孔 %d 个；悬空泪滴 %d 个（只统计已保存的版本）" % (t["teardrops"], len(t["vias_without_teardrop"]), t["dangling"]))
        except Exception as e:
            rep.add("泪滴", "添加圆弧或线条泪滴", WARN, "读取工程文件失败：%s" % e)
    import silk
    try:
        v = silk.verify(cfg, dp)
        rep.add("丝印", "字体字号统一（%s、≥%s mil）" % (cfg["silk"]["font"] or "不限", cfg["silk"]["size_mil"] or "不限"), BAD if any("字体" in x or "字号" in x for x in v["rule_problems"]) else OK, "字体 %s 字号 %s" % (v["fonts"], v["sizes"]))
        rep.add("丝印", "顶层丝印、朝向 ≤2 个、整齐", BAD if any("朝向" in x or "顶层" in x for x in v["rule_problems"]) else OK, "朝向 %s 层 %s（整齐与否人工看）" % (v["rotations"], v["layers"]))
        on_pad = [x for x in v["issues"] if x[0].startswith("压") or (x[0] == "叠器件外形框" and x[3] >= 2.0)]
        rep.add("整体设计", "丝印不压焊盘/过孔、不重叠、不出板", BAD if on_pad else (WARN if v["issues"] else OK), "%d 处 %s" % (len(v["issues"]), v["issues"][:8]))
        S = cfg["silk"]
        strings = set(run("return (await eda.pcb_PrimitiveString.getAll(%d)).map(s => s.text);" % S["layer"]) or [])
        want = [t["text"] for t in S["texts"]] + [t["text"] for t in S["near_part_texts"]]
        cm2 = {c["d"]: c for c in d["comps"]}
        for hl in S["header_labels"]:
            if hl["ref"] in cm2:
                want += [t[0] for t in silk.header_rows(cfg, cm2[hl["ref"]], hl)]
        miss = [t for t in want if t not in strings]
        if want:
            rep.add("丝印", "接口、按键、排针的提示文字", BAD if miss else OK, ("缺少：%s" % miss) if miss else "都在；全部自由文字 %d 个" % len(strings))
    except Exception as e:
        rep.add("丝印", "丝印检查", WARN, "失败：%s" % e)
    if not a.no_drc:
        r = run("return await eda.pcb_Drc.check(true, false, true);", timeout=600)
        boardcfg.write_json(boardcfg.wpath(a, "drc_last.json"), r)
        import drc as _drc
        cnt, _ = _drc.summarize(r)
        rep.add("硬约束", "PCB DRC 完全无错误", OK if not r else BAD, "0 错误" if not r else dict(cnt))
    rep.add("人工看", "布局整齐美观、紧凑均匀；电源流向清晰；接口丝印位置合理", INFO, "看 PCB-顶层与丝印 导出图（silk.py pdf）")
    return _finish(a, cfg, rep)


def _finish(a, cfg, rep):
    lines = ["# 审板报告：%s" % (cfg.get("name") or ""), "", "✅ 通过　⚠️ 提醒　❌ 不通过　👀 只列数据，人工判断", "", "| 类别 | 检查项 | 结果 | 说明 |", "|---|---|---|---|"]
    for r in rep.rows:
        lines.append("| %s | %s | %s | %s |" % (r["cat"], r["item"], r["status"], str(r["detail"]).replace("|", "/")))
    bad = [r for r in rep.rows if r["status"] == BAD]
    lines += ["", "**不通过 %d 项，提醒 %d 项。**" % (len(bad), sum(1 for r in rep.rows if r["status"] == WARN))]
    with open(boardcfg.wpath(a, "audit.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    boardcfg.write_json(boardcfg.wpath(a, "audit.json"), rep.rows, indent=1)
    for r in rep.rows:
        print("[%s] %s：%s  %s" % (LABEL[r["status"]], r["cat"], r["item"][:40], str(r["detail"])[:150]))
    print("\n不通过 %d 项 → %s" % (len(bad), boardcfg.wpath(a, "audit.md")))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
