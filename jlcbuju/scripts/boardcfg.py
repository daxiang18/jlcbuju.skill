"""板子配置（board.json）读取与公共工具。所有脚本共用。

board.json 描述一块板的约束：板框、规则值、固定坐标、禁布区、定位孔、电源网络、顶层专用网络、
过孔预算、铺铜、丝印要求等。完整例子见 examples/demo-board/board.json，字段说明见 references/board-json.md；
也可以 init_board.py 从当前 PCB 生成草稿再改。
坐标单位一律 mm（原点在板框左下角），调用 EDA 接口时再换算成 mil。
"""
import argparse
import copy
import json
import os

import edabridge

MIL = 0.0254          # 1 mil = 0.0254 mm
MM2MIL = 1 / MIL

DEFAULTS = {
    "name": "",
    "board": {"width": 50.0, "height": 50.0, "radius": 0.0, "outline_width": 0.254, "origin": [0, 0]},
    "rules": {
        "track_clearance_mil": 6,
        "track_min_mil": 10, "track_default_mil": 10,
        "pwr_rule": {"name": "PWR", "default_mil": 20, "min_mil": 10},
        "net_class": {"name": "PWR_Class", "nets": [], "color": [255, 0, 0]},
        "via": {"outer_min_mil": 24, "inner_min_mil": 12, "set_default": True},
    },
    # 离线 DRC 用的间距（mm）。track=导线-导线（按项目要求），pad/hole/edge 取嘉立创EDA 默认安全间距表。
    "clearance_mm": {"track": 0.1524, "pad": 0.152, "hole": 0.176, "edge": 0.3},
    "via_mm": {"hole": 0.3048, "dia": 0.6096},
    "fixed": [],
    "keepouts": [],
    "npth": [],
    "mounting_hole_prefixes": ["SCREW", "MH", "HOLE"],
    "power_nets": [],
    "top_only_nets": [],
    "signal_via_budget": 2,
    "widths_mm": {"signal_min": 0.254, "power_min": 0.254, "power_preferred": 0.508},
    "pours": [{"net": "GND", "layer": 1, "name": "GND_TOP"}, {"net": "GND", "layer": 2, "name": "GND_BOTTOM"}],
    "silk": {
        "font": "Arial", "size_mil": 45, "line_width_mil": 6, "rotations": [0, 90], "layer": 3,
        "char_w_mm": 0.74, "char_h_mm": 1.30,
        "hide_designators": [], "designator_overrides": {}, "texts": [], "near_part_texts": [], "header_labels": [],
    },
    "decaps": [],
}


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data, indent=None):
    """data 里不能转成 JSON 的对象按文字写。"""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent, default=str)


def _merge(dst, src):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst[k] = v
    return dst


def load(path):
    cfg = copy.deepcopy(DEFAULTS)
    if path and os.path.exists(path):
        _merge(cfg, read_json(path))
    elif path:
        raise FileNotFoundError("找不到板子配置 %s（先跑 init_board.py 生成）" % path)
    cfg["_path"] = path
    return cfg


def common_args(ap):
    """所有脚本共用的参数：--work 工作目录（存 dump/计划/报告），--board 板子配置。"""
    ap.add_argument("--work", default="_work", help="工作目录（默认 ./_work）")
    ap.add_argument("--board", default=None, help="board.json 路径（默认 <work>/board.json）")
    ap.add_argument("--doc", default=None, help="先在 EDA 里打开这个文档 uuid（PCB 或原理图页），再执行")
    return ap


def setup(args, require=False):
    """读 --board 或 <work>/board.json，并按 <work>/connection.json 选定连接。
    require=True（会写 EDA 或要出报告的命令）时缺配置直接退出，否则用占位默认值并在 stderr 警告。"""
    import sys
    if (not args.board and args.work == "_work" and not os.path.exists(os.path.join("_work", "board.json"))
            and os.path.basename(os.path.abspath(".")) == "_work" and os.path.exists("board.json")):
        args.work = "."      # 当前目录就是 _work：别再在里面建 _work/_work、也别回落默认板框
    os.makedirs(args.work, exist_ok=True)
    edabridge.configure(args.work)
    path = args.board or os.path.join(args.work, "board.json")
    if not os.path.exists(path):
        if args.board or require or getattr(args, "apply", False):
            raise SystemExit("找不到板子配置 %s：先跑 init_board.py 生成草稿并改好，或用 --board 指定" % path)
        print("注意：没找到 %s，用占位默认值（50×50 板框等），结果只能参考。请先跑 init_board.py 生成 board.json 并改成本板的要求。" % path, file=sys.stderr)
        return load(None)
    return load(path)


def wpath(args, name):
    return os.path.join(args.work, name)


def bounds(cfg):
    """板框 (左, 下, 右, 上)，mm。自己画的板原点就在左下角；审别人的板时原点可能在别处，由 board.origin 给出板框左下角的坐标。"""
    b = cfg["board"]
    x0, y0 = b.get("origin") or (0, 0)
    return x0, y0, x0 + b["width"], y0 + b["height"]


def board_poly(cfg):
    from shapely.geometry import box
    x0, y0, x1, y1 = bounds(cfg)
    r = cfg["board"]["radius"]
    if r <= 0:
        return box(x0, y0, x1, y1)
    return box(x0 + r, y0 + r, x1 - r, y1 - r).buffer(r, quad_segs=16)


def outline_polygon_js(cfg):
    """生成 eda.pcb_MathPolygon.createPolygon 的参数（mil）：板框那么大的圆角矩形。"""
    x0, y0, x1, y1 = (v * MM2MIL for v in bounds(cfg))
    return "eda.pcb_MathPolygon.createPolygon(['R', %.4f, %.4f, %.4f, %.4f, 0, %.4f])" % (x0, y1, x1 - x0, y1 - y0, cfg["board"]["radius"] * MM2MIL)


def ground_nets(cfg):
    """地网络：铺铜网络里名字带 GND 的（隔离板可能有两个以上）；没配铺铜时就是 GND。"""
    nets = [n for n in dict.fromkeys(p["net"] for p in cfg.get("pours", [])) if "GND" in n.upper()]
    return nets or ["GND"]


def unit_mm(rule):
    """规则数值的单位换算成 mm 的系数。每条规则自带 unit：新建工程多是 mm，有的老工程是 mil。"""
    return MIL if str(rule.get("unit", "mm")).lower() == "mil" else 1.0


def track_rule(config):
    """默认导线规则（不同模板里名字不一样：copperThickness1oz、trackWidth……）→ (名字, 规则)。"""
    t = config["Physics"]["Track"]
    name = next((k for k, v in t.items() if v.get("isSetDefault")), None) or next(iter(t))
    return name, t[name]


def spacing_rule(config):
    """默认安全间距规则 → (名字, 规则)。"""
    t = config["Spacing"]["Safe Spacing"]
    name = next((k for k, v in t.items() if v.get("isSetDefault") and v.get("tables")), None) or next(k for k, v in t.items() if v.get("tables"))
    return name, t[name]


def is_mounting(cfg, ref):
    return any(ref.startswith(p) for p in cfg["mounting_hole_prefixes"])


def dump_cfg(cfg, path):
    c = {k: v for k, v in cfg.items() if not k.startswith("_")}
    write_json(path, c, indent=1)


if __name__ == "__main__":
    ap = common_args(argparse.ArgumentParser(description="打印合并默认值后的板子配置"))
    a = ap.parse_args()
    print(json.dumps({k: v for k, v in setup(a).items() if not k.startswith("_")}, ensure_ascii=False, indent=1))
