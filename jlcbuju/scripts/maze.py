"""45° 网格迷宫布线器：给 hplib 阶段脚本在拥挤处（细间距引脚扇出、排针前要交叉换层的总线）自动找路。

只走 0°/45°/90° 方向、每次只转 45°（不会出现直角、锐角），离线间距用 geom 的同一套规则（导线/焊盘/孔/板边/禁走线区），
可选两层 + 过孔（过孔代价、每条路径过孔上限可调；过孔不落在任何焊盘上）。找到的路径写进 HP 的规划，
最后照样由 HP.check() 的离线 DRC 复核，不会直接提交。

用法（阶段脚本里）：
    from maze import route
    route(h, "NRST", start=P("U2", 4), goal=P("C4", 1), start_dir=(0, -1), stub=0.45)          # 顶层
    route(h, "PC2", start=P("U2", 12), goal=P("H1", 5), start_dir=(0, -1), stub=0.45,
          layers=(1, 2), max_vias=1, end_layers=(1, 2))                                        # 允许换一次层
start/goal 是 (x, y) mm；goal 是焊盘中心时，走进该焊盘范围内就算到达（终点吸附到焊盘中心附近的网格点）。
start_dir + stub：从焊盘末端引出（QFN 引脚沿引脚方向先直走 stub 毫米）。
每条成功的路径立即加进 h，后面的网络会把它当障碍——布线顺序 = 调用顺序。
"""
import heapq
import math

import numpy as np
import shapely
from shapely.geometry import Point, box
from shapely.ops import unary_union

import boardcfg
import geom

DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def _need(kind):
    """新导线/过孔 与 已有对象 的间距要求"""
    if kind == "hole":
        return geom.clr("hole")
    if kind == "pad":
        return geom.clr("pad")
    return geom.clr("track")


def _grid(bbox, step, anchor):
    x0, y0, x1, y1 = bbox
    ax, ay = anchor
    x0 = ax - math.ceil((ax - x0) / step) * step
    y0 = ay - math.ceil((ay - y0) / step) * step
    nx = int(math.ceil((x1 - x0) / step)) + 1
    ny = int(math.ceil((y1 - y0) / step)) + 1
    return x0, y0, nx, ny


def _vias_used(h, net, items):
    return sum(1 for it in items if it.kind == "via" and it.net == net)


def route(h, net, start, goal=None, w=0.2032, layers=(1,), start_layer=1, end_layers=None, max_vias=0, via_cost=1.5,
          turn_cost=0.3, step=0.05, margin=4.0, bbox=None, start_dir=None, stub=0.0, goal_pad=True, extra_clear=0.01,
          end_dir=None, end_stub=0.4, verbose=True):
    """end_dir：最后一段沿这个方向直着进终点焊盘（从焊盘末端进线），直段长 end_stub；
    终点落在离焊盘中心最近的网格点（< 半格，仍在焊盘内），保证最后一段严格横平竖直/45°。"""
    end_layers = tuple(end_layers or layers)
    items, _, _ = geom.load_items(h.dump)
    items += geom.plan_items(h.lines, h.vias)
    sx, sy = start
    net_goal = goal is None          # 没给终点：连到本网络已有的任意导线/焊盘/过孔上（支线、T 接）
    if max_vias:
        cfg = getattr(h, "cfg", {}) or {}
        if net not in cfg.get("power_nets", []):
            used = _vias_used(h, net, items)
            max_vias = max(0, min(max_vias, cfg.get("signal_via_budget", 2) - used))
    if net_goal:
        same = [it for it in items if it.net == net and not it.g.buffer(0.05).contains(Point(sx, sy))]
        if not same:
            print("  [maze] %s：网络上还没有别的对象可接" % net)
            return None
        c = min(same, key=lambda it: it.g.distance(Point(sx, sy))).g.centroid
        gx, gy = c.x, c.y
    else:
        gx, gy = goal
    if bbox is None:
        bbox = (min(sx, gx) - margin, min(sy, gy) - margin, max(sx, gx) + margin, max(sy, gy) + margin)
    x0, y0, nx, ny = _grid(bbox, step, (sx, sy))
    xs = x0 + np.arange(nx) * step
    ys = y0 + np.arange(ny) * step
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    region = box(x0 - 1, y0 - 1, x0 + nx * step + 1, y0 + ny * step + 1)
    via_dia = h.via_dia
    edge_ok = geom.board_poly().buffer(-(geom.clr("edge") + w / 2 + extra_clear))
    via_edge_ok = geom.board_poly().buffer(-(geom.clr("edge") + via_dia / 2 + extra_clear))
    free, vfree = {}, None
    goal_geoms = []
    for L in (1, 2):
        obs, vobs = [], []
        for it in items:
            if L not in it.layers or not it.g.intersects(region):
                continue
            if it.net == net:
                if net_goal and not it.g.buffer(0.05).contains(Point(sx, sy)):
                    goal_geoms.append((L, it.g))
                elif it.kind == "pad" and goal_pad and it.g.distance(Point(gx, gy)) < 1e-6:
                    goal_geoms.append((L, it.g))
                if it.kind == "pad":
                    vobs.append(it.g.buffer(geom.clr("pad")))          # 过孔不打在焊盘上（同网络也不行）
                continue
            obs.append(it.g.buffer(_need(it.kind) + w / 2 + extra_clear))
            vobs.append(it.g.buffer(_need(it.kind) + via_dia / 2 + extra_clear))
        for (kl, kx0, ky0, kx1, ky1, rules) in geom.keepouts():
            if kl == L and geom.NO_WIRES in rules:
                obs.append(box(kx0, ky0, kx1, ky1).buffer(w / 2))
                if net not in boardcfg.ground_nets(geom.CFG):
                    vobs.append(box(kx0, ky0, kx1, ky1).buffer(via_dia / 2))
        U = unary_union(obs) if obs else None
        blocked = shapely.contains_xy(U, X, Y) if U is not None else np.zeros_like(X, dtype=bool)
        blocked |= ~shapely.contains_xy(edge_ok, X, Y)
        free[L] = ~blocked
        VU = unary_union(vobs) if vobs else None
        vb = shapely.contains_xy(VU, X, Y) if VU is not None else np.zeros_like(X, dtype=bool)
        vfree = (~vb) if vfree is None else (vfree & ~vb)
    vfree &= shapely.contains_xy(via_edge_ok, X, Y)
    goal_mask = {}
    for L in end_layers:
        m = np.zeros_like(X, dtype=bool)
        for (gl, gg) in goal_geoms:
            if gl == L:
                m |= shapely.contains_xy(gg.buffer(-w / 2 * 0.5), X, Y)
        if not m.any() and not net_goal:
            gi, gj = int(round((gx - x0) / step)), int(round((gy - y0) / step))
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    if 0 <= gi + di < nx and 0 <= gj + dj < ny:
                        m[gi + di, gj + dj] = True
        m &= free[L]
        goal_mask[L] = m
    si, sj = int(round((sx - x0) / step)), int(round((sy - y0) / step))
    tail = None
    if end_dir:
        gi, gj = int(round((gx - x0) / step)), int(round((gy - y0) / step))
        n = max(1, int(round(end_stub / step)))
        qi, qj = gi - end_dir[0] * n, gj - end_dir[1] * n
        for L in end_layers:
            for k in range(n + 1):
                ci, cj = qi + end_dir[0] * k, qj + end_dir[1] * k
                if not (0 <= ci < nx and 0 <= cj < ny):
                    break
        okL = [L for L in end_layers if all(0 <= qi + end_dir[0] * k < nx and 0 <= qj + end_dir[1] * k < ny and
                                             (free[L][qi + end_dir[0] * k, qj + end_dir[1] * k] or k >= n - 2) for k in range(n + 1))]
        if not okL:
            if verbose:
                print("  [maze] %s：终点进线段被挡" % net)
            return None
        goal_mask = {L: np.zeros_like(X, dtype=bool) for L in end_layers}
        for L in okL:
            goal_mask[L][qi, qj] = True
        tail = (round(x0 + gi * step, 4), round(y0 + gj * step, 4))
        end_d = DIRS.index(tuple(end_dir))
    # 起点所在焊盘范围内允许走（同网络焊盘本来就不算障碍；但起点可能被别的网络间距圈覆盖——强制放行起点和 stub）
    forced = []
    if start_dir and stub > 0:
        n = int(round(stub / step))
        for k in range(n + 1):
            forced.append((si + start_dir[0] * k, sj + start_dir[1] * k))
    for (i, j) in forced or [(si, sj)]:
        if 0 <= i < nx and 0 <= j < ny:
            free[start_layer][i, j] = True
    gcells = [(L, i, j) for L in end_layers for i, j in zip(*np.nonzero(goal_mask[L]))]
    if not gcells:
        if verbose:
            print("  [maze] %s：终点周围没有可走的格子" % net)
        return None
    gpts = np.array([(i, j) for _, i, j in gcells])

    def hfun(i, j):
        d = np.abs(gpts - (i, j))
        dmin = np.min(np.maximum(d[:, 0], d[:, 1]) + (math.sqrt(2) - 1) * np.minimum(d[:, 0], d[:, 1]))
        return dmin * step

    goalset = {(L, i, j) for L, i, j in gcells}
    okdirs = {(end_d - 1) % 8, end_d, (end_d + 1) % 8} if tail else None
    # 状态：(i, j, 层, 方向序号 0-7 或 8=未定, 已用过孔数)
    d0 = DIRS.index(tuple(start_dir)) if start_dir else 8
    start_state = (si, sj, start_layer, d0, 0)
    openh = [(hfun(si, sj), 0.0, start_state)]
    best = {start_state: 0.0}
    prev = {}
    nforced = len(forced) - 1 if forced else 0
    found = None
    hcache = {}
    expanded = 0
    while openh:
        f, g, st = heapq.heappop(openh)
        if g > best.get(st, 1e18) + 1e-9:
            continue
        i, j, L, d, nv = st
        expanded += 1
        if expanded > 2500000:
            break
        if (L, i, j) in goalset and (not forced or (i, j) not in forced[:-1]) and (okdirs is None or d in okdirs):
            found = st
            break
        # stub 区内只能沿 start_dir 直走
        in_stub = forced and (i, j) in forced[:-1] and L == start_layer and nv == 0
        moves = [d] if in_stub else ([k for k in range(8)] if d == 8 else [(d - 1) % 8, d, (d + 1) % 8])
        for k in moves:
            dx, dy = DIRS[k]
            ni, nj = i + dx, j + dy
            if not (0 <= ni < nx and 0 <= nj < ny) or not free[L][ni, nj]:
                continue
            if dx and dy and not (free[L][i + dx, j] or free[L][i, j + dy]):
                continue
            c = step * (1.4142135 if dx and dy else 1.0) + (turn_cost if (d != 8 and k != d) else 0.0)
            ns = (ni, nj, L, k, nv)
            ng = g + c
            if ng < best.get(ns, 1e18) - 1e-9:
                best[ns] = ng
                prev[ns] = st
                key = (ni, nj)
                hv = hcache.get(key)
                if hv is None:
                    hv = hcache[key] = hfun(ni, nj)
                heapq.heappush(openh, (ng + hv, ng, ns))
        if len(layers) > 1 and nv < max_vias and not in_stub and vfree[i, j]:
            for L2 in layers:
                if L2 == L or not free[L2][i, j]:
                    continue
                ns = (i, j, L2, 8, nv + 1)
                ng = g + via_cost
                if ng < best.get(ns, 1e18) - 1e-9:
                    best[ns] = ng
                    prev[ns] = st
                    heapq.heappush(openh, (ng + hfun(i, j), ng, ns))
    if not found:
        if verbose:
            print("  [maze] %s：没找到路（展开 %d 个状态）" % (net, expanded))
        return None
    path = [found]
    while path[-1] in prev:
        path.append(prev[path[-1]])
    path.reverse()
    # 分层拆成网格点列 → 抹平台阶（只走 0/45/90°、转角 ≤45°、沿途格子都空）→ 换算坐标
    runs, vias = [], []
    cur, curL = [], path[0][2]
    for (i, j, L, d, nv) in path:
        if L != curL:
            runs.append((curL, cur))
            vias.append((round(x0 + i * step, 4), round(y0 + j * step, 4)))
            cur, curL = [(i, j)], L
        else:
            cur.append((i, j))
    runs.append((curL, cur))
    keep_head = len(forced) if forced else 1
    end_d_idx = DIRS.index(tuple(end_dir)) if end_dir else None
    out = []
    for ri, (L, cells) in enumerate(runs):
        if len(cells) < 2:
            continue
        head = keep_head if ri == 0 else 1
        first_dir = DIRS.index(tuple(start_dir)) if (ri == 0 and start_dir) else None
        last_dir = end_d_idx if ri == len(runs) - 1 else None
        sm = _smooth(cells, free[L], head, first_dir, last_dir)
        pts = [(round(x0 + i * step, 4), round(y0 + j * step, 4)) for i, j in sm]
        out.append((L, pts))
    if out:
        out[0][1][0] = (sx, sy)
    if tail and out:
        last = out[-1][1]
        if last[-1] != tail:
            a, b = last[-2] if len(last) > 1 else last[-1], last[-1]
            if len(last) > 1 and (tail[0] - b[0]) * (b[1] - a[1]) == (tail[1] - b[1]) * (b[0] - a[0]):
                last[-1] = tail
            else:
                last.append(tail)
    for L, pts in out:
        h.poly(net, pts, w=w, layer=L, chamfer=0)
    for (vx, vy) in vias:
        h.via(net, vx, vy)
    if verbose:
        print("  [maze] %s：%s 过孔 %d，长 %.1f mm" % (net, " → ".join("L%d×%d点" % (L, len(p)) for L, p in out), len(vias),
                                                   sum(math.hypot(b[0] - a[0], b[1] - a[1]) for _, p in out for a, b in zip(p, p[1:]))))
    return out, vias

def _dir_idx(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    sx_, sy_ = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    return DIRS.index((sx_, sy_)) if (sx_, sy_) != (0, 0) else None


def _seg_free(a, b, fr):
    dx, dy = b[0] - a[0], b[1] - a[1]
    if not (dx == 0 or dy == 0 or abs(dx) == abs(dy)):
        return False
    n = max(abs(dx), abs(dy))
    if n == 0:
        return True
    sx_, sy_ = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    k = np.arange(n + 1)
    xs, ys = a[0] + sx_ * k, a[1] + sy_ * k
    if xs.min() < 0 or ys.min() < 0 or xs.max() >= fr.shape[0] or ys.max() >= fr.shape[1]:
        return False
    if not fr[xs, ys].all():
        return False
    if sx_ and sy_:
        ok = fr[xs[:-1] + sx_, ys[:-1]] | fr[xs[:-1], ys[:-1] + sy_]
        if not ok.all():
            return False
    return True


def _ang_ok(d1, d2):
    return d1 is None or d2 is None or min((d1 - d2) % 8, (d2 - d1) % 8) <= 1


def _smooth(cells, fr, head, first_dir, last_dir, look=400):
    """贪心抹平：从当前点往后找最远、能用一段或一个「直段+45°段」折线直达、且转角都 ≤45° 的点。"""
    out = list(cells[:head])
    k = head - 1
    prev = first_dir if head > 1 else None
    if head > 1:
        prev = _dir_idx(cells[head - 2], cells[head - 1])
    n = len(cells)
    while k < n - 1:
        done = False
        for m in range(min(n - 1, k + look), k, -1):
            nxt = _dir_idx(cells[m], cells[m + 1]) if m < n - 1 else last_dir
            a, b = cells[k], cells[m]
            d = _dir_idx(a, b)
            if _seg_free(a, b, fr) and _ang_ok(prev, d) and _ang_ok(d, nxt):
                out.append(b); prev = d; k = m; done = True
                break
            dx, dy = b[0] - a[0], b[1] - a[1]
            if dx and dy and abs(dx) != abs(dy):
                t = min(abs(dx), abs(dy))
                sx_, sy_ = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
                for bend in ((a[0] + sx_ * t, a[1] + sy_ * t), (b[0] - sx_ * t, b[1] - sy_ * t)):
                    d1, d2 = _dir_idx(a, bend), _dir_idx(bend, b)
                    if _seg_free(a, bend, fr) and _seg_free(bend, b, fr) and _ang_ok(prev, d1) and _ang_ok(d1, d2) and _ang_ok(d2, nxt):
                        out += [bend, b]; prev = d2; k = m; done = True
                        break
                if done:
                    break
        if not done:
            out.append(cells[k + 1]); prev = _dir_idx(cells[k], cells[k + 1]); k += 1
    # 合并共线
    simp = [out[0]]
    for q in range(1, len(out) - 1):
        a, b, c = simp[-1], out[q], out[q + 1]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) != 0:
            simp.append(b)
    simp.append(out[-1])
    return simp
