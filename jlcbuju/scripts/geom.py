"""离线几何库：把 pcb dump + 规划中的走线/过孔变成 shapely 几何，做间距 DRC、禁布区、连通性检查。

为什么要离线检查：嘉立创EDA 的官方 DRC 要先把线画进去才能跑，画错了还得一条条删；
离线先查，零冲突再提交，能省掉大量「画—删—重画」。离线结果和官方 DRC 偶有出入，最终以官方 DRC 为准。

单位 mm；dump 里是 mil。层号：1=顶层 2=底层（通孔焊盘/过孔两层都有）。
用法（库）：
    import boardcfg, geom
    cfg = boardcfg.load("board.json"); geom.configure(cfg)
    items, pads, d = geom.load_items("_work/pcb_dump.json")
    viol = geom.drc(items)                    # [(实际距离, 要求距离, 层, A, B)]
    split = geom.connectivity(items)          # {网络: [[焊盘...], [焊盘...]]} 只列没连通的
命令行：python geom.py [--work _work]   → 对当前 dump 做一次全量离线 DRC + 连通性报告
"""
import argparse
import collections

from shapely import affinity
from shapely.geometry import Polygon, LineString, Point, box
from shapely.strtree import STRtree

import boardcfg

MIL = boardcfg.MIL
CFG = boardcfg.load(None)
NO_WIRES = 5


def configure(cfg):
    global CFG
    CFG = cfg


def clr(kind):
    return CFG["clearance_mm"][kind]


def board_poly():
    return boardcfg.board_poly(CFG)


def keepouts():
    """[(layer, x0, y0, x1, y1, {规则})]，规则：5 禁走线 6 禁填充 7 禁铺铜 2 禁放器件"""
    out = []
    for k in CFG["keepouts"]:
        x0, y0, x1, y1 = k["rect"]
        out.append((k["layer"], x0, y0, x1, y1, set(k.get("rules", [NO_WIRES]))))
    return out


def pad_geom(shape, x, y, rot):
    kind = shape[0] if shape else "RECT"
    if kind in ("POLYGON", "POLY") and len(shape) >= 2 and isinstance(shape[1], list):
        # 异形焊盘（QFN 角上的倒角焊盘等）：点列是板上绝对坐标（mil），[x0, y0, 'L', x1, y1, ...]。
        # 以前按 0.6×0.6 方块近似，比 0.2 mm 宽的 QFN 角焊盘胖一圈，旁边的出线会被误报间距 0。
        nums = [v for v in shape[1] if isinstance(v, (int, float))]
        pts = [(nums[i] * MIL, nums[i + 1] * MIL) for i in range(0, len(nums) - 1, 2)]
        if len(pts) >= 3:
            g = Polygon(pts)
            return g if g.is_valid else g.buffer(0)
    w, h = (shape[1] * MIL, shape[2] * MIL) if shape and len(shape) >= 3 else (0.6, 0.6)
    if kind == "RECT" or kind == "POLY" or kind == "POLYGON":
        g = box(-w / 2, -h / 2, w / 2, h / 2)
    elif kind == "OVAL":
        if w >= h:
            g = LineString([(-(w - h) / 2, 0), ((w - h) / 2, 0)]).buffer(h / 2, quad_segs=8)
        else:
            g = LineString([(0, -(h - w) / 2), (0, (h - w) / 2)]).buffer(w / 2, quad_segs=8)
    elif kind in ("ELLIPSE", "CIRCLE"):
        g = affinity.scale(Point(0, 0).buffer(1, quad_segs=16), w / 2, h / 2)
    else:
        g = box(-w / 2, -h / 2, w / 2, h / 2)
    if rot:
        g = affinity.rotate(g, rot, origin=(0, 0))
    return affinity.translate(g, x, y)


class Item:
    __slots__ = ("kind", "net", "layers", "g", "ref", "w", "seg", "owner")

    def __init__(self, kind, net, layers, g, ref=None, w=None, seg=None, owner=None):
        self.kind, self.net, self.layers, self.g, self.ref, self.w, self.seg = kind, net, layers, g, ref, w, seg
        self.owner = owner      # 焊盘/孔所属器件位号；同一封装内部的焊盘、孔之间不做间距检查（官方 DRC 也不查）


COPPER = {1, 2}     # 铜层号。多层板：board.json 写 "copper_layers": [1, 15, 16, 2]，或由导线所在的层自动补上（过孔、插件焊盘连通全部铜层）


def load_items(dump_path):
    d = boardcfg.read_json(dump_path)
    COPPER.update(int(x) for x in (CFG.get("copper_layers") or []))
    COPPER.update(t[2] for t in d["tracks"] if isinstance(t[2], int) and 15 <= t[2] <= 46)
    items, pads = [], {}
    for c in d["comps"]:
        mount = boardcfg.is_mounting(CFG, c["d"])
        for p in c["pads"]:
            num, x, y, net, shp, rot, layer, hole = p
            x, y = x * MIL, y * MIL
            g = pad_geom(shp, x, y, rot or 0)
            layers = set(COPPER) if layer == 12 else {layer}
            net = net or ("__nc_%s_%s" % (c["d"], num))
            kind = "hole" if mount else "pad"
            items.append(Item(kind, net, set(COPPER) if mount else layers, g, ref=(c["d"], num), seg=(x, y, x, y), owner=c["d"]))
            key = (c["d"], str(num))
            if key in pads:
                key = (c["d"], str(num) + "b")
            pads[key] = (x, y, net, layers, g)
    for p in d.get("free_pads", []):      # 单独放在板上的焊盘，不属于任何器件
        num, x, y, net, shp, rot, layer = p[:7]
        x, y = x * MIL, y * MIL
        items.append(Item("pad", net or "__nc_free_%s" % p[8], set(COPPER) if layer == 12 else {layer}, pad_geom(shp, x, y, rot or 0),
                          ref=("独立焊盘", str(num or p[8])), seg=(x, y, x, y)))
    for t in d["tracks"]:
        pid, net, layer, x1, y1, x2, y2, w, lock = t
        g = LineString([(x1 * MIL, y1 * MIL), (x2 * MIL, y2 * MIL)]).buffer(w * MIL / 2, quad_segs=8)
        items.append(Item("track", net, {layer}, g, ref=pid, w=w * MIL, seg=(x1 * MIL, y1 * MIL, x2 * MIL, y2 * MIL)))
    for v in d["vias"]:
        pid, net, x, y, hole, dia = v
        items.append(Item("via", net, set(COPPER), Point(x * MIL, y * MIL).buffer(dia * MIL / 2, quad_segs=12), ref=pid,
                          seg=(x * MIL, y * MIL, x * MIL, y * MIL)))
    for i, h in enumerate(CFG["npth"]):
        x, y, r = h[:3]
        owner = h[3] if len(h) > 3 else next((c["d"] for c in d["comps"]
                                               if c["bb"][0] * MIL <= x <= c["bb"][2] * MIL and c["bb"][1] * MIL <= y <= c["bb"][3] * MIL), None)
        items.append(Item("hole", "__npth%d" % i, set(COPPER), Point(x, y).buffer(r, quad_segs=12), ref="npth%d" % i, owner=owner))
    return items, pads, d


def plan_items(lines, vias):
    """规划对象 → Item。lines: [网络, 层, x1,y1,x2,y2, 线宽]；vias: [网络, x, y, 孔径, 外径]（mm）"""
    out = []
    for i, (net, layer, x1, y1, x2, y2, w) in enumerate(lines):
        g = LineString([(x1, y1), (x2, y2)]).buffer(w / 2, quad_segs=8)
        out.append(Item("track", net, {layer}, g, ref=("new", i), w=w, seg=(x1, y1, x2, y2)))
    for i, (net, x, y, hole, dia) in enumerate(vias):
        out.append(Item("via", net, set(COPPER), Point(x, y).buffer(dia / 2, quad_segs=12), ref=("newvia", i), seg=(x, y, x, y)))
    return out


def _is_new(it):
    return isinstance(it.ref, tuple) and it.ref[0] in ("new", "newvia")


def clearance_for(a, b):
    if a.kind == "hole" or b.kind == "hole":
        return clr("hole")
    if a.kind == "pad" or b.kind == "pad":
        return clr("pad")
    return clr("track")


def drc(items, only_new=False, tol=0.002):
    """返回违例 [(实际距离, 要求距离, 层, A, B)]。only_new=True 只报至少一方是新规划对象的冲突。
    B 为 None 表示板边，为 "keepout" 表示导线进了禁走线区。"""
    viol = []
    for layer in sorted(COPPER):
        L = [it for it in items if layer in it.layers]
        if not L:
            continue
        tree = STRtree([it.g for it in L])
        for i, a in enumerate(L):
            if only_new and not _is_new(a):
                continue
            for j in tree.query(a.g.buffer(0.35)):
                j = int(j)
                if j == i:
                    continue
                b = L[j]
                if a.net == b.net or (a.owner and a.owner == b.owner):
                    continue
                if only_new and _is_new(b) and j < i:
                    continue
                if not only_new and j < i:
                    continue
                need = clearance_for(a, b)
                dd = a.g.distance(b.g)
                if dd < need - tol:
                    viol.append((round(dd, 4), round(need, 4), layer, a, b))
    bp = board_poly()
    edge = bp.exterior
    for it in items:
        if it.kind in ("track", "via") and (not only_new or _is_new(it)):
            dd = it.g.distance(edge)
            if dd < clr("edge") - tol or not bp.contains(it.g):
                viol.append((round(dd, 4), clr("edge"), 0, it, None))
    for (layer, x0, y0, x1, y1, rules) in keepouts():
        if NO_WIRES not in rules:
            continue
        kb = box(x0, y0, x1, y1)
        for it in items:
            if only_new and not _is_new(it):
                continue
            if it.kind == "track" and layer in it.layers and it.g.intersects(kb):
                viol.append((0, 0, layer, it, "keepout"))
    return viol


def keepout_vias(items, only_new=False):
    """禁走线区里的过孔：嘉立创EDA 的「禁止导线」不拦过孔（地过孔可以），但信号过孔打进晶振/电感区要自己避免。"""
    warn, grounds = [], boardcfg.ground_nets(CFG)
    for (layer, x0, y0, x1, y1, rules) in keepouts():
        kb = box(x0, y0, x1, y1)
        for it in items:
            if it.kind == "via" and (not only_new or _is_new(it)) and it.g.intersects(kb) and it.net not in grounds:
                warn.append((layer, it))
    return warn


def describe(it):
    if it is None:
        return "板边"
    if isinstance(it, str):
        return it
    c = it.g.centroid
    ref = it.ref if it.kind in ("pad", "hole") else ""
    return "%s[%s]%s@(%.2f,%.2f)" % (it.kind, it.net, ref, c.x, c.y)


def _union_find(L):
    parent = list(range(len(L)))

    def f(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    if not L:
        return f
    tree = STRtree([it.g for it in L])
    for i, a in enumerate(L):
        for j in tree.query(a.g):
            j = int(j)
            if j <= i:
                continue
            b = L[j]
            if (a.layers & b.layers) and a.g.intersects(b.g):
                parent[f(i)] = f(j)
    return f


def connectivity(items, nets=None, skip=None):
    """按网络算铜皮连通分量（不含铺铜）。返回 {网络: [[焊盘ref...], ...]}，只列分成多块的网络。
    skip 默认是地网络——它们靠铺铜连通，要用 pours.py islands 看。"""
    skip = boardcfg.ground_nets(CFG) if skip is None else skip
    by = collections.defaultdict(list)
    for it in items:
        if it.net.startswith("__") or it.net in skip:
            continue
        if nets and it.net not in nets:
            continue
        by[it.net].append(it)
    res = {}
    for net, L in by.items():
        f = _union_find(L)
        comps = collections.defaultdict(list)
        for i, it in enumerate(L):
            if it.kind == "pad":
                comps[f(i)].append(it.ref)
        groups = [v for v in comps.values() if v]
        if len(groups) > 1:
            res[net] = groups
    return res


def components(items, net):
    """该网络的连通分量：[[item,...], ...]"""
    L = [it for it in items if it.net == net]
    f = _union_find(L)
    comps = collections.defaultdict(list)
    for i, it in enumerate(L):
        comps[f(i)].append(it)
    return list(comps.values())


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("--dump", default="pcb_dump.json")
    a = ap.parse_args()
    configure(boardcfg.setup(a))
    items, pads, d = load_items(boardcfg.wpath(a, a.dump))
    v = drc(items)
    print("离线 DRC 违例:", len(v))
    for x in v[:40]:
        print("  %.3f < %.3f  L%s  %s <-> %s" % (x[0], x[1], x[2], describe(x[3]), describe(x[4])))
    w = keepout_vias(items)
    if w:
        print("禁走线区里的非地过孔（自查）:", [(l, describe(it)) for l, it in w])
    split = connectivity(items)
    print("未连通网络（不含地）:", len(split))
    for n, g in list(split.items())[:30]:
        print("  ", n, g)


if __name__ == "__main__":
    main()
