"""Compare two complete pin-to-net maps. Null is an explicit no-connect."""
import json
import sys
from pathlib import Path


def unique(items):
    result = {}
    for pin, value in items:
        if pin in result:
            raise ValueError("duplicate key: " + pin)
        result[pin] = value
    return result


def audit(expected, actual):
    for table in (expected, actual):
        if not isinstance(table, dict) or not table:
            raise ValueError("expected nonempty pin map")
        for pin, net in table.items():
            if len(pin.split(".")) != 2 or not all(s.strip() for s in pin.split(".")):
                raise ValueError(pin)
            if net is not None and not (isinstance(net, str) and net.strip()):
                raise ValueError(pin)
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


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: compare.py reference.json board.json")
    try:
        differences = audit(*(json.loads(Path(p).read_text(encoding="utf-8-sig"),
                                         object_pairs_hook=unique) for p in sys.argv[1:]))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    print(json.dumps(differences, indent=2))
    sys.exit(2 if differences else 0)
