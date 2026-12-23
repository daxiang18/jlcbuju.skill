"""示例板 · 第一步：电源。先画主干，供电线一律先落电容焊盘再到芯片引脚。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from hplib import HP

h = HP()          # 读 _work/pcb_dump.json 和 _work/board.json
P = h.P           # P("U2", 4) → 焊盘中心坐标，mm
W = 0.508; B = 2
# VBUS：Type-C 两个 VBUS 焊盘在插座体下方连起来 → C1 → 稳压器 EN、VIN
l, r = P("J1", "B4A9"), P("J1", "A4B9")
h.poly("VBUS", [l, (l[0], 4.3), (r[0], 4.3), r], w=W)
c = P("C1", 1)
h.poly("VBUS", [r, (r[0], c[1] - (c[0] - r[0])), c], w=W)
en, vin = P("U1", 3), P("U1", 1)
h.poly("VBUS", [c, (c[0] + 0.4, c[1]), (c[0] + 0.4 + c[1] - en[1], en[1]), en], w=0.4)
h.poly("VBUS", [(18.4, en[1]), (18.9, en[1] + 0.5), (18.9, vin[1] - 0.5), (19.4, vin[1]), vin], w=0.4)
# 3V3：稳压器输出 → C2 → C3 → 单片机
o, c2, c3, v = P("U1", 5), P("C2", 1), P("C3", 1), P("U2", 9)
h.poly("3V3", [o, c2, (c2[0] + 0.4, c2[1] + 0.4), (c2[0] + 0.4, 11.4), (c3[0], 11.4 + c2[0] + 0.4 - c3[0]), c3], w=W)
h.poly("3V3", [(c3[0] + 0.15, c3[1]), v], w=0.3)       # 起点错开焊盘中心，避免两段线在中心成直角
# 3V3 主干走底层，去排针、下载口和复位上拉
h.via("3V3", c3[0], 14.5)
h1, h2 = P("H1", 6), P("H2", 1)
h.poly("3V3", [(c3[0], 14.5), (c3[0], h1[1] - 1), (c3[0] + 1, h1[1]), h1], w=W, layer=B)
h.poly("3V3", [(37, h1[1]), (37, h2[1] - (37 - h2[0])), h2], w=W, layer=B)
r3 = P("R3", 1)
h.via("3V3", r3[0], 22.9)
h.poly("3V3", [r3, (r3[0], 22.9)], w=W)
h.poly("3V3", [(r3[0], 22.9), (c3[0] - 0.4, 22.9), (c3[0], 22.5)], w=W, layer=B)
# 芯片地脚：就近打孔下地，其余地焊盘靠铺铜
g = P("U1", 2); h.poly("GND", [g, (21.2, g[1])], w=0.3); h.via("GND", 21.2, g[1])
g = P("U2", 7); h.poly("GND", [g, (27.6, g[1])], w=0.3); h.via("GND", 27.6, g[1])
h.run_stage("power")
