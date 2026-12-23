"""把当前打开的 PCB 导出成 dump（器件/焊盘/导线/过孔/圆弧/禁布区），供离线检查和规划使用。只读。

用法：python dump_pcb.py [--work _work] [--out pcb_dump.json]
dump 里坐标是 mil（EDA 原生单位）：
  comps:  {d 位号, id, x, y, r 旋转, lock, layer, bb[minX,minY,maxX,maxY], pads[[编号,x,y,网络,形状,旋转,层,孔]]}
  tracks: [id, 网络, 层, x1, y1, x2, y2, 线宽, 锁定]
  vias:   [id, 网络, x, y, 孔径, 外径]
  regions:[id, 层, 规则类型列表, [minX,minY,maxX,maxY]]
  free_pads: 不属于任何器件的独立焊盘 [编号,x,y,网络,形状,旋转,层,孔,id]
"""
import argparse

import boardcfg
from edabridge import require_doc, run

JS = r'''
const comps = await eda.pcb_PrimitiveComponent.getAll();
if (!comps) throw new Error('当前文档不是 PCB：先 eda.dmt_EditorControl.openDocument(<PCB uuid>)');
const out = { comps: [], tracks: [], vias: [], arcs: [], regions: [], free_pads: [] };
const owned = new Set();
for (const c of comps) {
  const bb = await eda.pcb_Primitive.getPrimitivesBBox([c.primitiveId]);
  const pads = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.primitiveId);
  for (const p of pads || []) owned.add(p.primitiveId);
  out.comps.push({ d: c.designator, id: c.primitiveId, x: c.x, y: c.y, r: c.rotation, lock: c.primitiveLock, layer: c.layer,
    bb: [bb.minX, bb.minY, bb.maxX, bb.maxY],
    pads: (pads || []).map(p => [p.padNumber, p.x, p.y, p.net, p.pad, p.rotation, p.layer, p.hole]) });
}
const allPads = await eda.pcb_PrimitivePad.getAll();
out.free_pads = (allPads || []).filter(p => !owned.has(p.primitiveId)).map(p => [p.padNumber, p.x, p.y, p.net, p.pad, p.rotation, p.layer, p.hole, p.primitiveId]);
const lines = await eda.pcb_PrimitiveLine.getAll();
out.tracks = lines.map(l => [l.primitiveId, l.net, l.layer, l.startX, l.startY, l.endX, l.endY, l.lineWidth, l.primitiveLock]);
const vias = await eda.pcb_PrimitiveVia.getAll();
out.vias = vias.map(v => [v.primitiveId, v.net, v.x, v.y, v.holeDiameter, v.diameter]);
const arcs = await eda.pcb_PrimitiveArc.getAll();
out.arcs = arcs.map(a => [a.primitiveId, a.net, a.layer, a.startX, a.startY, a.endX, a.endY, a.arcAngle, a.lineWidth]);
try {
  const rs = await eda.pcb_PrimitiveRegion.getAll();
  for (const r of rs) {
    const bb = await eda.pcb_Primitive.getPrimitivesBBox([r.primitiveId]);
    out.regions.push([r.primitiveId, r.layer, r.ruleType || [], [bb.minX, bb.minY, bb.maxX, bb.maxY]]);
  }
} catch (e) { out.regionsErr = String(e); }
return out;
'''


def fix_pads(d):
    """早期封装迁移来的焊盘，宽或高可能有一项还是 mm（官方示例工程里就有）。真实焊盘不会小于 5 mil，小于的按 mm 换算。"""
    for p in [p for c in d["comps"] for p in c["pads"]] + d.get("free_pads", []):
        s = p[4]
        if s and len(s) >= 3 and all(isinstance(v, (int, float)) for v in s[1:3]):
            s[1:3] = [v / 0.0254 if 0 < v < 5 else v for v in s[1:3]]
    return d


def dump(out_path):
    d = fix_pads(run(JS, timeout=300))
    boardcfg.write_json(out_path, d)
    return d


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("--out", default="pcb_dump.json", help="输出文件名（放在 work 目录）")
    a = ap.parse_args()
    boardcfg.setup(a)
    require_doc("pcb", a.doc)
    d = dump(boardcfg.wpath(a, a.out))
    print("comps", len(d["comps"]), "tracks", len(d["tracks"]), "vias", len(d["vias"]), "arcs", len(d["arcs"]),
          "regions", len(d["regions"]), "->", boardcfg.wpath(a, a.out))


if __name__ == "__main__":
    main()
