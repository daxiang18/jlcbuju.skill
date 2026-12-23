"""比对两份引脚表，找缺脚、多脚、接错网。不连 EDA。

用法：python compare.py 参考.json 实际.json
每份是一个 JSON 对象：键是「位号.脚号」，值是网络名，明确不连接写 null。例如 {"U2.4": "NRST", "J5.A8": null}
两份表要来自不同来源（例如一份照手册或题面填、一份从 PCB 导出），同一次导出的两份比不出问题。
退出码：0 = 一致，2 = 有差异，1 = 输入有误。
"""
import json
import sys
from pathlib import Path

KIND = {"missing": "实际缺这只脚", "extra": "实际多出这只脚", "wrong_net": "接错网"}


def unique(items):
    result = {}
    for pin, value in items:
        if pin in result:
            raise ValueError("引脚重复：" + pin)
        result[pin] = value
    return result


def audit(expected, actual):
    for table in (expected, actual):
        if not isinstance(table, dict) or not table:
            raise ValueError("引脚表是空的，或者不是 JSON 对象")
        for pin, net in table.items():
            if len(pin.split(".")) != 2 or not all(s.strip() for s in pin.split(".")):
                raise ValueError("引脚要写成「位号.脚号」：" + pin)
            if net is not None and not (isinstance(net, str) and net.strip()):
                raise ValueError("网络名不对：" + pin)
    changes = []
    for pin in sorted(expected.keys() | actual.keys()):
        if pin not in expected:
            issue = "extra"
        elif pin not in actual:
            issue = "missing"
        elif expected[pin] != actual[pin]:
            issue = "wrong_net"
        else:
            continue
        changes.append(dict(pin=pin, issue=issue, expected=expected.get(pin), actual=actual.get(pin)))
    return changes


def main():
    from edabridge import fix_console
    fix_console()
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    try:
        rows = audit(*(json.loads(Path(p).read_text(encoding="utf-8-sig"), object_pairs_hook=unique) for p in sys.argv[1:]))
    except (ValueError, OSError) as error:
        print("输入有误：%s" % error, file=sys.stderr)
        return 1
    for r in rows:
        print("%-10s %s　应为 %s，实为 %s" % (r["pin"], KIND[r["issue"]], r["expected"] or "不连接", r["actual"] or "不连接"))
    print("差异 %d 处" % len(rows) if rows else "两份一致")
    return 2 if rows else 0


if __name__ == "__main__":
    sys.exit(main())
