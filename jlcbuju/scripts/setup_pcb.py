"""PCB 前期设置：设计规则、网络类、板框/原点、固定坐标器件、禁布区、从原理图导入。默认只预览差异，加 --apply 才写入。

用法：
  python setup_pcb.py rules     [--apply]   # 导线间距 / 线宽 / PWR 规则 / 过孔尺寸 + PWR_Class 网络类并分配 PWR
  python setup_pcb.py outline   [--apply]   # 板框（圆角矩形、线宽、锁定）+ 画布原点放在板框左下角
  python setup_pcb.py fixed     [--apply]   # 按 board.json 的 fixed 放置固定坐标器件并锁定
  python setup_pcb.py keepouts  [--apply]   # 按 board.json 的 keepouts 建禁布区（晶振底层禁走线、电感净空等）
  python setup_pcb.py import    [--apply]   # 从原理图更新 PCB（等同界面「设计 → 从原理图更新」）
  python setup_pcb.py all       [--apply]   # rules → outline → fixed → keepouts

为什么先设规则：先画的线不会自动改宽度，规则后设会留下一堆不合规的线和过孔。
规则写入前会把原配置备份到 _work/rules_backup_<时间>.json。
"""
import argparse
import copy
import json
import time

import boardcfg
from edabridge import require_doc, run

MIL = boardcfg.MIL


def mil2mm(v, rule=None):
    """mil → 规则自己的单位（每条规则带 unit，多数是 mm）。"""
    return round(v * MIL / (boardcfg.unit_mm(rule) if rule else 1), 6)


# ---------------- 规则 ----------------
def rules(cfg, work, apply):
    R = cfg["rules"]
    cur = run("return await eda.pcb_Drc.getCurrentRuleConfiguration();", timeout=120)
    new = copy.deepcopy(cur)
    c = new["config"]
    changes = []

    def setv(path, obj, key, val):
        old = obj.get(key)
        if old is None or abs(float(old) - val) > 1e-6:
            changes.append("%s: %s → %s" % (path, old, val))
            obj[key] = val

    sname, ss = boardcfg.spacing_rule(c)
    for k, t in ss["tables"].items():
        row = t["content"][0]
        want = mil2mm(R["track_clearance_mil"], ss)
        if abs(float(row[0]) - want) > 1e-6:
            changes.append("安全间距 %s 表%s 导线-导线: %s → %s %s" % (sname, k, row[0], want, ss.get("unit", "mm")))
            row[0] = want
    tname, tr = boardcfg.track_rule(c)
    for k, v in tr["form"]["data"].items():
        setv("导线 %s 最小" % tname, v, "minValue", mil2mm(R["track_min_mil"], tr))
        if R.get("track_default_mil") is not None:      # 只要求最小值时默认值可以不给
            setv("导线 %s 默认" % tname, v, "defaultValue", mil2mm(R["track_default_mil"], tr))
    pr = R.get("pwr_rule")
    if pr and pr["name"] not in c["Physics"]["Track"]:
        pwr = copy.deepcopy(tr)
        pwr["editName"] = pr["name"]
        pwr["isSetDefault"] = False
        c["Physics"]["Track"][pr["name"]] = pwr
        changes.append("新建导线规则 %s" % pr["name"])
    for k, v in (c["Physics"]["Track"][pr["name"]]["form"]["data"].items() if pr else ()):
        setv("导线 %s 最小" % pr["name"], v, "minValue", mil2mm(pr["min_mil"], tr))
        setv("导线 %s 默认" % pr["name"], v, "defaultValue", mil2mm(pr["default_mil"], tr))
    vu = c["Physics"]["Via Size"]["viaSize"]
    vs = vu["form"]
    vr = R["via"]
    setv("过孔外径最小", vs, "viaOuterdiameterMin", mil2mm(vr["outer_min_mil"], vu))
    setv("过孔内径最小", vs, "viaInnerdiameterMin", mil2mm(vr["inner_min_mil"], vu))
    if vr.get("set_default", True):
        setv("过孔外径默认", vs, "viaOuterdiameterDefault", mil2mm(vr["outer_min_mil"], vu))
        setv("过孔内径默认", vs, "viaInnerdiameterDefault", mil2mm(vr["inner_min_mil"], vu))

    nc = R.get("net_class") if pr else None
    if not nc:
        print("规则配置：%s（没配网络类：电源规则要在网络规则里逐个电源/地网络选上，脚本不代做）" % cur.get("name"))
        for ch in changes:
            print("  需要改：", ch)
        if apply and changes:
            bk = "%s/rules_backup_%s.json" % (work, time.strftime("%Y%m%d-%H%M%S"))
            boardcfg.write_json(bk, cur)
            print("  写入规则：", run("const cfg = %s; return await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg);" % json.dumps(c, ensure_ascii=False), timeout=120))
        return bool(changes) and not apply
    classes = run("return await eda.pcb_Drc.getAllNetClasses();") or []
    have = next((x for x in classes if x.get("name") == nc["name"]), None)
    need_class = not have or sorted(have.get("nets", [])) != sorted(nc["nets"])
    netrules = run("return await eda.pcb_Drc.getNetRules();") or []
    nr = next((x for x in netrules if x.get("type") == "netClass" and x.get("name") == nc["name"]), None)
    need_assign = need_class or not nr or nr.get("Track") != pr["name"]

    print("规则配置：%s" % cur.get("name"))
    for ch in changes:
        print("  需要改：", ch)
    if not changes:
        print("  规则值全部已符合")
    print("  网络类 %s：%s" % (nc["name"], "需要(重)建，成员 %s" % nc["nets"] if need_class else "已存在且成员一致"))
    print("  网络类分配 %s 规则：%s" % (pr["name"], "需要" if need_assign else "已分配"))
    if not apply:
        return bool(changes or need_class or need_assign)
    if changes:
        bk = "%s/rules_backup_%s.json" % (work, time.strftime("%Y%m%d-%H%M%S"))
        boardcfg.write_json(bk, cur)
        ok = run("const cfg = %s; return await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg);" % json.dumps(c, ensure_ascii=False), timeout=120)
        print("  写入规则：", ok, "（原配置备份 %s）" % bk)
    if need_class or need_assign:
        col = nc.get("color", [255, 0, 0])
        alpha = int(nc.get("alpha", 255))
        clear_gnd = [] if nc.get("keep_gnd_color") else [n for n in nc["nets"] if "gnd" in n.lower()]
        js = r'''
const N = __N__; const NETS = __NETS__; const RULE = __RULE__; const CLEAR_GND = __CLEAR_GND__;
try { await eda.pcb_Drc.deleteNetClass(N); } catch (e) {}
// V4.1.128 会将 alpha 除以 255（传 1 会存为 #rrggbb01 导致铺铜隐形），因此不透明必须传 255
await eda.pcb_Drc.createNetClass(N, NETS, { r: __R, g: __G, b: __B, alpha: __A });
const rules = await eda.pcb_Drc.getNetRules();
for (const r of rules) { if (r.type === 'netClass' && r.name === N) { r['Track'] = RULE; for (const s of (r.sub || [])) s['Track'] = RULE; } }
const ok = await eda.pcb_Drc.overwriteNetRules(rules);
// 清除地网络的特殊覆盖色，确保顶/底层铺铜保留图层本色（红/蓝），避免双面铺铜同色或变暗
const clearedColors = [];
for (const g of CLEAR_GND) {
  try {
    if (eda.pcb_Net && typeof eda.pcb_Net.setNetColor === 'function') {
      await eda.pcb_Net.setNetColor(g, null);
      clearedColors.push(g);
    }
  } catch (e) {}
}
const after = (await eda.pcb_Drc.getNetRules()).filter(r => r.type === 'netClass').map(r => [r.name, r.Track]);
return { ok, after, clearedColors, classes: await eda.pcb_Drc.getAllNetClasses() };
'''.replace("__N__", json.dumps(nc["name"])).replace("__NETS__", json.dumps(nc["nets"], ensure_ascii=False)).replace("__RULE__", json.dumps(pr["name"])) \
            .replace("__CLEAR_GND__", json.dumps(clear_gnd, ensure_ascii=False)) \
            .replace("__R", str(col[0])).replace("__G", str(col[1])).replace("__B", str(col[2])).replace("__A", str(alpha))
        print("  网络类：", json.dumps(run(js, timeout=120), ensure_ascii=False))
    return False


# ---------------- 板框与原点 ----------------
def outline(cfg, apply):
    b = cfg["board"]
    info = run(r'''
const pls = await eda.pcb_PrimitivePolyline.getAll(); const out = [];
for (const p of pls) { if (p.layer !== 11) continue;
  const bb = await eda.pcb_Primitive.getPrimitivesBBox([p.primitiveId]);
  out.push({ id: p.primitiveId, lock: p.primitiveLock, w: p.lineWidth, bb: [bb.minX, bb.minY, bb.maxX, bb.maxY], src: p.polygon ? p.polygon.getSource() : null }); }
return { outlines: out, origin: await eda.pcb_Document.getCanvasOrigin() };
''')
    todo = []
    W, H, R, LW = b["width"], b["height"], b["radius"], b["outline_width"]
    if not info["outlines"]:
        todo.append("create")
        print("板框：没有，需要新建 %g×%g mm、圆角 R%g、线宽 %g mm" % (W, H, R, LW))
    else:
        for o in info["outlines"]:
            bb = [round(v * MIL, 3) for v in o["bb"]]
            w_mm = round(o["w"] * MIL, 4)
            size = (round(bb[2] - bb[0] - w_mm, 3), round(bb[3] - bb[1] - w_mm, 3))
            src = o.get("src") or []
            r_mm = round(src[6] * MIL, 3) if len(src) >= 7 and src[0] == "R" else None
            print("板框：外框 %s mm，尺寸≈%s，线宽 %s mm，圆角 %s mm，锁定 %s" % (bb, size, w_mm, r_mm, o["lock"]))
            if abs(size[0] - W) > 0.01 or abs(size[1] - H) > 0.01:
                print("  × 尺寸与 board.json 不符（脚本不改已有板框；确认后删掉错的板框再跑 outline --apply）")
                todo.append(("manual", "尺寸"))
            if r_mm is not None and abs(r_mm - R) > 0.01:
                print("  × 圆角与 board.json 不符")
                todo.append(("manual", "圆角"))
            if abs(w_mm - LW) > 0.001:
                print("  × 线宽与 board.json 不符")
                todo.append(("manual", "线宽"))
            if not o["lock"]:
                todo.append(("lock", o["id"]))
            mn = (round(bb[0] + w_mm / 2, 3), round(bb[1] + w_mm / 2, 3))
            org = info["origin"] or {}
            if abs(mn[0]) > 0.01 or abs(mn[1]) > 0.01 or abs(org.get("offsetX", 0)) > 0.01 or abs(org.get("offsetY", 0)) > 0.01:
                print("  × 原点不在板框左下角：板框左下角数据坐标 %s mm，画布原点偏移 %s。界面里用「设置画布原点 → 板框左下角」最稳" % (mn, org))
                todo.append(("manual", "原点"))
    if not apply or not todo:
        if not todo:
            print("  板框已符合（存在、已锁定）")
        return bool(todo)
    for t in todo:
        if t == "create":
            js = "const poly = %s; const l = await eda.pcb_PrimitivePolyline.create('', 11, poly, %.4f, true); return l ? l.primitiveId : null;" % (
                boardcfg.outline_polygon_js(cfg), LW / MIL)
            print("  新建板框：", run(js))
        elif t[0] == "manual":
            print("  需手工处理：%s（脚本不自动改板框大小/形状）" % t[1])
        elif t[0] == "lock":
            print("  锁定板框：", run("const p = await eda.pcb_PrimitivePolyline.get(%s); const a = p.toAsync(); a.setState_PrimitiveLock(true); await a.done(); return true;" % json.dumps(t[1])))
    return False


# ---------------- 固定坐标 ----------------
def fixed(cfg, apply):
    """x 或 y 为 null 表示该轴不限（例如「按键 Y=5mm，X 不限」），只定另一轴；rot 为 null 表示角度不限。"""
    F = cfg["fixed"]
    if not F:
        print("board.json 没有 fixed 项")
        return False
    cur = run("return (await eda.pcb_PrimitiveComponent.getAll()).map(c => [c.designator, c.x, c.y, c.rotation, c.primitiveLock, c.layer]);")
    cm = {d: (x * MIL, y * MIL, r, lk, ly) for d, x, y, r, lk, ly in cur}
    todo = []
    for f in F:
        if f["ref"] not in cm:
            print("  × 找不到器件", f["ref"]); continue
        x, y, r, lk, ly = cm[f["ref"]]
        fx, fy, want_rot, want_lock = f.get("x"), f.get("y"), f.get("rot"), f.get("lock", True)
        ok = (fx is None or abs(x - fx) < 0.005) and (fy is None or abs(y - fy) < 0.005) \
            and (want_rot is None or round(r) % 360 == want_rot % 360) and lk == want_lock
        show = lambda v: "不限" if v is None else "%g" % v
        print("  %-7s 现在 (%.3f, %.3f) %s° 锁定=%s 层=%s  目标 (%s, %s) %s° 锁定=%s  %s" % (
            f["ref"], x, y, round(r) % 360, lk, ly, show(fx), show(fy), "任意" if want_rot is None else want_rot, want_lock, "OK" if ok else "需要调整"))
        if not ok:
            todo.append([f["ref"], (x if fx is None else fx) / MIL, (y if fy is None else fy) / MIL, r if want_rot is None else want_rot, want_lock])
    if not apply or not todo:
        return bool(todo)
    js = r'''
const F = __F__; const comps = await eda.pcb_PrimitiveComponent.getAll(); const out = {};
for (const [des, x, y, rot, lock] of F) {
  const c = comps.find(q => q.designator === des);
  const a = c.toAsync(); a.setState_X(x); a.setState_Y(y); a.setState_Rotation(rot); a.setState_PrimitiveLock(lock); await a.done();
  const c2 = await eda.pcb_PrimitiveComponent.get(c.primitiveId);
  out[des] = [c2.x * 0.0254, c2.y * 0.0254, c2.rotation, c2.primitiveLock];
}
return out;
'''.replace("__F__", json.dumps(todo))
    print("  已调整：", json.dumps(run(js, timeout=180), ensure_ascii=False))
    return False


def keepouts(cfg, apply):
    K = cfg["keepouts"]
    if not K:
        print("board.json 没有 keepouts 项")
        return False
    cur = run(r'''
const rs = await eda.pcb_PrimitiveRegion.getAll(); const out = [];
for (const r of rs) { const bb = await eda.pcb_Primitive.getPrimitivesBBox([r.primitiveId]); out.push([r.primitiveId, r.layer, r.ruleType || [], r.regionName || '', [bb.minX, bb.minY, bb.maxX, bb.maxY]]); }
return out;''') or []
    todo = []
    for k in K:
        x0, y0, x1, y1 = k["rect"]
        hit = None
        for rid, layer, rt, name, bb in cur:
            bbm = [v * MIL for v in bb]
            if layer == k["layer"] and abs(bbm[0] - x0) < 0.2 and abs(bbm[1] - y0) < 0.2 and abs(bbm[2] - x1) < 0.2 and abs(bbm[3] - y1) < 0.2:
                hit = (rid, rt)
        print("  %-18s 层%d %s 规则%s：%s" % (k.get("name", ""), k["layer"], k["rect"], k.get("rules", [5]), "已存在 %s" % (hit,) if hit else "需要新建"))
        if not hit:
            todo.append(k)
    if not apply or not todo:
        return bool(todo)
    for k in todo:
        x0, y0, x1, y1 = k["rect"]
        js = ("const poly = eda.pcb_MathPolygon.createPolygon(['R', %.4f, %.4f, %.4f, %.4f, 0, 0]);"
              "const r = await eda.pcb_PrimitiveRegion.create(%d, poly, %s, %s, 4, true); return r ? r.primitiveId : null;"
              % (x0 / MIL, y1 / MIL, (x1 - x0) / MIL, (y1 - y0) / MIL, k["layer"], json.dumps(k.get("rules", [5])), json.dumps(k.get("name", "KEEPOUT"))))
        print("  新建", k.get("name", ""), run(js))
    return False


def do_import(apply):
    n = run("return (await eda.pcb_PrimitiveComponent.getAll()).length;")
    print("PCB 当前器件数：", n)
    if apply:
        print("从原理图更新：", run("const ok = await eda.pcb_Document.importChanges(undefined, true); return {ok, n: (await eda.pcb_PrimitiveComponent.getAll()).length};", timeout=300))
        print("（V4.1 起免确认直接导入；旧版会弹「确认导入信息」，要在界面点「应用修改」）")
        print("更新会清掉器件的锁定状态：接着跑 setup_pcb.py fixed --apply 重新锁定")
    else:
        print("（预览模式：加 --apply 执行「从原理图更新 PCB」）")


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("what", choices=["rules", "outline", "fixed", "keepouts", "import", "all"])
    ap.add_argument("--apply", action="store_true", help="真正写入（默认只预览）")
    a = ap.parse_args()
    cfg = boardcfg.setup(a, require=a.apply)
    require_doc("pcb", a.doc)
    if a.what == "import":
        return do_import(a.apply)
    steps = ["rules", "outline", "fixed", "keepouts"] if a.what == "all" else [a.what]
    pending = []
    for s in steps:
        print("==== %s ====" % s)
        need = {"rules": lambda: rules(cfg, a.work, a.apply), "outline": lambda: outline(cfg, a.apply),
                "fixed": lambda: fixed(cfg, a.apply), "keepouts": lambda: keepouts(cfg, a.apply)}[s]()
        if need:
            pending.append(s)
    if not a.apply:
        print("\n预览结束：%s" % ("需要改动的项 %s，确认后加 --apply" % pending if pending else "全部已符合，无需改动"))
    else:
        print("\n已写入。记得 pcb_ops.py save 保存，并看标签页上的 * 是否消失。")


if __name__ == "__main__":
    main()
