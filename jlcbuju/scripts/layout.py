"""Local 2-layer 45-degree PCB planner, all geometric coordinates in mil, top components only."""
import json, math, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from skimage.graph import MCP_Geometric

# 8 planar directions (0/45/90 deg) + vertical via transitions only (never diagonal across layers)
OFFSETS_2L = [
    (0, dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx
] + [(-1, 0, 0), (1, 0, 0)]


def place(board, rules):
    w, h = rules["size"]
    margin = rules["edge"]
    gap = rules["gap"]
    locked = []
    result = []
    parts = board["parts"]
    if len({p["ref"] for p in parts}) != len(parts):
        raise ValueError("duplicate designator")
    for part in sorted(parts, key=lambda p: not (p["locked"] or p["ref"] in rules.get("fixed", []))):
        x, y = part["xy"]
        a, b, c, d = part["box"]
        fixed = part["locked"] or part["ref"] in rules.get("fixed", [])

        def choices():
            yield 0, 0
            if not fixed:
                for rad in range(1, int(max(w, h) / 10) + 2):
                    for i in range(-rad, rad + 1):
                        yield 10 * i, 10 * rad
                        yield 10 * i, -10 * rad
                        yield 10 * rad, 10 * i
                        yield -10 * rad, 10 * i

        for dx, dy in choices():
            box = l, t, u, v = a + dx, b + dy, c + dx, d + dy
            if min(l, t, w - u, h - v) < margin and part["ref"] not in rules.get("edgeExceptions", []):
                continue
            if any(max(m - u, n - v, l - o, t - q) < gap for m, n, o, q in locked + board.get("noPlace", []) + rules.get("noPlace", [])):
                continue
            locked.append(box)
            if dx or dy:
                result.append([part["ref"], x + dx, y + dy])
            break
        else:
            raise ValueError("placement conflict: " + part["ref"])
    return result


def route(board, r):
    step = r["grid"]
    width, height = r["size"]
    if min(step, width, height, r["clearance"], r["trace"], r["hole"], r["via"]) <= 0 or r["via"] <= r["hole"]:
        raise ValueError("invalid dimensions")
    if type(step) != int or step < 1 or min(r["edge"], r["gap"]) < 0:
        raise ValueError("Use a positive integer grid and nonnegative margins")
    if any(pad[5] == 2 for part in board["parts"] for pad in part["pads"]):
        raise ValueError("Top-side and through pads only")
    shape = (3, 1 + int(height / step), 1 + int(width / step))
    if math.prod(shape) > 8000000:
        raise ValueError("increase grid step")
    nets = defaultdict(list)
    obstacles = []
    if r.get("stitch") and len(r["pourNets"]) != 1:
        raise ValueError("stitch supports one ground domain")
    for p in board["parts"]:
        for net, x, y, w, h, layer in p["pads"]:
            if min(w, h) <= 0 or layer not in (1, 2, 12):
                raise ValueError("unsupported pad")
            obstacles.append((net, layer, x - w / 2, y - h / 2, x + w / 2, y + h / 2, True))
            if net:
                nets[net].append((0 if layer != 2 else 2, round(y / step), round(x / step)))
    for layer, a, b, c, d in board["regions"] + r.get("keepouts", []):
        obstacles.append(("", layer, a, b, c, d, False))
    lines = []
    vias = []
    failed = []
    top_only = set(r.get("topOnly", []))
    via_cost = float(r.get("viaCost", 60))

    for net in sorted(nets, key=lambda n: (n in r["pourNets"], n not in r.get("priority", []), len(nets[n]))):
        pts = list(dict.fromkeys(nets[net]))
        if len(pts) < 2 or (net in r["pourNets"] and not r.get("stitch")):
            continue
        trace = r.get("widths", {}).get(net, r["trace"])
        costs = np.ones(shape, dtype=float)
        costs[1] = via_cost
        for z in range(3):
            half = (r["via"] if z == 1 else trace) / 2
            edge = math.ceil((half + r["edge"]) / step)
            costs[z, :edge, :] = costs[z, -edge:, :] = costs[z, :, :edge] = costs[z, :, -edge:] = -1
            for owner, layer, a, b, c, d, pad in obstacles:
                if z != 1 and (owner == net or layer in (1, 2) and layer != z // 2 + 1):
                    continue
                if z == 1 and owner == net and not pad:
                    continue
                ext = half + r["clearance"] + step * 0.21
                costs[
                    z,
                    max(0, math.ceil((b - ext) / step)):max(0, 1 + int((d + ext) / step)),
                    max(0, math.ceil((a - ext) / step)):max(0, 1 + int((c + ext) / step)),
                ] = -1

        def valid(pt):
            return all(0 <= v < s for v, s in zip(pt, shape)) and costs[pt] > 0

        if net in r["pourNets"]:
            for z, y, x in pts:
                if z != 0 or not valid((0, y, x)):
                    continue
                radius = int(r["stitch"] / step)
                left = max(0, x - radius)
                bottom = max(0, y - radius)
                local = costs[:, bottom:y + radius + 1, left:x + radius + 1]
                free = (local > 0).all(axis=0)
                if not free.any():
                    continue
                origin = (y - bottom, x - left)
                solver = MCP_Geometric(local[0])
                distance_map, _ = solver.find_costs([origin])
                score = np.where(free, distance_map, np.inf)
                if score.min() > radius:
                    continue
                target = np.unravel_index(np.argmin(score), score.shape)
                path = solver.traceback(target)
                prev = None
                for (j, i), (k, l) in zip(path, path[1:]):
                    direction = (k - j, l - i)
                    ex, ey = int(left + l) * step, int(bottom + k) * step
                    if prev == direction:
                        lines[-1][4:6] = [ex, ey]
                    else:
                        lines.append([net, 1, int(left + i) * step, int(bottom + j) * step, ex, ey, trace])
                    prev = direction
                vy, vx = int(target[0]) + bottom, int(target[1]) + left
                vias.append([net, vx * step, vy * step, r["hole"], r["via"]])
                vr = r["via"] / 2
                obstacles.append((net, 12, vx * step - vr, vy * step - vr, vx * step + vr, vy * step + vr, False))
                keep = math.ceil((r["via"] + r["clearance"]) / step)
                costs[1, max(0, vy - keep):vy + keep + 1, max(0, vx - keep):vx + keep + 1] = -1
            continue

        tree = [pts.pop(0)]
        while pts:
            start, end = min(((a, b) for a in tree for b in pts), key=lambda ab: math.dist(*ab))
            pts.remove(end)
            if not valid(start) or not valid(end):
                failed.append([net, start, end])
                continue
            if net in top_only:
                if start[0] != 0 or end[0] != 0:
                    failed.append([net, start, end])
                    continue
                solver = MCP_Geometric(costs[0])
                dist, _ = solver.find_costs([start[1:]], [end[1:]])
                if not np.isfinite(dist[end[1:]]):
                    failed.append([net, start, end])
                    continue
                path = [(0, int(y), int(x)) for y, x in solver.traceback(end[1:])]
            else:
                solver = MCP_Geometric(costs, offsets=OFFSETS_2L)
                dist, _ = solver.find_costs([start], [end])
                if not np.isfinite(dist[end]):
                    failed.append([net, start, end])
                    continue
                path = [(int(z), int(y), int(x)) for z, y, x in solver.traceback(end)]

            tree.append(end)
            # Emit planar segments on layer 1 (z=0) / layer 2 (z=2) and vias where z crosses 1
            via_seen = set()
            i = 0
            while i < len(path) - 1:
                z1, y1, x1 = path[i]
                z2, y2, x2 = path[i + 1]
                if z1 != z2:
                    if z2 == 1 and (y2, x2) not in via_seen:
                        via_seen.add((y2, x2))
                        vx, vy = x2 * step, y2 * step
                        vias.append([net, vx, vy, r["hole"], r["via"]])
                        vr = r["via"] / 2
                        obstacles.append((net, 12, vx - vr, vy - vr, vx + vr, vy + vr, False))
                    i += 1
                    continue
                # Merge collinear planar steps on the same layer
                dz, dy, dx = 0, y2 - y1, x2 - x1
                j = i + 1
                while j < len(path) - 1:
                    nz, ny, nx = path[j + 1]
                    if nz == z1 and (ny - path[j][1]) == dy and (nx - path[j][2]) == dx:
                        j += 1
                    else:
                        break
                _, ey, ex = path[j]
                layer = 1 if z1 == 0 else 2
                sx, sy, xx, yy = x1 * step, y1 * step, ex * step, ey * step
                lines.append([net, layer, sx, sy, xx, yy, trace])
                radius = trace / 2
                count = max(1, abs(sx - xx) // step) if sx != xx and sy != yy else 1
                for f in range(count):
                    a = sx + (xx - sx) * f / count
                    b = sy + (yy - sy) * f / count
                    c = a + (xx - sx) / count
                    d = b + (yy - sy) / count
                    obstacles.append((net, layer, min(a, c) - radius, min(b, d) - radius, max(a, c) + radius, max(b, d) + radius, False))
                i = j
    return dict(lines=lines, vias=vias, failed=failed)


def main(argv):
    if len(argv) != 4 or argv[0] not in ("place", "route"):
        raise SystemExit("usage: layout.py place|route snapshot.json rules.json new-output.json")
    mode, source, config, target = argv
    try:
        board, r = [json.loads(Path(p).read_text(encoding="utf-8-sig")) for p in (source, config)]
        if any(board.get("counts", [])):
            raise ValueError("Expected a board without existing copper")
        moves = place(board, r)
        plan = dict(identity=board["identity"], snapshot=board["snapshot"], moves=moves, lines=[], vias=[], failed=[], pours=[])
        if mode == "route":
            if moves:
                raise ValueError("Apply placement and capture a new snapshot before routing")
            plan.update(route(board, r))
            plan["pours"] = r["pours"]
        with open(target, "x", encoding="utf8") as f:
            json.dump(plan, f, allow_nan=False, default=int)
    except KeyError as error:
        raise SystemExit("missing field: " + str(error))
    except (ValueError, TypeError, OSError) as error:
        raise SystemExit(str(error))
    print({k: len(plan[k]) for k in ["moves", "lines", "vias", "failed", "pours"]})
    return 2 if plan["failed"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
