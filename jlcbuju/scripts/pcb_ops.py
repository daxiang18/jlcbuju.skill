"""PCB 小操作合集（会改动 EDA 里的对象）。

用法：
  python pcb_ops.py delete --lines id1,id2 --vias id3          # 按 ID 删导线/过孔
  python pcb_ops.py find --net PC10 --near 25.1,51.55 [--layer 2]  # 找端点落在某点附近的导线 ID（mm）
  python pcb_ops.py move U4 22.5 35 180 [--lock]               # 移动/旋转器件（mm、度）
  python pcb_ops.py refresh-conn [--skip GND]                  # 刷新连接：见下
  python pcb_ops.py save                                       # 保存当前 PCB

refresh-conn：用 API 新建的导线接到「刚建的过孔」上时，嘉立创EDA 偶尔不更新连通关系，
DRC 报 Connection Error（明明画上了却说没连上）。把 DRC 里报错的导线/过孔原样删掉再重建一遍就好。
先跑 drc.py 生成 _work/drc_last.json，再跑本命令，然后再跑一次 drc.py 确认。GND 默认跳过（GND 靠铺铜连通，先铺铜再看）。
"""
import argparse
import json
import math

import boardcfg
from edabridge import require_doc, run

MIL = boardcfg.MIL

JS_CREATE = r'''
const L = __L__; const V = __V__; const out = {lines: [], vias: []};
for (const [net, x, y, hole, dia] of V) { const v = await eda.pcb_PrimitiveVia.create(net, x, y, hole, dia); out.vias.push(v ? v.primitiveId : null); }
for (const [net, layer, x1, y1, x2, y2, w] of L) { const t = await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, w, false); out.lines.push(t ? t.primitiveId : null); }
return out;
'''


def create_lines_vias(lines_mil, vias_mil, chunk=60):
    """lines: [网络, 层, x1, y1, x2, y2, 线宽]；vias: [网络, x, y, 孔径, 外径]，单位 mil。先建过孔再建导线。"""
    ids = {"lines": [], "vias": []}
    chunks = [lines_mil[i:i + chunk] for i in range(0, len(lines_mil), chunk)] or [[]]
    for k, ch in enumerate(chunks):
        vias = vias_mil if k == 0 else []
        r = run(JS_CREATE.replace("__L__", json.dumps(ch)).replace("__V__", json.dumps(vias)), timeout=240)
        ids["lines"] += r["lines"]
        ids["vias"] += r["vias"]
    return ids


def delete(lines, vias):
    code = "let n=0;"
    if lines:
        code += "await eda.pcb_PrimitiveLine.delete(%s); n+=%d;" % (json.dumps(lines), len(lines))
    if vias:
        code += "await eda.pcb_PrimitiveVia.delete(%s); n+=%d;" % (json.dumps(vias), len(vias))
    code += "return [n, (await eda.pcb_PrimitiveLine.getAll()).length, (await eda.pcb_PrimitiveVia.getAll()).length];"
    return run(code, timeout=180)


def find(net, x, y, layer=None, tol=0.02):
    ls = run("return (await eda.pcb_PrimitiveLine.getAll()).map(l => [l.primitiveId, l.net, l.layer, l.startX, l.startY, l.endX, l.endY, l.lineWidth]);")
    vs = run("return (await eda.pcb_PrimitiveVia.getAll()).map(v => [v.primitiveId, v.net, v.x, v.y]);")
    out = []
    for t in ls:
        if net and t[1] != net or (layer and t[2] != layer):
            continue
        for (px, py) in ((t[3], t[4]), (t[5], t[6])):
            if math.hypot(px * MIL - x, py * MIL - y) < tol:
                out.append(["line", t[0], t[1], t[2], round(t[3] * MIL, 3), round(t[4] * MIL, 3), round(t[5] * MIL, 3), round(t[6] * MIL, 3), round(t[7] * MIL, 3)])
                break
    for v in vs:
        if (not net or v[1] == net) and math.hypot(v[2] * MIL - x, v[3] * MIL - y) < tol:
            out.append(["via", v[0], v[1], round(v[2] * MIL, 3), round(v[3] * MIL, 3)])
    return out


def move(ref, x, y, rot, lock=None):
    code = ("const c=(await eda.pcb_PrimitiveComponent.getAll()).find(q=>q.designator===%s);"
            "if(!c) return 'not found'; const a=c.toAsync(); a.setState_X(%f); a.setState_Y(%f); a.setState_Rotation(%f);%s"
            "await a.done(); const c2=await eda.pcb_PrimitiveComponent.get(c.primitiveId); return [c2.x*0.0254, c2.y*0.0254, c2.rotation, c2.primitiveLock];"
            % (json.dumps(ref), x / MIL, y / MIL, rot, "" if lock is None else " a.setState_PrimitiveLock(%s);" % ("true" if lock else "false")))
    return run(code)


JS_REFRESH = r'''
const ids = new Set(__IDS__);
const ls = (await eda.pcb_PrimitiveLine.getAll()).filter(l => ids.has(l.primitiveId));
const vs = (await eda.pcb_PrimitiveVia.getAll()).filter(v => ids.has(v.primitiveId));
const li = ls.map(l => [l.net, l.layer, l.startX, l.startY, l.endX, l.endY, l.lineWidth]);
const vi = vs.map(v => [v.net, v.x, v.y, v.holeDiameter, v.diameter]);
if (ls.length) await eda.pcb_PrimitiveLine.delete(ls.map(l => l.primitiveId));
if (vs.length) await eda.pcb_PrimitiveVia.delete(vs.map(v => v.primitiveId));
let n = 0;
for (const [net, x, y, h, d] of vi) { if (await eda.pcb_PrimitiveVia.create(net, x, y, h, d)) n++; }
for (const [net, layer, x1, y1, x2, y2, w] of li) { if (await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, w, false)) n++; }
return [ls.length, vs.length, n];
'''


def refresh_conn(drc_json, skip):
    r = boardcfg.read_json(drc_json)
    ids = []
    for top in r:
        if top.get("name") != "Connection Error":
            continue
        for grp in top.get("list", []):
            if grp.get("name") in skip:
                continue
            for it in grp.get("list", []):
                ids += it.get("objs", [])
    if not ids:
        return "没有需要刷新的 Connection Error 对象"
    lines, vias, n = run(JS_REFRESH.replace("__IDS__", json.dumps(ids)), timeout=240)
    return "刷新：导线 %d 过孔 %d，重建成功 %d" % (lines, vias, n)


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("delete"); s.add_argument("--lines", default=""); s.add_argument("--vias", default="")
    s = sub.add_parser("find"); s.add_argument("--net", default=None); s.add_argument("--near", required=True); s.add_argument("--layer", type=int, default=None); s.add_argument("--tol", type=float, default=0.02)
    s = sub.add_parser("move"); s.add_argument("ref"); s.add_argument("x", type=float); s.add_argument("y", type=float); s.add_argument("rot", type=float)
    s.add_argument("--lock", action="store_true"); s.add_argument("--unlock", action="store_true")
    s = sub.add_parser("refresh-conn"); s.add_argument("--skip", default="GND")
    sub.add_parser("save")
    a = ap.parse_args()
    boardcfg.setup(a)
    require_doc("pcb", a.doc)
    if a.cmd == "delete":
        print(delete([x for x in a.lines.split(",") if x], [x for x in a.vias.split(",") if x]))
    elif a.cmd == "find":
        x, y = (float(v) for v in a.near.split(","))
        for row in find(a.net, x, y, a.layer, a.tol):
            print(row)
    elif a.cmd == "move":
        print(move(a.ref, a.x, a.y, a.rot, True if a.lock else (False if a.unlock else None)))
    elif a.cmd == "refresh-conn":
        print(refresh_conn(boardcfg.wpath(a, "drc_last.json"), set(a.skip.split(","))))
    elif a.cmd == "save":
        print("save", run("return await eda.pcb_Document.save();", timeout=120))


if __name__ == "__main__":
    main()
