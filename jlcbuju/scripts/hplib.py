"""手工规划布线工具：在 Python 里用坐标「画」走线和过孔 → 离线 DRC + 拐角检查 → 零冲突再提交到 EDA。

这是这套流程布线的主力方法（自动布线器在细间距芯片周围效果很差，过孔数也控制不住）。
每个布线阶段写一个小脚本（stage_xxx.py），例如：

    import sys
    from hplib import HP
    h = HP()                      # 读 _work/pcb_dump.json 和 _work/board.json
    P = h.P                       # P("U4", 12) → 焊盘中心 (x, y) mm
    h.poly("OSC_IN", [P("U4", 5), (24.25, 42.0), P("X1", 1)])          # 默认 10mil 顶层，自动 45° 倒角
    h.poly("+3V3", [P("C5", 2), (40.4, 23.8), (43.95, 23.8)], w=0.508)  # 电源 20mil
    h.via("PC10", 25.1, 51.55)                                          # 24/12mil 过孔
    h.poly("PC10", [(25.1, 51.55), (25.1, 58.3)], layer=2)              # 底层
    h.run_stage("xtal")           # 只检查；加命令行参数 commit 才真正提交

坐标 mm，原点在板框左下角。poly() 对 >50° 的转折自动切出 45° 倒角（chamfer 指倒角边长，0 表示不倒角）。
提交前一定先跑一次 dump_pcb.py，让规划基于最新状态；提交后跑 drc.py，有 Connection Error 用 pcb_ops.py refresh-conn。
"""
import copy
import math
import os
import sys

import boardcfg
import edabridge
import geom
import quality

MIL = boardcfg.MIL


class HP:
    def __init__(self, work=None, dump="pcb_dump.json", board=None):
        work = work or os.environ.get("JLCBUJU_WORK", "_work")
        self.work = work
        edabridge.configure(work)
        bpath = board or os.path.join(work, "board.json")
        if board and not os.path.exists(board):
            raise FileNotFoundError(board)
        if not os.path.exists(bpath):
            print("注意：没找到 %s：离线检查按占位默认规则算，和本板要求可能不一致" % bpath, file=sys.stderr)
        self.cfg = boardcfg.load(bpath if os.path.exists(bpath) else None)
        geom.configure(self.cfg)
        self.dump = os.path.join(work, dump)
        self.D0 = boardcfg.read_json(self.dump)
        self.PADS = {}
        for c in self.D0["comps"]:
            for p in c["pads"]:
                key = (c["d"], str(p[0]))
                if key in self.PADS:
                    key = (c["d"], str(p[0]) + "b")
                self.PADS[key] = {"x": p[1] * MIL, "y": p[2] * MIL, "net": p[3]}
        self.lines, self.vias = [], []
        v = self.cfg["via_mm"]
        self.via_hole, self.via_dia = v["hole"], v["dia"]

    def P(self, ref, pin):
        p = self.PADS[(ref, str(pin))]
        return (p["x"], p["y"])

    def net_of(self, ref, pin):
        return self.PADS[(ref, str(pin))]["net"]

    def poly(self, net, pts, w=0.254, layer=1, chamfer=0.5):
        pts = [tuple(p) for p in pts]
        if chamfer and len(pts) > 2:
            out = [pts[0]]
            for i in range(1, len(pts) - 1):
                a, b, c = out[-1], pts[i], pts[i + 1]
                v1 = (b[0] - a[0], b[1] - a[1]); v2 = (c[0] - b[0], c[1] - b[1])
                l1, l2 = math.hypot(*v1), math.hypot(*v2)
                if l1 < 1e-6 or l2 < 1e-6:
                    continue
                dev = math.degrees(math.acos(max(-1, min(1, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))))
                if dev > 50:
                    cc = min(chamfer, 0.45 * l1, 0.45 * l2)
                    out.append((b[0] - v1[0] / l1 * cc, b[1] - v1[1] / l1 * cc))
                    out.append((b[0] + v2[0] / l2 * cc, b[1] + v2[1] / l2 * cc))
                else:
                    out.append(b)
            out.append(pts[-1])
            pts = out
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
                continue
            self.lines.append([net, layer, round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4), w])

    def via(self, net, x, y):
        self.vias.append([net, round(x, 4), round(y, 4), self.via_hole, self.via_dia])

    def check(self, tag, show=25):
        """离线 DRC（只报新对象相关的冲突）+ 拐角检查。返回违例列表。"""
        boardcfg.write_json(os.path.join(self.work, "plan_%s.json" % tag), {"lines": self.lines, "vias": self.vias})
        items, _, d = geom.load_items(self.dump)
        items += geom.plan_items(self.lines, self.vias)
        v = geom.drc(items, only_new=True)
        print("[%s] 新导线 %d 段，新过孔 %d 个；离线 DRC 违例 %d" % (tag, len(self.lines), len(self.vias), len(v)))
        for x in v[:show]:
            print("    %.3f < %.3f  L%s  %s <-> %s" % (x[0], x[1], x[2], geom.describe(x[3]), geom.describe(x[4])))
        for layer, it in geom.keepout_vias(items, only_new=True):
            print("    注意：信号过孔落在禁走线区", geom.describe(it))
        dd = copy.deepcopy(d)
        for (net, layer, x1, y1, x2, y2, w) in self.lines:
            dd["tracks"].append(["new", net, layer, x1 / MIL, y1 / MIL, x2 / MIL, y2 / MIL, w / MIL, False])
        for (net, x, y, h, dia) in self.vias:
            dd["vias"].append(["new", net, x / MIL, y / MIL, h / MIL, dia / MIL])
        boardcfg.write_json(os.path.join(self.work, "pcb_plan_%s.json" % tag), dd)
        touched = {(l[0], l[1]) for l in self.lines}
        segs = [s for s in quality.tracks_mm(dd) if (s[0], s[1]) in touched]
        acute, right = quality.corners(segs)
        odd = quality.non45([s for s in quality.tracks_mm({"tracks": dd["tracks"][len(d["tracks"]):]})])
        if acute or right:
            print("    拐角问题（锐角/直角）:", (acute + right)[:12])
        if odd:
            print("    非 45° 线段:", [(n, l, a, b) for n, l, a, b in odd[:8]])
        vc = quality.vias_per_net(dd)
        over = {n: c for n, c in vc.items() if n not in self.cfg["power_nets"] and c > self.cfg["signal_via_budget"]}
        if over:
            print("    超过过孔预算的信号网络:", over)
        return v

    def commit(self, tag):
        """提交到 EDA：每批 60 段导线；过孔放在第一批。返回新对象 ID，并写 route_ids_<tag>.json。"""
        from pcb_ops import create_lines_vias
        ids = create_lines_vias([[n, l, x1 / MIL, y1 / MIL, x2 / MIL, y2 / MIL, w / MIL] for (n, l, x1, y1, x2, y2, w) in self.lines],
                                [[n, x / MIL, y / MIL, h / MIL, dia / MIL] for (n, x, y, h, dia) in self.vias])
        boardcfg.write_json(os.path.join(self.work, "route_ids_%s.json" % tag), ids)
        bad = sum(1 for x in ids["lines"] if not x) + sum(1 for x in ids["vias"] if not x)
        print("[%s] 已提交 导线 %d 过孔 %d 失败 %d" % (tag, len(ids["lines"]), len(ids["vias"]), bad))
        return ids

    def run_stage(self, tag):
        """检查；命令行带 commit 且离线零违例时才提交。"""
        v = self.check(tag)
        if len(sys.argv) > 1 and sys.argv[1] == "commit":
            if v:
                print("有离线违例，未提交。")
            else:
                self.commit(tag)
        return v
