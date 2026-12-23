"""落盘核对：内存里的设计是否真的存进了文件。默认只读；--reopen 会先保存、再关闭并重新打开当前文档。

为什么需要：用 API 删除原理图对象时文档不会被标成「已修改」，eda.sch_Document.save() 照样返回 true，
但什么也没写进去——关掉重开，删掉的东西又回来了。导出 PDF、getProjectFile 读的都是已保存的版本。

用法：
  python persist_check.py            # 下载已保存工程文件，与当前文档（PCB 或原理图页）逐条对比
  python persist_check.py --reopen   # 先快照 → 关闭并重新打开当前文档 → 再快照 → 对比（最彻底，交付前做一次）
判读：只差几条长度 < 0.1 mil 的微线段属正常（编辑器载入时会自动丢掉）。
"""
import argparse
import json
import math
import os
import time

import boardcfg
import projfile
from edabridge import doc_info, open_doc, require_doc, run

MIL = boardcfg.MIL


def cur_doc():
    """当前文档；什么都没打开时，工程里只有一份 PCB 就打开它。"""
    info = doc_info()
    if info.get("documentType") not in (1, 3):
        info = require_doc("pcb")
    return info


def live_pcb():
    import dump_pcb
    return run(dump_pcb.JS, timeout=300)


def live_sch():
    return run(r'''
const cs = await eda.sch_PrimitiveComponent.getAll(); const ws = await eda.sch_PrimitiveWire.getAll();
const ts = await eda.sch_PrimitiveText.getAll(); const rs = await eda.sch_PrimitiveRectangle.getAll();
return { COMPONENT: cs.map(c => c.primitiveId), WIRE: ws.map(w => w.primitiveId), TEXT: ts.map(t => t.primitiveId), RECT: rs.map(r => r.primitiveId) };''', timeout=180)


def compare_saved(work):
    info = cur_doc()
    uuid = info["uuid"]
    _, data = projfile.download(os.path.join(work, "project_saved.epro2"))
    docs = projfile.documents(data)
    if uuid not in docs:
        print("已保存文件里找不到当前文档 %s（新建后还没保存过？）" % uuid)
        return 1
    doc = docs[uuid]
    print("当前文档 %s（%s），已保存版本时间 %s" % (uuid, doc["head"].get("docType"),
          time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(doc["head"].get("updateTime", 0)) / 1000))))
    saved = {}
    for t, h, b in doc["records"]:
        saved.setdefault(t, {})[h.get("id")] = b
    bad = 0
    if doc["head"].get("docType") == "PCB":
        d = live_pcb()
        for typ, live_ids in (("LINE", {t[0] for t in d["tracks"]}), ("VIA", {v[0] for v in d["vias"]}), ("COMPONENT", {c["id"] for c in d["comps"]})):
            s = set(saved.get(typ, {}))
            only_live, only_saved = live_ids - s, s - live_ids
            micro = []
            if typ == "LINE":
                for i in list(only_saved):
                    b = saved["LINE"][i]
                    if math.hypot(b.get("endX", 0) - b.get("startX", 0), b.get("endY", 0) - b.get("startY", 0)) < 0.1:
                        micro.append(i); only_saved.discard(i)
            print("  %-9s 内存 %4d / 文件 %4d   只在内存 %d   只在文件 %d%s" % (typ, len(live_ids), len(s), len(only_live), len(only_saved),
                  "（另有 %d 条 <0.1mil 微线段，载入时会被丢弃，无害）" % len(micro) if micro else ""))
            bad += len(only_live) + len(only_saved)
    else:
        live = live_sch()
        for typ, ids in live.items():
            s = set(saved.get(typ, {}))
            only_live, only_saved = set(ids) - s, s - set(ids)
            print("  %-9s 内存 %4d / 文件 %4d   只在内存 %d   只在文件 %d" % (typ, len(ids), len(s), len(only_live), len(only_saved)))
            if only_saved and typ == "TEXT":
                for i in only_saved:
                    print("     文件里还有、内存里已删：", saved["TEXT"][i].get("content") or saved["TEXT"][i].get("text") or i)
            bad += len(only_live) + len(only_saved)
    print("结论：%s" % ("内存与已保存文件一致" if not bad else "有 %d 处不一致——先保存（界面上确认 * 消失），API 删除的对象要在界面上删一次再保存" % bad))
    return 1 if bad else 0


def comp_changes(before, after, tol=0.01):
    """逐个器件比位置（容差 0.01 mil，存盘有舍入）、角度、锁定、所在层。返回变化说明。"""
    a, b, out = {c["id"]: c for c in before}, {c["id"]: c for c in after}, []
    for i in sorted(set(a) | set(b)):
        if i not in a or i not in b:
            out.append("%s 只在重开%s有" % ((a.get(i) or b[i])["d"], "前" if i in a else "后"))
            continue
        x, y, what = a[i], b[i], []
        if math.hypot(x["x"] - y["x"], x["y"] - y["y"]) > tol:
            what.append("位置 (%.3f, %.3f) → (%.3f, %.3f) mil" % (x["x"], x["y"], y["x"], y["y"]))
        turn = abs(x["r"] - y["r"]) % 360
        if min(turn, 360 - turn) > 0.01:
            what.append("角度 %g → %g" % (x["r"], y["r"]))
        if x["lock"] != y["lock"]:
            what.append("锁定 %s → %s" % (x["lock"], y["lock"]))
        if x["layer"] != y["layer"]:
            what.append("层 %s → %s" % (x["layer"], y["layer"]))
        if what:
            out.append("%s %s" % (x["d"], "；".join(what)))
    return out


def reopen_compare():
    info = cur_doc()
    uuid, tab = info["uuid"], info.get("tabId")
    is_pcb = info.get("documentType") not in (1,)
    saved = run("return await eda.%s.save();" % ("pcb_Document" if is_pcb else "sch_Document"), timeout=120)
    print("重开前先保存：", saved, "（接口删除的原理图对象 save 不会存——那种改动重开后会「回来」，正是要查的）")
    before = live_pcb() if is_pcb else live_sch()
    run("await eda.dmt_EditorControl.closeDocument(%s); await new Promise(r => setTimeout(r, 2000)); return true;" % json.dumps(tab), timeout=180)
    open_doc(uuid)
    after = live_pcb() if is_pcb else live_sch()
    if is_pcb:
        def idx(rows):
            return {r[0]: r for r in rows}
        diffs = 0
        for key, cols in (("tracks", (3, 4, 5, 6, 7)), ("vias", (2, 3, 4, 5))):
            A, B = idx(before[key]), idx(after[key])
            if set(A) != set(B):
                print("  %s ID 集合不同：前 %d 后 %d" % (key, len(A), len(B))); diffs += 1
            md = max((abs(A[i][k] - B[i][k]) for i in set(A) & set(B) for k in cols), default=0)
            print("  %-6s 前 %d 后 %d，最大坐标差 %.6f mil" % (key, len(A), len(B), md))
        moved = comp_changes(before["comps"], after["comps"])
        print("  器件   前 %d 后 %d，有变化 %d 个" % (len(before["comps"]), len(after["comps"]), len(moved)))
        for m in moved[:20]:
            print("     ", m)
        diffs += len(moved)
    else:
        diffs = 0
        for k in before:
            same = set(before[k]) == set(after[k])
            print("  %-9s 前 %d 后 %d %s" % (k, len(before[k]), len(after[k]), "一致" if same else "不一致"))
            diffs += not same
    print("结论：%s" % ("重开后与重开前一致" if not diffs else "重开后有变化——说明有改动没真正存进文件"))
    return 1 if diffs else 0


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("--reopen", action="store_true")
    a = ap.parse_args()
    boardcfg.setup(a)
    raise SystemExit(reopen_compare() if a.reopen else compare_saved(a.work))


if __name__ == "__main__":
    main()
