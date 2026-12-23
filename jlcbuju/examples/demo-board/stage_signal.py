"""示例板 · 第二步：信号。单片机右侧到排针保持上下顺序，同层不交叉；只有 SWIO 换一次层。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from hplib import HP

h = HP()          # 读 _work/pcb_dump.json 和 _work/board.json
P = h.P           # P("U2", 4) → 焊盘中心坐标，mm
W = 0.2032
h.poly("CC1", [P("J1", "A5"), P("R1", 1)], w=W)
h.poly("CC2", [P("J1", "B5"), P("R2", 1)], w=W)
# 复位：主线一条，电容和上拉 T 接
n, k3, k4 = P("U2", 4), P("SW1", 3), P("SW1", 4)
x = k4[0] + (k4[1] - n[1])
h.poly("NRST", [n, (x, n[1]), k4], w=W)
h.poly("NRST", [k3, (k3[0] + (n[1] - k3[1]), n[1]), (x + 0.3, n[1])], w=W)
for ref, pin in (("C4", 1), ("R3", 2)):
    p = P(ref, pin); h.poly("NRST", [p, (p[0], n[1])], w=W)
# 排针：左列直接进，右列从两行之间的缝里进
def left(net, pin, hp, x):
    a, b = P("U2", pin), P("H1", hp); d = b[1] - a[1]
    h.poly(net, [a, (x, a[1]), (x + abs(d), b[1]), b], w=W)
def right(net, pin, hp, x, y):
    a, b = P("U2", pin), P("H1", hp); d = y - a[1]
    h.poly(net, [a, (x, a[1]), (x + abs(d), y), (b[0] - (y - b[1]), y), b], w=W)
a = P("U2", 10); b = P("H1", 7); y = b[1] + 1.27
h.poly("PC0", [a, (27.0, a[1]), (27.0 + a[1] - y, y), (b[0] - 1.27, y), b], w=W)
left("PC1", 11, 2, 38.0);  right("PC2", 12, 8, 38.6, P("H1", 8)[1] + 1.27)
left("PC3", 13, 3, 39.0);  right("PC4", 14, 9, 39.0, P("H1", 9)[1] + 1.27)
left("PC5", 15, 4, 38.4);  right("PC6", 16, 10, 37.6, P("H1", 10)[1] + 1.27)
left("PC7", 17, 5, 36.9)
# 串口：从单片机左侧出来绕过顶部，RX 在外圈，正好对上排针的上下顺序
t, b = P("U2", 2), P("H1", 11); y = b[1] + 1.27
h.poly("TX", [t, (23.9, t[1]), (23.9, 27.0), (41.52 - (27.0 - y), 27.0), (41.52, y), (b[0] - 1.27, y), b], w=W)
t, b = P("U2", 3), P("H1", 12); y = b[1] + 1.27
h.poly("RX", [t, (23.2, t[1]), (23.2, 27.8), (41.98 - (27.8 - y), 27.8), (41.98, y), (b[0] - 1.27, y), b], w=W)
# 下载口：越过串口两根线，换一次层
s, d = P("U2", 18), P("H2", 2)
h.poly("SWIO", [s, (33.2, s[1]), (34.0, s[1] + 0.8), (34.0, 25.6)], w=W)
h.via("SWIO", 34.0, 25.6)
h.poly("SWIO", [(34.0, 25.6), (34.0, d[1] - 1.0), d], w=W, layer=2)
# 指示灯
a, b = P("U2", 20), P("R4", 1)
h.poly("LED", [a, (a[0], b[1] - (b[0] - a[0])), b], w=W)
h.poly("LED_A", [P("R4", 2), P("LED1", 1)], w=W)
h.run_stage("signal")
