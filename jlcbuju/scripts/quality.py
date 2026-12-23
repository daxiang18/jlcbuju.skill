"""走线质量检查（官方 DRC 不报、但板子不规范的几何问题）：非 45° 线段、直角/锐角拐角、每个信号网络的过孔数、线宽统计。

拐角只看「两段线在同一点相接」的情况：两段夹角 < 89° 是锐角，89°–91° 是直角。
T 形三叉口不算拐角；但「两段线在焊盘中心成 90° 相接」属于两段相接，会被判直角——
这是最容易漏的一种，修法是让其中一段在焊盘内部就结束，不要两段都画到焊盘中心。
"""
import collections
import math

MIL = 0.0254


def tracks_mm(d):
    """dump 的 tracks（mil）→ [(net, layer, (x1,y1), (x2,y2), w)]（mm）"""
    out = []
    for t in d["tracks"]:
        _, net, layer, x1, y1, x2, y2, w, _lock = t
        out.append((net, layer, (x1 * MIL, y1 * MIL), (x2 * MIL, y2 * MIL), w * MIL))
    return out


def non45(segs, tol_deg=1.0):
    bad = []
    for net, layer, a, b, w in segs:
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 45
        if min(ang, 45 - ang) > tol_deg:
            bad.append((net, layer, a, b))
    return bad


def corners(segs, nd=3):
    """返回 (锐角列表, 直角列表)，元素 (net, layer, 点, 角度)。坐标按 nd 位小数归并端点。"""
    by = collections.defaultdict(list)
    for net, layer, a, b, w in segs:
        a = (round(a[0], nd), round(a[1], nd)); b = (round(b[0], nd), round(b[1], nd))
        if a == b:
            continue
        by[(net, layer)].append((a, b))
    acute, right = [], []
    for (net, layer), ss in by.items():
        ends = collections.defaultdict(list)
        for a, b in ss:
            ends[a].append(b); ends[b].append(a)
        for p, nb in ends.items():
            if len(nb) != 2:
                continue
            v1 = (nb[0][0] - p[0], nb[0][1] - p[1]); v2 = (nb[1][0] - p[0], nb[1][1] - p[1])
            n1, n2 = math.hypot(*v1), math.hypot(*v2)
            if n1 < 1e-9 or n2 < 1e-9:
                continue
            ang = math.degrees(math.acos(max(-1, min(1, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))))
            if ang < 89:
                acute.append((net, layer, p, round(ang, 1)))
            elif ang < 91:
                right.append((net, layer, p, round(ang, 1)))
    return acute, right


def vias_per_net(d):
    return collections.Counter(v[1] for v in d["vias"])


def width_summary(segs, power_nets):
    sig = [w for net, layer, a, b, w in segs if net not in power_nets]
    pw = collections.defaultdict(list)
    for net, layer, a, b, w in segs:
        if net in power_nets:
            pw[net].append(w)
    return {
        "signal_min": round(min(sig), 4) if sig else None,
        "power_min": {n: round(min(v), 4) for n, v in pw.items()},
        "power_hist": {n: dict(collections.Counter(round(x, 3) for x in v)) for n, v in pw.items()},
    }
