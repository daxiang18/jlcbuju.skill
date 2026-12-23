"""从当前打开的 PCB 生成 board.json 草稿：板框、器件、网络、安装孔、去耦电容、晶振先猜好，再由人和 AI 按需求改。只读 EDA。

用法：python init_board.py [--work _work] [--force]
规则（线宽、间距、过孔）取 EDA 现值，只代表现在设了什么，不代表项目要求；电源线规则、固定坐标、禁布区、丝印要求这些猜不出来，
要自己填。审别人的板时不填的项只列数据、不判对错。
"""
import argparse
import os
import re

import boardcfg
import dump_pcb
import edabridge
from edabridge import require_doc, run

MIL = boardcfg.MIL
POWER = re.compile(r"^(\+?\d+V\d*|\+?\d+(\.\d+)?V|V(CC|DD|BUS|IN|OUT|BAT|SS|REF|SYS)\w*|A?VDD\w*|[A-Z]*GND\w*|EARTH|PGND)$", re.I)


def guess(d, outline, rules, pours):
    comps = {c["d"]: c for c in d["comps"]}
    nets = sorted({p[3] for c in d["comps"] for p in c["pads"] if p[3]})
    pins = {n: [(c["d"], str(p[0])) for c in d["comps"] for p in c["pads"] if p[3] == n] for n in nets}
    grounds = [n for n in nets if "GND" in n.upper()]
    # 接在 5 只以上引脚上、名字像电源的才算；开关节点这类没名字的要人工补
    power = [n for n in nets if POWER.match(n)]
    holes = sorted(r for r, c in comps.items() if re.match(r"^(SCREW|MH|HOLE|H_?M)\d*", r, re.I))
    cfg = {"name": "", "_说明": "init_board.py 生成的草稿。逐项核对后再用；坐标 mm。"}
    cfg["board"] = outline or {"width": 50, "height": 50, "radius": 0, "outline_width": 0.254}
    if not any(cfg["board"].get("origin") or ()):
        cfg["board"].pop("origin", None)
    cfg["rules"] = rules
    cfg["via_mm"] = {"hole": round(rules["via"]["inner_min_mil"] * MIL, 4), "dia": round(rules["via"]["outer_min_mil"] * MIL, 4)}
    cfg["clearance_mm"] = {"track": round(rules["track_clearance_mil"] * MIL, 4), "pad": 0.152, "hole": 0.176, "edge": 0.3}
    cfg["mounting_hole_prefixes"] = sorted({re.match(r"^[A-Za-z_]+", h).group(0) for h in holes}) or ["SCREW", "MH", "HOLE"]
    cfg["fixed"] = [{"ref": r, "x": round(comps[r]["x"] * MIL, 3), "y": round(comps[r]["y"] * MIL, 3), "rot": round(comps[r]["r"]) % 360, "lock": True, "group": "安装孔"} for r in holes]
    cfg["power_nets"] = power
    cfg["top_only_nets"] = []
    cfg["signal_via_budget"] = 2
    g = grounds[0] if grounds else "GND"
    cfg["pours"] = pours or [{"net": g, "layer": 1, "name": g + "_TOP"}, {"net": g, "layer": 2, "name": g + "_BOTTOM"}]
    # 去耦?：一头接电源、一头接地的两脚电容 → 最近的 5 脚以上芯片上同网络的引脚
    chips = [c for c in d["comps"] if len(c["pads"]) >= 5 and re.match(r"^(U|IC)\d", c["d"])]
    caps, used = [], set()
    for ref, c in sorted(comps.items()):
        ns = {p[3] for p in c["pads"]}
        if not re.match(r"^C\d", ref) or len(c["pads"]) != 2 or not ns & set(grounds):
            continue
        vcc = [n for n in ns if n in power and n not in grounds]
        best = None
        for ic in chips:
            for p in ic["pads"]:
                if vcc and p[3] == vcc[0] and (ic["d"], str(p[0])) not in used:
                    dist = ((p[1] - c["x"]) ** 2 + (p[2] - c["y"]) ** 2) ** .5
                    if best is None or dist < best[0]:
                        best = (dist, ic["d"], str(p[0]))
        if best:
            used.add(best[1:])
            caps.append({"cap": ref, "ref": best[1], "pin": best[2]})
    cfg["decaps"] = caps
    xs = []
    for ref, c in comps.items():
        if re.match(r"^(X|Y|XTAL)\d", ref):
            sig = {p[3] for p in c["pads"] if p[3] and p[3] not in grounds}
            for ic in chips:
                ps = [str(p[0]) for p in ic["pads"] if p[3] in sig]
                if len(ps) >= 2:
                    xs.append({"ref": ref, "mcu": ic["d"], "pins": ps[:2]})
                    cfg["top_only_nets"] += sorted(sig)
                    break
    cfg["crystals"] = xs
    cfg["silk"] = {"font": None if pours else "Arial", "size_mil": None if pours else 45, "line_width_mil": 6, "rotations": [0, 90], "layer": 3, "hide_designators": holes,
                   "texts": [], "near_part_texts": [], "header_labels": []}
    loose = sorted(n for n in nets if n not in power and re.match(r"^\$", n))
    return cfg, {"器件": len(comps), "网络": len(nets), "没命名的网络（可能有开关节点、采样端，要归到 power_nets 的请补上）": {n: pins[n][:4] for n in loose[:12]}}


def read_outline():
    o = run(r'''
const pls = await eda.pcb_PrimitivePolyline.getAll(); const out = [];
for (const p of pls) { if (p.layer !== 11) continue; const bb = await eda.pcb_Primitive.getPrimitivesBBox([p.primitiveId]);
  out.push([p.lineWidth, bb.minX, bb.minY, bb.maxX, bb.maxY, p.polygon ? p.polygon.getSource() : null]); }
return out;''') or []
    if not o:
        return None
    w, x0, y0, x1, y1, src = max(o, key=lambda r: (r[3] - r[1]) * (r[4] - r[2]))
    r = src[6] * MIL if src and len(src) >= 7 and src[0] == "R" else 0
    return {"origin": [round((x0 + w / 2) * MIL, 3), round((y0 + w / 2) * MIL, 3)], "width": round((x1 - x0 - w) * MIL, 3), "height": round((y1 - y0 - w) * MIL, 3), "radius": round(r, 3), "outline_width": round(w * MIL, 4)}


def read_rules():
    c = run("return await eda.pcb_Drc.getCurrentRuleConfiguration();", timeout=120)["config"]
    tn, tr = boardcfg.track_rule(c)
    sr, vr = boardcfg.spacing_rule(c)[1], c["Physics"]["Via Size"]["viaSize"]
    f, v = list(tr["form"]["data"].values())[0], vr["form"]
    m = lambda x, rule: round(x * boardcfg.unit_mm(rule) / MIL, 2)
    return {"track_clearance_mil": m(next(iter(sr["tables"].values()))["content"][0][0], sr),
            "track_min_mil": m(f["minValue"], tr), "track_default_mil": m(f["defaultValue"], tr),
            "pwr_rule": None, "net_class": None,
            "via": {"outer_min_mil": m(v["viaOuterdiameterMin"], vr), "inner_min_mil": m(v["viaInnerdiameterMin"], vr), "set_default": True}}


def read_pours():
    rows = run("return (await eda.pcb_PrimitivePour.getAll()).map(p => [p.net, p.layer, p.pourName || '']);") or []
    return [{"net": n, "layer": l, "name": name or "%s_%s" % (n, l)} for n, l, name in rows if n]


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("--force", action="store_true", help="覆盖已有的 board.json")
    a = ap.parse_args()
    edabridge.configure(a.work)
    path = a.board or boardcfg.wpath(a, "board.json")
    if os.path.exists(path) and not a.force:
        raise SystemExit("%s 已存在，不覆盖。要重新生成请加 --force" % path)
    os.makedirs(a.work, exist_ok=True)
    require_doc("pcb", a.doc)
    d = dump_pcb.dump(boardcfg.wpath(a, "pcb_dump.json"))
    cfg, info = guess(d, read_outline(), read_rules(), read_pours())
    boardcfg.write_json(path, cfg, indent=1)
    print("已生成 %s" % path)
    for k, v in info.items():
        print("  %s：%s" % (k, v))
    print("  电源网络：%s\n  去耦：%s\n  晶振：%s" % (cfg["power_nets"], ["%(cap)s→%(ref)s.%(pin)s" % x for x in cfg["decaps"]], [x["ref"] for x in cfg["crystals"]]))
    print("接着按项目要求改：板框、规则、固定坐标、禁布区、只走顶层的网络、丝印（字段见 references/board-json.md）")


if __name__ == "__main__":
    main()
