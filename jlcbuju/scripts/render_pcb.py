"""把 dump 渲染成 PNG（顶层红、底层蓝、焊盘橙/灰、过孔绿、器件框黄），可叠加丝印计划框。用来快速看规划效果，不代替官方导出图。

用法：python render_pcb.py [--dump pcb_dump.json] [--out pcb.png] [--scale 14] [--crop x0,y0,x1,y1] [--silk]
  规划阶段可渲染 hplib 生成的 _work/pcb_plan_<tag>.json 看新线的位置。
"""
import argparse

from PIL import Image, ImageDraw, ImageFont

import boardcfg

MIL = boardcfg.MIL


def font(size, cjk=True):
    for f in (["C:/Windows/Fonts/msyh.ttc"] if cjk else []) + ["C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(f, size)
        except Exception:
            pass
    return ImageFont.load_default()


def render(cfg, d, out, S=14.0, crop=None, silk=None):
    bx0_, by0_, bx1_, by1_ = boardcfg.bounds(cfg)
    x0, y0, x1, y1 = crop or (bx0_ - 1, by0_ - 1, bx1_ + 1, by1_ + 1)
    img = Image.new("RGB", (int((x1 - x0) * S), int((y1 - y0) * S)), (20, 20, 20))
    dr = ImageDraw.Draw(img)
    f1, f2 = font(max(9, int(S * 0.55))), font(max(7, int(S * 0.32)), False)
    P = lambda x, y: ((x - x0) * S, (y1 - y) * S)
    bp = boardcfg.board_poly(cfg)
    dr.line([P(x, y) for x, y in bp.exterior.coords], fill=(200, 0, 200), width=2)
    for k in range(0, int(bx1_ - bx0_) + 1, 5):
        dr.line([P(bx0_ + k, by0_), P(bx0_ + k, by1_)], fill=(45, 45, 45))
    for k in range(0, int(by1_ - by0_) + 1, 5):
        dr.line([P(bx0_, by0_ + k), P(bx1_, by0_ + k)], fill=(45, 45, 45))
    for c in d["comps"]:
        bx0, by0, bx1, by1 = [v * MIL for v in c["bb"]]
        dr.rectangle([P(bx0, by1), P(bx1, by0)], outline=(220, 200, 0), width=1)
        dr.text(P(bx0, by1 + 0.6), c["d"], fill=(255, 255, 120), font=f1)
    for t in d["tracks"]:
        col = (230, 40, 40) if t[2] == 1 else (60, 110, 255)
        if t[0] == "new":
            col = (255, 150, 150) if t[2] == 1 else (150, 190, 255)
        dr.line([P(t[3] * MIL, t[4] * MIL), P(t[5] * MIL, t[6] * MIL)], fill=col, width=max(1, int(t[7] * MIL * S)))
    for c in d["comps"] + [{"pads": [p[:8] for p in d.get("free_pads", [])]}]:
        for p in c["pads"]:
            num, px, py, net, shp, prot, layer, hole = p
            px, py = px * MIL, py * MIL
            w = h = 0.6
            if shp and len(shp) >= 3 and isinstance(shp[1], (int, float)):
                w, h = shp[1] * MIL, shp[2] * MIL
            if abs(((prot or 0) % 180) - 90) < 1:
                w, h = h, w
            draw = dr.ellipse if shp and shp[0] in ("ELLIPSE", "CIRCLE") else dr.rectangle
            draw([P(px - w / 2, py + h / 2), P(px + w / 2, py - h / 2)], fill=(200, 120, 0) if layer == 1 else (180, 180, 180))
            if net and S >= 20:
                dr.text(P(px - w / 2, py + 0.15), net[:7], fill=(255, 255, 255), font=f2)
    for v in d["vias"]:
        r = v[5] * MIL / 2
        dr.ellipse([P(v[2] * MIL - r, v[3] * MIL + r), P(v[2] * MIL + r, v[3] * MIL - r)], fill=(0, 200, 120) if v[0] != "new" else (150, 255, 200))
    if silk:
        H, CW = cfg["silk"]["char_h_mm"], cfg["silk"]["char_w_mm"]
        items = [(n, x, y, r) for n, (x, y, r) in silk["designators"].items()] + [tuple(t) for t in silk["texts"]]
        for text, x, y, rot in items:
            w = CW * len(text) + 0.1
            bx = (x - H / 2, y - w / 2, x + H / 2, y + w / 2) if rot % 180 == 90 else (x - w / 2, y - H / 2, x + w / 2, y + H / 2)
            dr.rectangle([P(bx[0], bx[3]), P(bx[2], bx[1])], outline=(120, 255, 255))
            if rot % 180 == 0:
                dr.text(P(bx[0] + 0.05, bx[3] - 0.05), text, fill=(120, 255, 255), font=f2)
    img.save(out)
    return img.size


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("--dump", default="pcb_dump.json"); ap.add_argument("--out", default="pcb.png")
    ap.add_argument("--scale", type=float, default=14.0); ap.add_argument("--crop", default=None); ap.add_argument("--silk", action="store_true")
    a = ap.parse_args()
    cfg = boardcfg.setup(a)
    d = boardcfg.read_json(boardcfg.wpath(a, a.dump))
    silk = boardcfg.read_json(boardcfg.wpath(a, "silk_plan.json")) if a.silk else None
    size = render(cfg, d, boardcfg.wpath(a, a.out), a.scale, [float(v) for v in a.crop.split(",")] if a.crop else None, silk)
    print("saved", boardcfg.wpath(a, a.out), size)


if __name__ == "__main__":
    main()
