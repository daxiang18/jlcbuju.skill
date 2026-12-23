"""铺铜、地铜孤岛分析、缝合地过孔。

用法：
  python pours.py create  [--apply]          # 按 board.json 的 pours 建铺铜（实心、去死铜；默认整板，可给 rect 分区）
  python pours.py rebuild                    # 重新铺铜（加泪滴、改线之后必须做）
  python pours.py islands                    # 地铜 + 同网络对象的连通分量；>1 说明有孤岛，并给出缝合过孔候选点
  python pours.py stitch [--step 4] [--apply]  # 在顶/底层地铜交集里按网格布缝合地过孔（避开禁布区、器件、已有过孔）
  python pours.py teardrop [--shape arc|line]   # 加泪滴（接口没有，靠点界面菜单「工具 → 泪滴...」→ 新增/全部 → 应用），加完自动重铺

推荐顺序：布线完成 → create --apply → islands（有孤岛就补过孔或改线）→ stitch --apply → teardrop
→ rebuild（不重铺会出一堆「泪滴与铺铜间距」错误）→ drc.py。
islands 需要先 dump_pcb.py。铺铜结果的坐标单位是 10 mil。
"""
import argparse
import collections
import json
import math

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

import boardcfg
import edabridge
import geom
from edabridge import require_doc, run

U = 0.254  # 铺铜几何单位 = 10 mil


def ring_from_src(src):
    pts = [(src[0], src[1])]
    cx, cy = src[0], src[1]
    i = 2
    while i < len(src):
        t = src[i]
        if t == "L":
            i += 1
            continue
        if t == "ARC":
            ang = src[i + 1]; ex, ey = src[i + 2], src[i + 3]
            a = math.radians(ang)
            dx, dy = ex - cx, ey - cy
            chord = math.hypot(dx, dy)
            if abs(a) < 1e-9 or chord < 1e-9:
                pts.append((ex, ey))
            else:
                r = chord / (2 * math.sin(abs(a) / 2))
                mx, my = (cx + ex) / 2, (cy + ey) / 2
                h = math.sqrt(max(r * r - (chord / 2) ** 2, 0))
                nx, ny = -dy / chord, dx / chord
                sgn = 1 if (a > 0) == (abs(a) < math.pi) else -1
                ox, oy = mx + sgn * nx * h, my + sgn * ny * h
                a0 = math.atan2(cy - oy, cx - ox)
                n = max(2, int(abs(ang) / 10) + 1)
                for k in range(1, n + 1):
                    th = a0 + a * k / n
                    pts.append((ox + r * math.cos(th), oy + r * math.sin(th)))
            cx, cy = ex, ey
            i += 4
            continue
        if isinstance(t, str):
            raise ValueError("不支持的路径命令 " + t)
        x, y = src[i], src[i + 1]
        pts.append((x, y)); cx, cy = x, y
        i += 2
    return [(x * U, y * U) for x, y in pts]


def fetch_pours():
    return run(r'''
const ps = await eda.pcb_PrimitivePour.getAll(); const out = [];
for (const p of ps) {
  const c = await p.getCopperRegion();
  const fills = c ? c.getState_PourFills() : [];
  out.push({ id: p.primitiveId, layer: p.layer, net: p.net, name: p.pourName || '', fills: fills.map(f => ({ id: f.id, poly: f.path.complexPolygon, fill: f.fill, lw: f.lineWidth })) });
}
return out;''', timeout=300)


def build(pours):
    """铺铜填充 → [(layer, shapely 几何, fill id)]。fill=false 的是辐条（折线带线宽）。"""
    out = []
    for p in pours:
        for f in p["fills"]:
            try:
                rings = f["poly"]
                if not f.get("fill", True):
                    g = LineString(ring_from_src(rings[0])).buffer((f.get("lw") or 1) * U / 2)
                else:
                    g = Polygon(ring_from_src(rings[0]), [ring_from_src(r) for r in rings[1:]]).buffer(0)
            except Exception as e:
                print("  解析失败", e)
                continue
            out.append((p["layer"], g, f["id"], p["net"]))
    return out


def islands(cfg, dump_path, net="GND"):
    geom.configure(cfg)
    pours = fetch_pours()
    isl = [x for x in build(pours) if x[3] == net]
    geom.COPPER.update(l for l, _, _, _ in build(pours))      # 只有铺铜、没有导线的内层平面也算铜层
    items, _, _ = geom.load_items(dump_path)
    objs = [it for it in items if it.net == net]
    nodes = [("pour", {l}, g, fid) for l, g, fid, _ in isl] + [(it.kind, it.layers, it.g, it.ref) for it in objs]
    parent = list(range(len(nodes)))

    def f(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    tree = STRtree([n[2] for n in nodes])
    for i, a in enumerate(nodes):
        for j in tree.query(a[2]):
            j = int(j)
            if j > i and (a[1] & nodes[j][1]) and a[2].intersects(nodes[j][2]):
                parent[f(i)] = f(j)
    comps = collections.defaultdict(list)
    for i in range(len(nodes)):
        comps[f(i)].append(i)
    area = lambda c: sum(nodes[i][2].area for i in c if nodes[i][0] == "pour")
    order = sorted(comps.values(), key=area, reverse=True)
    main = order[0] if order else []
    main_top = unary_union([nodes[i][2] for i in main if nodes[i][0] == "pour" and 1 in nodes[i][1]])
    main_bot = unary_union([nodes[i][2] for i in main if nodes[i][0] == "pour" and 2 in nodes[i][1]])
    res = []
    for c in order[1:]:
        pads = [nodes[i][3] for i in c if nodes[i][0] in ("pad", "hole")]
        vias = [nodes[i][3] for i in c if nodes[i][0] == "via"]
        if not pads and not vias:
            continue  # 纯铜皮小岛（去死铜后一般不会有）
        cand = None
        for i in c:
            if nodes[i][0] != "pour":
                continue
            other = main_bot if 1 in nodes[i][1] else main_top
            inter = nodes[i][2].buffer(-0.33).intersection(other.buffer(-0.33))
            if not inter.is_empty:
                pt = inter.representative_point()
                cand = (round(pt.x, 2), round(pt.y, 2))
                break
        res.append({"pads": pads, "vias": len(vias), "candidate_via": cand})
    return len([c for c in order if any(nodes[i][0] != "pour" for i in c)]), res, isl


def stitch(cfg, dump_path, step, apply, net="GND"):
    geom.configure(cfg)
    _, _, isl = islands(cfg, dump_path, net=net)
    top = unary_union([g for l, g, _, _ in isl if l == 1 and g.area > 3])
    bot = unary_union([g for l, g, _, _ in isl if l == 2 and g.area > 3])
    ok = top.buffer(-0.45).intersection(bot.buffer(-0.45))
    for (layer, x0, y0, x1, y1, rules) in geom.keepouts():
        ok = ok.difference(box(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5))
    items, _, d = geom.load_items(dump_path)
    exist = [it.g.centroid for it in items if it.kind == "via"]
    for c in d["comps"]:
        if boardcfg.is_mounting(cfg, c["d"]):
            continue
        bx0, by0, bx1, by1 = [v * geom.MIL for v in c["bb"]]
        ok = ok.difference(box(bx0 - 0.2, by0 - 0.2, bx1 + 0.2, by1 + 0.2))
    X0, Y0, X1, Y1 = boardcfg.bounds(cfg)
    chosen = []
    half = step / 2
    for i in range(int((X1 - X0) / half) + 1):
        for j in range(int((Y1 - Y0) / half) + 1):
            x, y = X0 + i * half, Y0 + j * half
            p = Point(x, y)
            if not ok.contains(p) or any(p.distance(e) < 1.6 for e in exist) or any(math.hypot(x - a, y - b) < step * 0.9 for a, b in chosen):
                continue
            chosen.append((round(x, 3), round(y, 3)))
    print("[%s] 缝合过孔候选 %d 个（步距 %g mm）" % (net, len(chosen), step))
    if apply and chosen:
        v = cfg["via_mm"]
        js = "const pts = %s; let n = 0; for (const [x, y] of pts) { if (await eda.pcb_PrimitiveVia.create(%s, x, y, %.4f, %.4f)) n++; } return n;" % (
            json.dumps([[x / geom.MIL, y / geom.MIL] for x, y in chosen]), json.dumps(net), v["hole"] / geom.MIL, v["dia"] / geom.MIL)
        print("[%s] 已建：" % net, run(js, timeout=300))
    return chosen


def pour_polygon_js(cfg, p):
    """铺铜边界：配置了 rect=[x0,y0,x1,y1]（mm，如双地隔离板分区）按矩形建，否则用整板圆角板框。"""
    if p.get("rect"):
        x0, y0, x1, y1 = [float(v) * boardcfg.MM2MIL for v in p["rect"]]
        r = float(p.get("radius", 0.0)) * boardcfg.MM2MIL
        return "eda.pcb_MathPolygon.createPolygon(['R', %.4f, %.4f, %.4f, %.4f, 0, %.4f])" % (x0, y1, x1 - x0, y1 - y0, r)
    return boardcfg.outline_polygon_js(cfg)


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("what", choices=["create", "rebuild", "islands", "stitch", "teardrop"])
    ap.add_argument("--shape", choices=["arc", "line"], default="arc", help="teardrop：圆弧或线条")
    ap.add_argument("--net", default=None, help="islands/stitch 指定地网络（默认遍历 board.json 中所有铺铜网络）")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--step", type=float, default=4.0)
    ap.add_argument("--dump", default="pcb_dump.json")
    a = ap.parse_args()
    cfg = boardcfg.setup(a)
    require_doc("pcb", a.doc)
    dump_path = boardcfg.wpath(a, a.dump)
    pour_nets = [a.net] if a.net else list(dict.fromkeys(p["net"] for p in cfg.get("pours", []))) or ["GND"]
    if a.what == "create":
        have = run("return (await eda.pcb_PrimitivePour.getAll()).map(p => [p.layer, p.net, p.pourName || '']);") or []
        for p in cfg["pours"]:
            exists = any(h[0] == p["layer"] and h[1] == p["net"] and (not p.get("rect") or h[2] == p["name"]) for h in have)
            print("  %s 层%d %s：%s" % (p["name"], p["layer"], p["net"], "已存在" if exists else ("新建" if a.apply else "需要新建")))
            if a.apply and not exists:
                js = "const poly = %s; const q = await eda.pcb_PrimitivePour.create(%s, %d, poly, 'solid', false, %s, 1, 10, false); return q ? q.primitiveId : null;" % (
                    pour_polygon_js(cfg, p), json.dumps(p["net"]), p["layer"], json.dumps(p["name"]))
                print("   ", run(js, timeout=180))
        if a.apply:
            print("rebuild:", run("const ps = await eda.pcb_PrimitivePour.getAll(); for (const p of ps) { await p.rebuildCopperRegion(); } return ps.length;", timeout=300))
    elif a.what == "rebuild":
        print("重铺 %s 块" % run("const ps = await eda.pcb_PrimitivePour.getAll(); for (const p of ps) { await p.rebuildCopperRegion(); } return ps.length;", timeout=300))
    elif a.what == "islands":
        for net in pour_nets:
            n, res, isl = islands(cfg, dump_path, net=net)
            print("[%s] 铺铜填充块：%s" % (net, dict(collections.Counter(l for l, _, _, _ in isl))))
            print("[%s] 连通分量：%d（1 = 该地域连成一片）" % (net, n))
            for r in res:
                print("  [%s] 孤立：焊盘 %s 过孔 %d 个，建议过孔位置 %s" % (net, r["pads"], r["vias"], r["candidate_via"]))
    elif a.what == "stitch":
        for net in pour_nets:
            stitch(cfg, dump_path, a.step, a.apply, net=net)
    elif a.what == "teardrop":
        r = teardrop(a.shape)
        print("泪滴：", r)
        if r.get("applied"):
            print("重铺 %s 块（加泪滴后必须重铺，否则一堆「泪滴与铺铜间距」错误）" % run(
                "const ps = await eda.pcb_PrimitivePour.getAll(); for (const p of ps) { await p.rebuildCopperRegion(); } return ps.length;", timeout=300))
            print("下一步：drc.py；泪滴个数以保存后的文件为准（audit.py 会读）")


TEARDROP_JS = r'''
function fire(el) { for (const t of ['mouseover','mouseenter','mousedown','mouseup','click']) el.dispatchEvent(new MouseEvent(t, {bubbles: true, cancelable: true, view: window})); }
const sleep = ms => new Promise(r => setTimeout(r, ms));
const menu = [...document.querySelectorAll('span,div')].find(e => e.children.length === 0 && ['工具', '工具 (T)', '工具(T)'].includes((e.textContent || '').trim()) && e.getBoundingClientRect().y < 40);
if (!menu) return {applied: false, error: '找不到顶部菜单「工具」（当前不是 PCB 编辑页？）'};
fire(menu); await sleep(800);
const item = [...document.querySelectorAll('div,span,li')].find(e => e.children.length === 0 && ['泪滴...', '泪滴'].includes((e.textContent || '').trim()) && e.getBoundingClientRect().width > 0);
if (!item) return {applied: false, error: '菜单里没有「泪滴...」（可在界面手动点：工具 → 泪滴）'};
fire(item.parentElement || item); await sleep(1500);
if (!document.querySelector('input[name=operationType]')) return {applied: false, error: '泪滴对话框没有弹出来：工程是只读的（菜单为灰色），或当前不是 PCB'};
const pick = (name, val) => { const r = document.querySelector(`input[name=${name}][value=${val}]`); if (r && !r.checked) r.click(); return !!(r && r.checked); };
const st = {add: pick('operationType', 'add'), all: pick('applyScope', 'all'), shape: pick('tearShape', __SHAPE__)};
const btn = document.querySelector('button.addTearDrop') || [...document.querySelectorAll('button')].find(e => ['应用', '确定', '确认'].includes((e.innerText || '').trim()) && e.getBoundingClientRect().width > 0);
if (!btn) return {applied: false, error: '泪滴对话框里找不到「应用/确定」按钮', st};
btn.click(); await sleep(8000);
const cancel = [...document.querySelectorAll('button')].find(e => ['取消', '关闭'].includes((e.innerText || '').trim()) && e.getBoundingClientRect().width > 0);
if (cancel) cancel.click();
return {applied: true, options: st, closed: !!cancel};
'''


def teardrop_window(shape):
    import os
    import shutil
    import subprocess
    if os.name != "nt":
        return {"applied": False, "error": "桌面端自动加泪滴目前只支持 Windows；请在界面里手动点「工具 → 泪滴」，再跑 pours.py rebuild"}
    name = run(edabridge.JS_PROJECT)["name"]
    exe = shutil.which("pwsh") or shutil.which("powershell")
    ps = os.path.join(os.path.dirname(os.path.abspath(__file__)), "teardrop.ps1")
    r = subprocess.run([exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps, "-Project", name, "-Shape", shape], capture_output=True, timeout=120)
    out = (r.stdout + r.stderr).decode("utf-8", "replace").strip()
    return {"applied": r.returncode == 0 and "applied" in out, "error": "" if r.returncode == 0 else out[-400:]}


def teardrop(shape="arc"):
    """网页端和扩展桥接能直接操作页面；桌面命令行通道没有页面对象，改用 Windows 界面自动化（窗口要可见，不能是 --hidden 打开的）。
    对话框里「圆弧」单选的 value 是 selected、「线条」是 line。"""
    if edabridge.CONN.get("channel") == "cli":
        return teardrop_window(shape)
    return run(TEARDROP_JS.replace("__SHAPE__", json.dumps("selected" if shape == "arc" else "line")), timeout=120)


if __name__ == "__main__":
    main()
