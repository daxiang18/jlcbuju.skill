"""布线前的拓扑体检：一颗芯片（通常是 MCU）的信号扇出到各目标时，
① 哪些网络的顺序和目标顺序是反的（同层画必然交叉，要换层或绕到对方端点外侧）；
② 哪些已经画好的长线横在这片区域里（底层的会挡住换层，顶层粗线会挡住顶层穿越）；
③ 每个信号网络还剩几个过孔预算、要在相邻车道上打孔时车道至少隔多宽。

布线返工最常见的两个原因：芯片引脚顺序和目标器件的摆放顺序反着，底层电源主干又横穿换层区。
这个脚本把这两件事在动手前就摆出来。

用法（只读 dump，不连 EDA）：
  python topo.py --src U2                          # 全部信号网络（power_nets 以外）
  python topo.py --src U2 --nets SDA,SCL,EN1,EN2   # 只看几个网络
  python topo.py --src U2 --dump pcb_plan_s4.json  # 对某个规划快照体检（hplib 每次 check 都会写 pcb_plan_<tag>.json）
输出写 _work/topo_<src>.json。

判读：
- 「顺序一致」那组可以同层不交叉地扇出；「要处理」那组每个网络要么换一次层（2 个过孔），要么绕到别的网络端点外侧，
  要么挪目标器件 / 换进线端（芯片另一侧、体下通道）。
- 「挡路」里底层的长线：要换层穿过去的信号会被它拦住——先把它挪到区域边上（贴着已有底层车道走），再画信号。
- 这是按角度排序的近似：多目标网络用目标的重心算方向；它能提醒「哪里会打架」，具体怎么绕还要看图（render_pcb.py）。
"""
import argparse
import bisect
import math
import os

import boardcfg
from shapely.geometry import LineString, MultiPoint

MIL = boardcfg.MIL


def _xy(p):
    return (p[1] * MIL, p[2] * MIL)


def lis(seq):
    """不减最长子序列的下标集合（seq 已按角度容差量化，同一格算顺序一致）。"""
    tails, tails_i, prev = [], [], [-1] * len(seq)
    for i, v in enumerate(seq):
        k = bisect.bisect_right(tails, v)
        if k == len(tails):
            tails.append(v)
            tails_i.append(i)
        else:
            tails[k], tails_i[k] = v, i
        prev[i] = tails_i[k - 1] if k else -1
    out, i = set(), (tails_i[-1] if tails_i else -1)
    while i >= 0:
        out.add(i)
        i = prev[i]
    return out


def side_of(comp, xy):
    bb = [v * MIL for v in comp["bb"]]
    cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
    w, h = max(bb[2] - bb[0], 1e-6), max(bb[3] - bb[1], 1e-6)
    dx, dy = (xy[0] - cx) / w, (xy[1] - cy) / h
    if abs(dx) >= abs(dy):
        return "右" if dx > 0 else "左"
    return "上" if dy > 0 else "下"


def analyze(cfg, d, src, nets=None, min_len=4.0, wide=0.4, tol_deg=3.0):
    comps = {c["d"]: c for c in d["comps"]}
    if src not in comps:
        raise SystemExit("dump 里没有器件 %s" % src)
    c = comps[src]
    cx, cy = c["x"] * MIL, c["y"] * MIL
    power = set(cfg.get("power_nets") or []) | set(boardcfg.ground_nets(cfg))
    first = {}
    for p in c["pads"]:
        net = p[3]
        if net and net not in power and (not nets or net in nets) and net not in first:
            first[net] = (_xy(p), str(p[0]))
    rows = []
    for net, (xy, num) in first.items():
        dst = [_xy(p) + (cc["d"], str(p[0])) for cc in d["comps"] if cc["d"] != src for p in cc["pads"] if p[3] == net]
        if not dst:
            continue
        gx, gy = sum(q[0] for q in dst) / len(dst), sum(q[1] for q in dst) / len(dst)
        rows.append({"net": net, "pin": num, "side": side_of(c, xy), "xy": [round(xy[0], 2), round(xy[1], 2)],
                     "to": sorted({q[2] for q in dst}), "dst": [[round(q[0], 2), round(q[1], 2), q[2], q[3]] for q in dst],
                     "a_pin": math.atan2(xy[1] - cy, xy[0] - cx), "a_dst": math.atan2(gy - cy, gx - cx)})
    if len(rows) < 2:
        return {"src": src, "rows": rows, "keep": [], "fix": [], "pairs": [], "blockers": []}
    rows.sort(key=lambda r: r["a_pin"])
    n = len(rows)
    gaps = [((rows[(i + 1) % n]["a_pin"] - rows[i]["a_pin"]) % (2 * math.pi), i) for i in range(n)]
    _, i0 = max(gaps)
    order = rows[i0 + 1:] + rows[:i0 + 1]          # 从引脚最大空档之后开始，逆时针
    start = order[0]["a_pin"]
    tol = math.radians(tol_deg)   # 目标方向差不到这么多（比如同一颗芯片上相邻两脚）算并列，不算顺序反
    seq = [round(((r["a_dst"] - start) % (2 * math.pi)) / tol) for r in order]
    keep_i = lis(seq)
    pairs = [(order[x]["net"], order[y]["net"]) for x in range(n) for y in range(x + 1, n) if seq[x] > seq[y]]
    fix = [order[k] for k in range(n) if k not in keep_i]
    # 挡路：要处理的那些网络「源引脚 + 目标焊盘」的凸包里，别的网络已经画好的长线
    pts = [tuple(r["xy"]) for r in fix] + [(q[0], q[1]) for r in fix for q in r["dst"]]
    blockers = []
    if len(pts) >= 3:
        region = MultiPoint(pts).convex_hull.buffer(1.0)
        fixnets = {r["net"] for r in fix}
        agg = {}
        for t in d["tracks"]:
            _pid, net, layer, x1, y1, x2, y2, w = t[:8]
            if net in fixnets:
                continue
            seg = LineString([(x1 * MIL, y1 * MIL), (x2 * MIL, y2 * MIL)])
            inside = seg.intersection(region).length
            if inside < 1e-3:
                continue
            a = agg.setdefault((net, layer), {"net": net, "layer": layer, "inside_mm": 0.0, "w": 0.0, "xs": [], "ys": []})
            a["inside_mm"] += inside
            a["w"] = max(a["w"], w * MIL)
            a["xs"] += [x1 * MIL, x2 * MIL]
            a["ys"] += [y1 * MIL, y2 * MIL]
        for a in agg.values():
            if a["inside_mm"] < min_len:
                continue
            if a["layer"] == 2 or a["w"] >= wide:
                blockers.append({"net": a["net"], "layer": "底层" if a["layer"] == 2 else "顶层", "w": round(a["w"], 3),
                                 "inside_mm": round(a["inside_mm"], 1),
                                 "span": [round(min(a["xs"]), 1), round(min(a["ys"]), 1), round(max(a["xs"]), 1), round(max(a["ys"]), 1)]})
        blockers.sort(key=lambda b: (b["layer"] != "底层", -b["inside_mm"]))
    # 过孔预算
    budget = cfg.get("signal_via_budget", 2)
    used = {}
    for v in d["vias"]:
        used[v[1]] = used.get(v[1], 0) + 1
    vr = cfg["via_mm"]["dia"] / 2
    clr = cfg["rules"].get("track_clearance_mil", 6) * MIL
    tw = cfg["rules"].get("track_min_mil", 8) * MIL
    lane = round(vr + clr + tw / 2 + 0.01, 2)
    for r in order:
        r["vias_used"] = used.get(r["net"], 0)
        r["vias_left"] = max(0, budget - r["vias_used"])
        r["a_pin_deg"], r["a_dst_deg"] = round(math.degrees(r["a_pin"]), 1), round(math.degrees(r["a_dst"]), 1)
    return {"src": src, "order": [{k: r[k] for k in ("net", "pin", "side", "to", "a_pin_deg", "a_dst_deg", "vias_used", "vias_left")} for r in order],
            "keep": [order[k]["net"] for k in sorted(keep_i)], "fix": [r["net"] for r in fix], "pairs": pairs,
            "blockers": blockers, "lane_min_mm": lane}


def report(res):
    print("源器件 %s：%d 个信号网络（按引脚逆时针排列）" % (res["src"], len(res.get("order", []))))
    for r in res.get("order", []):
        mark = "  " if r["net"] in res["keep"] else "× "
        print("  %s%-14s 脚%-4s %s侧  →  %-28s 引脚 %6.1f°  目标 %6.1f°  过孔已用 %d / 还剩 %d"
              % (mark, r["net"], r["pin"], r["side"], "、".join(r["to"])[:28], r["a_pin_deg"], r["a_dst_deg"], r["vias_used"], r["vias_left"]))
    print("\n顺序一致、可同层扇出：%s" % ("、".join(res["keep"]) or "无"))
    print("要处理（换一次层 = 2 个过孔，或绕到端点外侧、换进线端）：%s" % ("、".join(res["fix"]) or "无"))
    if res["pairs"]:
        print("互相顺序反的网络对 %d 对：%s" % (len(res["pairs"]), "；".join("%s 和 %s" % p for p in res["pairs"][:12])))
    if res["blockers"]:
        print("\n挡路的已有走线（在上面那片区域里）：")
        for b in res["blockers"]:
            print("  %s %-14s 线宽 %.2f  区域内 %.1f mm  范围 %s%s" % (b["layer"], b["net"], b["w"], b["inside_mm"], b["span"],
                  "  ← 换层要从它上面跨，先挪到区域边上" if b["layer"] == "底层" else "  ← 顶层穿不过去"))
    elif res["fix"]:
        print("\n区域里没有挡路的长线：要处理的网络可以直接规划换层。")
    if res["fix"]:
        print("\n要在相邻车道上打孔：孔心到旁边车道中心至少 %.2f mm，车道间距按 0.85 mm 左右排更从容。" % res["lane_min_mm"])


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("--src", required=True, help="扇出的源器件位号，例如 U2")
    ap.add_argument("--nets", default=None, help="只看这些网络（逗号分隔）；默认 power_nets 以外的全部信号")
    ap.add_argument("--dump", default="pcb_dump.json", help="dump 或规划快照文件名（在 work 目录里）")
    ap.add_argument("--min-len", type=float, default=4.0, help="区域内长度超过多少毫米才算挡路")
    a = ap.parse_args()
    cfg = boardcfg.setup(a)
    path = a.dump if os.path.isabs(a.dump) else boardcfg.wpath(a, a.dump)
    d = boardcfg.read_json(path)
    nets = set(x.strip() for x in a.nets.split(",")) if a.nets else None
    res = analyze(cfg, d, a.src, nets, a.min_len)
    report(res)
    boardcfg.write_json(boardcfg.wpath(a, "topo_%s.json" % a.src), res, indent=1)


if __name__ == "__main__":
    main()
