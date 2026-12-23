"""运行嘉立创EDA 官方 DRC 并汇总（PCB 或原理图）。只读。

用法：
  python drc.py              # PCB DRC → _work/drc_last.json
  python drc.py --sch        # 原理图 DRC（当前打开的原理图页）→ _work/sch_drc_last.json
  python drc.py --sch --strict-warn   # 原理图警告（引脚悬空等）也算不通过
退出码：0 = 零错误；1 = 有错误（方便在流水线里当闸门）。
PCB：结果是嵌套列表 [{name: 错误类别, list: [{name: 网络/对象, list: [{objs: [ID...], ...}]}]}]，空列表才是零错误。
原理图：check(..., true) 可能只回 [{type, count}] 计数、不给明细。明细从界面底部 DRC 面板的文字里读：
桥接脚本跑在 EDA 主页面里，能直接读 document（#panelDrcPrimaryLog），不用截图——窗口被挡住/不重绘时也能读。
每条形如「[致命错误] : 引脚 $1I46P7(1)、$1I49P11(A) 的端点重叠且未连接。」「[警告] : 发现元件引脚悬空… : U1.2,R2.1」。
"""
import argparse
import collections
import json
import re
import sys

import boardcfg
from edabridge import require_doc, run


def summarize(r):
    cnt = collections.Counter()
    nets = collections.defaultdict(collections.Counter)

    def leaves(node):
        if isinstance(node, dict):
            sub = node.get("list")
            if isinstance(sub, list) and sub:
                for x in sub:
                    yield from leaves(x)
            else:
                yield node
        elif isinstance(node, list):
            for x in node:
                yield from leaves(x)
    for top in (r if isinstance(r, list) else []):
        name = top.get("name", "?") if isinstance(top, dict) else "?"
        for grp in (top.get("list", []) if isinstance(top, dict) else []):
            gname = grp.get("name", "") if isinstance(grp, dict) else ""
            n = sum(1 for _ in leaves(grp))
            cnt[name] += n
            nets[name][gname] += n
    return cnt, nets


JS_SCH_PANEL = r'''
const counts = await eda.sch_Drc.check(true, false, true);
if (typeof document === 'undefined') return {counts, text: null};      // 命令行通道没有界面，明细看 counts
await eda.sch_Drc.check(true, true, false);
await new Promise(r => setTimeout(r, 2500));
const p = document.getElementById('panelDrcPrimaryLog');
return {counts, text: p ? (p.parentElement || p).innerText : null};'''


def parse_sch_panel(text):
    """面板文字 → [(级别, 内容)]，只取最后一次「开始设计规则检查」之后的。"""
    if not text:
        return []
    i = text.rfind("开始设计规则检查")
    body = text[i:] if i >= 0 else text
    return [(m.group(1), m.group(2).strip()) for m in re.finditer(r"\[(致命错误|错误|警告|信息)\]\s*:\s*(.+)", body)
            if "设计规则检查" not in m.group(2)]


def main():
    ap = boardcfg.common_args(argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter))
    ap.add_argument("--sch", action="store_true", help="跑原理图 DRC")
    ap.add_argument("--strict-warn", action="store_true", help="原理图警告也算不通过")
    a = ap.parse_args()
    boardcfg.setup(a)
    require_doc("sch" if a.sch else "pcb", a.doc)
    if a.sch:
        r = run(JS_SCH_PANEL, timeout=600)
        items = parse_sch_panel(r.get("text"))
        items_from_panel = bool(items)
        out = boardcfg.wpath(a, "sch_drc_last.json")
        boardcfg.write_json(out, {"counts": r.get("counts"), "items": items}, indent=1)
        cnt = collections.Counter()
        for c in (r.get("counts") or []):
            if isinstance(c, dict):       # 旧版只给 {type, count}；新版每条是一个问题，自带说明
                cnt[c.get("type")] += c.get("count", 1)
                if "count" not in c and not items_from_panel:
                    items.append((c.get("type"), json.dumps({k: v for k, v in c.items() if k != "type"}, ensure_ascii=False)[:300]))
        print("原理图 DRC 计数：%s（明细 %d 条，结果 %s）" % (dict(cnt) or "全零", len(items), out))
        for lv, msg in items:
            print("  [%s] %s" % (lv, msg))
        bad = cnt.get("fatalError", 0) + cnt.get("error", 0) + (cnt.get("warn", 0) if a.strict_warn else 0)
        sys.exit(0 if bad == 0 else 1)
    r = run("return await eda.pcb_Drc.check(true, false, true);", timeout=600)
    out = boardcfg.wpath(a, "drc_last.json")
    boardcfg.write_json(out, r, indent=1)
    cnt, nets = summarize(r)
    total = sum(cnt.values())
    print("PCB DRC：%s 条（结果 %s）" % (total if r else 0, out))
    for k, v in cnt.most_common():
        top = ", ".join("%s×%d" % (n or "-", c) for n, c in nets[k].most_common(8))
        print("  %-28s %4d   %s" % (k, v, top))
    sys.exit(0 if not r else 1)


if __name__ == "__main__":
    main()
