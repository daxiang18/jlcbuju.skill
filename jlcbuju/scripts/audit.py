"""Offline PCB audit engine (zero external dependencies).

Reads a PCB dump JSON exported by `connect.mjs web|desktop dump` (or a compatible
fixture) and checks 10 common layout, routing, via, pour, and DRC hazards.

Usage:
  python scripts/audit.py board_dump.json [--out report.md] [--json report.json]
"""
import argparse
import collections
import json
import math
import sys
from pathlib import Path

MIL_TO_MM = 0.0254


def _mm(v):
    return round(v * MIL_TO_MM, 2)


def _pad_box(p):
    shape = p.get("shape") or ["RECT", 20, 20]
    w = float(shape[1]) if len(shape) > 1 else 20.0
    h = float(shape[2]) if len(shape) > 2 else w
    rot = round(float(p.get("rot", 0))) % 180
    if rot == 90:
        w, h = h, w
    x, y = float(p["x"]), float(p["y"])
    return x - w / 2, y - h / 2, x + w / 2, y + h / 2, min(w, h)


def _pt_in_box(x, y, box, tol=0.5):
    return box[0] - tol <= x <= box[2] + tol and box[1] - tol <= y <= box[3] + tol


def audit_board(data, power_nets=None, allow_outside=None, allow_via_pad=None, max_signal_vias=2):
    """Run all offline checks and return a structured report dictionary."""
    power = set(power_nets or ["GND", "VCC", "+3V3", "+5V", "VBUS", "3V3", "5V"])
    outside_ok = set(allow_outside or [])
    via_pad_ok = set(allow_via_pad or ["EP", "PAD"])

    board_size = data.get("boardSize")  # [w_mil, h_mil] or None
    comps = data.get("comps", [])
    pads = data.get("pads", [])
    lines = data.get("lines", [])
    vias = data.get("vias", [])
    pours = data.get("pours", [])
    drc = data.get("drc") or {}
    teardrops = data.get("teardrops")

    issues = {
        "bottom_comps": [],
        "out_of_board_comps": [],
        "duplicate_vias": [],
        "out_of_board_vias": [],
        "bad_angles": [],
        "dangling_tracks": [],
        "wide_track_on_pad": [],
        "via_in_smd_pad": [],
        "excess_signal_vias": [],
        "pour_and_teardrop": [],
        "drc_summary": [],
    }

    # 1. Bottom-layer components & out-of-board components
    for c in comps:
        ref = c.get("des", "?")
        if c.get("layer") not in (1, None):
            issues["bottom_comps"].append(f"{ref} 在底层 (layer={c.get('layer')})")
        if board_size and ref not in outside_ok:
            bw, bh = board_size
            cx, cy = float(c.get("x", 0)), float(c.get("y", 0))
            if not (0 <= cx <= bw and 0 <= cy <= bh):
                issues["out_of_board_comps"].append(f"{ref} 中心 ({_mm(cx)}, {_mm(cy)})mm 超出板框")

    # 2. Duplicate vias & out-of-board vias
    for i in range(len(vias)):
        v1 = vias[i]
        x1, y1 = float(v1["x"]), float(v1["y"])
        if board_size:
            bw, bh = board_size
            if not (0 <= x1 <= bw and 0 <= y1 <= bh):
                issues["out_of_board_vias"].append(
                    f"过孔({v1.get('net') or '-'}) @ ({_mm(x1)}, {_mm(y1)})mm 在板框外"
                )
        for j in range(i + 1, len(vias)):
            v2 = vias[j]
            d = math.hypot(x1 - float(v2["x"]), y1 - float(v2["y"]))
            min_clear = (float(v1.get("id_", 12)) + float(v2.get("id_", 12))) / 2 + 11.8
            if d < min_clear:
                issues["duplicate_vias"].append(
                    f"过孔间距过近/重合 ({v1.get('net') or '-'} / {v2.get('net') or '-'}) @ ({_mm(x1)}, {_mm(y1)})mm，中心距 {_mm(d)}mm"
                )

    # 3. Precompute pad boxes for pad checks
    smd_pads = []
    all_pad_boxes = []
    for p in pads:
        bx = _pad_box(p)
        all_pad_boxes.append((p, bx))
        if p.get("layer") in (1, 2) and not p.get("hole"):
            smd_pads.append((p, bx))

    # 4. Via-in-pad check
    for v in vias:
        vx, vy = float(v["x"]), float(v["y"])
        for p, bx in smd_pads:
            num = str(p.get("num", ""))
            ref = p.get("ref", "")
            if num in via_pad_ok or f"{ref}.{num}" in via_pad_ok:
                continue
            if _pt_in_box(vx, vy, bx, tol=0.2):
                issues["via_in_smd_pad"].append(
                    f"过孔({v.get('net') or '-'}) 打在贴片焊盘 {ref}.{num} @ ({_mm(vx)}, {_mm(vy)})mm"
                )

    # 5. Track angles (90 deg or acute < 90 deg) & dangling endpoints & wide track on narrow pad
    endpoints = collections.defaultdict(list)
    for idx, l in enumerate(lines):
        x1, y1, x2, y2 = float(l["x1"]), float(l["y1"]), float(l["x2"]), float(l["y2"])
        if math.hypot(x2 - x1, y2 - y1) < 0.05:
            continue
        lay = l.get("layer", 1)
        net = l.get("net") or ""
        w = float(l.get("w", 0))
        k1 = (lay, round(x1, 1), round(y1, 1))
        k2 = (lay, round(x2, 1), round(y2, 1))
        endpoints[k1].append((idx, net, x2 - x1, y2 - y1))
        endpoints[k2].append((idx, net, x1 - x2, y1 - y2))

        # Check track width vs connected SMD pad narrow side
        for ex, ey in ((x1, y1), (x2, y2)):
            for p, bx in smd_pads:
                if p.get("layer") == lay and _pt_in_box(ex, ey, bx, tol=1.0):
                    narrow = bx[4]
                    if w > narrow + 2.0:
                        issues["wide_track_on_pad"].append(
                            f"网络 {net} 线宽 {w:.1f}mil 大于焊盘 {p.get('ref','')}.{p.get('num','')} 窄边 {narrow:.1f}mil @ ({_mm(ex)}, {_mm(ey)})mm"
                        )

    via_pts = [(float(v["x"]), float(v["y"]), float(v.get("od", 24)) / 2 + 1.0) for v in vias]
    for (lay, rx, ry), segs in endpoints.items():
        if len(segs) >= 2:
            # Check pairwise angles between connected segments
            for i in range(len(segs)):
                for j in range(i + 1, len(segs)):
                    _, net1, dx1, dy1 = segs[i]
                    _, net2, dx2, dy2 = segs[j]
                    if net1 != net2:
                        continue
                    n1 = math.hypot(dx1, dy1)
                    n2 = math.hypot(dx2, dy2)
                    if n1 < 1e-6 or n2 < 1e-6:
                        continue
                    cos_a = max(-1.0, min(1.0, (dx1 * dx2 + dy1 * dy2) / (n1 * n2)))
                    deg = math.degrees(math.acos(cos_a))
                    if deg <= 91.0:
                        kind = "锐角" if deg < 89.0 else "直角"
                        issues["bad_angles"].append(
                            f"网络 {net1} 层{lay} 出现{kind} ({deg:.0f}°) @ ({_mm(rx)}, {_mm(ry)})mm"
                        )
        elif len(segs) == 1:
            # Single endpoint: must land on a pad or via
            on_pad = any((p.get("layer") in (lay, 12)) and _pt_in_box(rx, ry, bx, tol=2.0) for p, bx in all_pad_boxes)
            on_via = any(math.hypot(rx - vx, ry - vy) <= vr for vx, vy, vr in via_pts)
            if not on_pad and not on_via:
                issues["dangling_tracks"].append(
                    f"网络 {segs[0][1] or '-'} 层{lay} 疑似断头线 @ ({_mm(rx)}, {_mm(ry)})mm"
                )

    # 6. Signal via budget per net
    net_vias = collections.Counter(v.get("net") for v in vias if v.get("net"))
    for net, cnt in sorted(net_vias.items()):
        if net in power or net.startswith("$"):
            continue
        if cnt > max_signal_vias:
            issues["excess_signal_vias"].append(f"信号网络 {net} 使用了 {cnt} 个过孔（建议 ≤ {max_signal_vias}）")

    # 7. Pours & teardrops
    if not pours:
        issues["pour_and_teardrop"].append("未检测到铺铜区域（双层板通常需顶底层铺 GND 铜）")
    if teardrops is not None and teardrops == 0:
        issues["pour_and_teardrop"].append("未检测到泪滴对象（如项目要求泪滴，请添加后立即重建铺铜）")

    # 8. DRC summary
    if isinstance(drc, dict) and drc.get("total", 0) > 0:
        for name, cnt in drc.get("groups", []):
            if cnt > 0:
                issues["drc_summary"].append(f"原生 DRC「{name}」：{cnt} 条")
        via_disc = [it for it in drc.get("items", []) if "Via(" in it.get("obj1", "") and "Connection" in it.get("type", "")]
        if via_disc:
            issues["drc_summary"].append(
                f"其中 {len(via_disc)} 条为过孔连接性报错：若为铺铜后补打的缝合地孔，请优先执行「重建全部铺铜」"
            )

    total_issues = sum(len(v) for v in issues.values())
    return {
        "project": data.get("project", ""),
        "stats": {
            "comps": len(comps),
            "pads": len(pads),
            "lines": len(lines),
            "vias": len(vias),
            "pours": len(pours),
            "teardrops": teardrops,
            "drc_total": drc.get("total", 0) if isinstance(drc, dict) else 0,
        },
        "total_issues": total_issues,
        "issues": issues,
    }


LABELS = {
    "drc_summary": "原生 DRC 报错汇总",
    "bottom_comps": "器件未在顶层",
    "out_of_board_comps": "器件超出板框",
    "duplicate_vias": "过孔重合 / 孔距过近",
    "out_of_board_vias": "板框外孤立过孔",
    "via_in_smd_pad": "过孔打在贴片焊盘上（盘中孔）",
    "wide_track_on_pad": "线宽大于贴片焊盘窄边",
    "bad_angles": "走线直角 / 锐角",
    "dangling_tracks": "疑似断头线",
    "excess_signal_vias": "信号线过孔数超标",
    "pour_and_teardrop": "铺铜与泪滴提醒",
}


def format_markdown(report):
    s = report["stats"]
    lines = [
        f"# PCB 自动审板报告{(' · ' + report['project']) if report['project'] else ''}",
        "",
        f"- 统计：器件 **{s['comps']}** | 焊盘 **{s['pads']}** | 导线 **{s['lines']}** | 过孔 **{s['vias']}** | 铺铜 **{s['pours']}** | 原生 DRC **{s['drc_total']}** 条",
        f"- 共检出待核对项：**{report['total_issues']}** 项",
        "",
    ]
    if report["total_issues"] == 0:
        lines.append("全部离线检查项通过，未发现异常。交付前请在嘉立创 EDA 中保存并关闭重开复核。")
        return "\n".join(lines) + "\n"
    for key, title in LABELS.items():
        items = report["issues"].get(key) or []
        if not items:
            continue
        lines.append(f"## {title}（{len(items)}）")
        for it in items[:20]:
            lines.append(f"- {it}")
        if len(items) > 20:
            lines.append(f"- …… 其余 {len(items) - 20} 项见 JSON 明细")
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="jlcbuju PCB 离线一键审板")
    ap.add_argument("input", help="connect.mjs dump 导出的 PCB JSON 文件")
    ap.add_argument("--out", help="输出 Markdown 审板报告路径")
    ap.add_argument("--json", dest="json_out", help="输出结构化 JSON 路径")
    ap.add_argument("--max-vias", type=int, default=2, help="单条信号网络允许的最大过孔数（默认 2）")
    ap.add_argument("--power-nets", default="", help="逗号分隔的电源/地网络名（补充默认列表）")
    ap.add_argument("--allow-outside", default="", help="逗号分隔的允许出板器件位号")
    args = ap.parse_args(argv)

    data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    extra_power = [x.strip() for x in args.power_nets.split(",") if x.strip()]
    allow_out = [x.strip() for x in args.allow_outside.split(",") if x.strip()]
    report = audit_board(
        data,
        power_nets=set(["GND", "VCC", "+3V3", "+5V", "VBUS", "3V3", "5V", *extra_power]),
        allow_outside=allow_out,
        max_signal_vias=args.max_vias,
    )
    md = format_markdown(report)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not args.out:
        print(md)
    return 0 if report["total_issues"] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
