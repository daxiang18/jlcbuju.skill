"""布局：位置表 → 离线预览（变换 dump、查出板/外框重叠/焊盘太近、去耦与晶振距离、渲染 PNG）→ 写进 EDA。
换一块板不用再写布局脚本，只改位置表 _work/place_pos.json。

用法（在工程资料目录里跑）：
  python place.py init                    # 用当前 PCB 的位置生成 _work/place_pos.json（{位号: [x, y, 旋转]}，毫米）
  python place.py suggest-decaps [--write] # 按 board.json 的 decaps 给每个去耦电容算一个「贴着引脚、电源端朝引脚」的位置
  python place.py preview                 # 预览：_work/pcb_dump_place.json + _work/place.png + 问题清单（不改 EDA）
  python place.py apply                   # 写进 EDA；board.json fixed 里 lock 的器件写完锁定；之后会自动重新 dump
位置表里没列的器件保持原位。preview 的问题清单清零后再 apply。
"""
import argparse
import json
import math
import os

import boardcfg
from edabridge import require_doc, run

MIL = boardcfg.MIL


def rot(x, y, deg):
    r = math.radians(deg)
    c, s = round(math.cos(r), 9), round(math.sin(r), 9)
    return x * c - y * s, x * s + y * c


def transform(d, pos):
    out = json.loads(json.dumps(d))
    for c in out["comps"]:
        if c["d"] not in pos:
            continue
        nx, ny, nr = pos[c["d"]]
        nx, ny = nx / MIL, ny / MIL
        dr = (nr - c["r"]) % 360
        pads = []
        for p in c["pads"]:
            rx, ry = rot(p[1] - c["x"], p[2] - c["y"], dr)
            p = list(p)
            p[1], p[2] = nx + rx, ny + ry
            p[5] = ((p[5] or 0) + dr) % 360
            pads.append(p)
        bb = c["bb"]
        corners = [rot(x - c["x"], y - c["y"], dr) for x in (bb[0], bb[2]) for y in (bb[1], bb[3])]
        c["bb"] = [nx + min(q[0] for q in corners), ny + min(q[1] for q in corners), nx + max(q[0] for q in corners), ny + max(q[1] for q in corners)]
        c["pads"], c["x"], c["y"], c["r"] = pads, nx, ny, nr
    return out


def pad_wh(p):
    """焊盘外形宽高（毫米，已按焊盘旋转换成板子坐标的 x/y 方向）。多边形焊盘取外接框。"""
    sh = p[4]
    w = h = 0.6
    if isinstance(sh, list) and len(sh) >= 3 and isinstance(sh[1], (int, float)):
        w, h = sh[1] * MIL, sh[2] * MIL
    elif isinstance(sh, list) and len(sh) >= 2 and isinstance(sh[1], list):
        nums = [v for v in sh[1] if isinstance(v, (int, float))]     # [x0, y0, 'L', x1, y1, ...]，绝对坐标（mil）
        xs, ys = nums[0::2], nums[1::2]
        if xs and ys:
            return (max(xs) - min(xs)) * MIL, (max(ys) - min(ys)) * MIL
    if abs(((p[5] or 0) % 180) - 90) < 1:
        w, h = h, w
    return w, h


def check(d, cfg):
    X0, Y0, X1, Y1 = boardcfg.bounds(cfg)
    boxes = {c["d"]: [v * MIL for v in c["bb"]] for c in d["comps"]}
    allow = set(cfg.get("allow_outside", []))
    bad = []
    for k, b in boxes.items():
        if k not in allow and (b[0] < X0 - 0.01 or b[1] < Y0 - 0.01 or b[2] > X1 + 0.01 or b[3] > Y1 + 0.01):
            bad.append(("出板", k, [round(v, 2) for v in b]))
    ks = sorted(boxes)
    for i, a in enumerate(ks):
        for b in ks[i + 1:]:
            A, B = boxes[a], boxes[b]
            ox, oy = min(A[2], B[2]) - max(A[0], B[0]), min(A[3], B[3]) - max(A[1], B[1])
            if ox > 0.02 and oy > 0.02:
                bad.append(("外框重叠", a, b, round(ox, 2), round(oy, 2)))
    pads = []
    for c in d["comps"]:
        for p in c["pads"]:
            w, h = pad_wh(p)
            pads.append((c["d"], p[0], p[1] * MIL, p[2] * MIL, w, h, p[3]))
    for i, a in enumerate(pads):
        for b in pads[i + 1:]:
            if a[0] == b[0] or (a[6] and a[6] == b[6]):
                continue
            g = max(abs(a[2] - b[2]) - (a[4] + b[4]) / 2, abs(a[3] - b[3]) - (a[5] + b[5]) / 2)
            if g < 0.2:
                bad.append(("焊盘近", "%s.%s" % (a[0], a[1]), "%s.%s" % (b[0], b[1]), round(g, 2)))
    return bad


def metrics(d, cfg):
    """去耦电容到引脚、晶振到 MCU 晶振脚、LED 到板边的距离（只是布局参考，正式检查看 audit.py）。"""
    comps = {c["d"]: c for c in d["comps"]}
    P = {(c["d"], str(p[0])): p for c in d["comps"] for p in c["pads"]}
    out = []
    for dc in cfg.get("decaps", []):
        pin = P.get((dc["ref"], str(dc["pin"])))
        cap = comps.get(dc["cap"])
        if not pin or not cap:
            continue
        same = [p for p in cap["pads"] if p[3] == pin[3]] or cap["pads"]
        dist = min(math.hypot((p[1] - pin[1]) * MIL, (p[2] - pin[2]) * MIL) for p in same)
        out.append(("去耦", "%s→%s.%s" % (dc["cap"], dc["ref"], dc["pin"]), round(dist, 2)))
    for x in cfg.get("crystals", []):
        xc = comps.get(x["ref"])
        pins = [P.get((x["mcu"], str(n))) for n in x.get("pins", [])]
        if xc and all(pins):
            dist = max(min(math.hypot((p[1] - q[1]) * MIL, (p[2] - q[2]) * MIL) for p in xc["pads"]) for q in pins)
            out.append(("晶振", "%s→%s" % (x["ref"], x["mcu"]), round(dist, 2)))
    X0, Y0, X1, Y1 = boardcfg.bounds(cfg)
    for c in d["comps"]:
        if c["d"].startswith("LED"):
            x, y = c["x"] * MIL, c["y"] * MIL
            out.append(("LED到板边", c["d"], round(min(x - X0, y - Y0, X1 - x, Y1 - y), 2)))
    return out


def suggest_decaps(d, cfg, gap=0.25):
    """电容放在 IC 外形框外面、正对那只引脚：电容轴线沿引脚朝外的方向，电源端朝 IC，
    外形框之间留 gap，避免器件外形框重叠。四个角度里取第一个满足「电源端朝 IC」的。"""
    comps = {c["d"]: c for c in d["comps"]}
    P = {(c["d"], str(p[0])): p for c in d["comps"] for p in c["pads"]}
    res = {}
    for dc in cfg.get("decaps", []):
        ic, cap, pin = comps.get(dc["ref"]), comps.get(dc["cap"]), P.get((dc["ref"], str(dc["pin"])))
        if not ic or not cap or not pin or len(cap["pads"]) != 2:
            continue
        px, py = pin[1] * MIL, pin[2] * MIL
        ib = [v * MIL for v in ic["bb"]]
        dx, dy = px - (ib[0] + ib[2]) / 2, py - (ib[1] + ib[3]) / 2
        if abs(dx) / max(ib[2] - ib[0], 1e-6) >= abs(dy) / max(ib[3] - ib[1], 1e-6):
            ux, uy = (1 if dx > 0 else -1), 0
            edge = ib[2] if ux > 0 else ib[0]
        else:
            ux, uy = 0, (1 if dy > 0 else -1)
            edge = ib[3] if uy > 0 else ib[1]
        ccx, ccy = cap["x"] * MIL, cap["y"] * MIL
        local = [rot(p[1] * MIL - ccx, p[2] * MIL - ccy, -cap["r"]) for p in cap["pads"]]
        cb = [v * MIL for v in cap["bb"]]
        corners0 = [rot(x - ccx, y - ccy, -cap["r"]) for x in (cb[0], cb[2]) for y in (cb[1], cb[3])]
        si = 0 if cap["pads"][0][3] == pin[3] else 1
        for r in (0, 90, 180, 270):
            lp = [rot(x, y, r) for x, y in local]
            vx, vy = lp[1 - si][0] - lp[si][0], lp[1 - si][1] - lp[si][1]   # 电源端 → 地端
            if vx * ux + vy * uy < 0.5 * math.hypot(vx, vy):               # 要沿引脚方向、地端朝外
                continue
            cr = [rot(x, y, r) for x, y in corners0]
            back = -min(x * ux + y * uy for x, y in cr)                     # 外形框从中心往 IC 一侧伸出的长度
            if ux:
                sx = edge + ux * (gap + back)
                sy = py - lp[si][1]
            else:
                sy = edge + uy * (gap + back)
                sx = px - lp[si][0]
            res[dc["cap"]] = [round(sx, 2), round(sy, 2), r]
            break
    return res


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("what", choices=["init", "preview", "apply", "suggest-decaps"])
    ap.add_argument("--pos", default="place_pos.json", help="位置表（work 目录里）")
    ap.add_argument("--write", action="store_true", help="suggest-decaps：把建议写进位置表")
    ap.add_argument("--gap", type=float, default=0.25, help="suggest-decaps：电容焊盘与引脚外端的间隙（毫米）")
    a = ap.parse_args()
    cfg = boardcfg.setup(a, require=True)
    dump_path = boardcfg.wpath(a, "pcb_dump.json")
    pos_path = a.pos if os.path.isabs(a.pos) else boardcfg.wpath(a, a.pos)
    if a.what in ("init", "apply"):
        require_doc("pcb", a.doc)
    if a.what == "init" or not os.path.exists(dump_path):
        import dump_pcb
        dump_pcb.dump(dump_path)
    d = boardcfg.read_json(dump_path)
    if a.what == "init":
        pos = {c["d"]: [round(c["x"] * MIL, 3), round(c["y"] * MIL, 3), c["r"] % 360] for c in d["comps"]}
        boardcfg.write_json(pos_path, pos, indent=0)
        print("已写 %s（%d 个器件）。改完跑 preview" % (pos_path, len(pos)))
        return
    pos = boardcfg.read_json(pos_path) if os.path.exists(pos_path) else {}
    if a.what == "suggest-decaps":
        sug = suggest_decaps(transform(d, pos), cfg, a.gap)
        trial = transform(d, dict(pos, **sug))
        clash = {}
        for b in check(trial, cfg):
            for k in sug:
                if any(isinstance(x, str) and (x == k or x.startswith(k + ".")) for x in b[1:3]):
                    clash.setdefault(k, []).append(b)
        for k, v in sug.items():
            print("  %-6s %-24s %s" % (k, v, ("注意：撞：" + "；".join("%s %s/%s" % (b[0], b[1], b[2]) for b in clash[k][:3])) if k in clash else "能放下"))
        if clash:
            print("细间距引脚（QFN/LQFP）旁的电容常常互相挤：撞了的挑旁边一个能放下的位置，电源端仍朝引脚、离引脚越近越好")
        if a.write:
            pos.update(sug)
            boardcfg.write_json(pos_path, pos, indent=0)
            print("已写进 %s；跑 preview 看有没有和别的器件撞" % pos_path)
        return
    nd = transform(d, pos)
    if a.what == "preview":
        boardcfg.write_json(boardcfg.wpath(a, "pcb_dump_place.json"), nd)
        bad = check(nd, cfg)
        print("问题 %d 项" % len(bad))
        for b in bad[:60]:
            print("  ", b)
        for m in metrics(nd, cfg):
            print("  %s %-16s %.2f mm" % m)
        from render_pcb import render
        render(cfg, nd, boardcfg.wpath(a, "place.png"), S=22.0)
        print("渲染：%s" % boardcfg.wpath(a, "place.png"))
        return
    # apply
    locks = {f["ref"] for f in cfg.get("fixed", []) if f.get("lock")}
    items = [{"d": k, "x": v[0] / MIL, "y": v[1] / MIL, "r": v[2], "lock": k in locks} for k, v in pos.items()]
    js = r'''const items = __IT__; const all = await eda.pcb_PrimitiveComponent.getAll(); const out = [];
for (const it of items) { const c = all.find(q => q.designator === it.d); if (!c) { out.push([it.d, 'missing']); continue; }
  const a = c.toAsync(); a.setState_PrimitiveLock(false); a.setState_X(it.x); a.setState_Y(it.y); a.setState_Rotation(it.r); if (it.lock) a.setState_PrimitiveLock(true); await a.done(); out.push([it.d, 'ok']); }
return out;'''
    res = []
    for i in range(0, len(items), 12):
        res += run(js.replace("__IT__", json.dumps(items[i:i + 12])), timeout=180)
    bad = [r for r in res if r[1] != "ok"]
    print("写入 %d 个，失败 %s；锁定 %s" % (len(res) - len(bad), bad, sorted(locks & set(pos))))
    import dump_pcb
    dump_pcb.dump(dump_path)
    print("已重新 dump：%s" % dump_path)


if __name__ == "__main__":
    main()
