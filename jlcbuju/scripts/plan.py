"""Integer millimetre teaching model. Never connects to an editor."""
import argparse
import json
import re
from collections import deque
from math import dist
from pathlib import Path


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def pair(v):
    return isinstance(v, list) and len(v) == 2 and all(type(n) is int for n in v)


def plan(data, layout=False):
    check(pair(data["board"]), "board")
    w, h = data["board"]
    g = data["gap"]
    check(2 <= w <= 300 and 2 <= h <= 300 and type(g) is int and g >= 1, "board/gap")
    boxes = []
    for box in data.get("keepouts", []):
        a,b,c,d = box
        check(pair([a,b]) and pair([c,d]) and 0 <= a < c <= w and 0 <= b < d <= h, "keepout")
        boxes.append(box)
    parts, offsets, owners = {}, {}, {}
    for p in data["parts"]:
        r = p["ref"]
        check(re.fullmatch("[A-Za-z][A-Za-z0-9_]*", r) and r not in parts, r)
        check(pair(p["size"]) and all(i > 0 for i in p["size"]), r)
        check(pair(p.get("at", p.get("near"))) and p["pins"], r)
        parts[r] = p
        for k, v in p["pins"].items():
            check(re.fullmatch("[A-Za-z0-9_]+", k) and pair(v) and
                  all(2*abs(i) <= j for i,j in zip(v,p["size"])), r+"."+k)
            offsets[r+"."+k] = v
    check(parts, "empty parts")
    for net, ids in data["nets"].items():
        check(net.strip() and isinstance(ids,list) and len(ids)>=2, net)
        for pin in ids:
            check(pin in offsets and pin not in owners, pin)
            owners[pin] = net
    limits = data.get("limits", [])
    for a,b,m in limits:
        check(a in offsets and b in offsets and type(m) in (float,int) and 0 <= m <= 600, "limits")
    pos, pins, shapes = {}, {}, {}
    for r,p in sorted(parts.items(), key=lambda item: "at" not in item[1]):
        u,v = [i/2 for i in p["size"]]
        choices = [p["at"]] if "at" in p else sorted(
            ((x,y) for x in range(w+1) for y in range(h+1)), key=lambda xy: dist(xy,p["near"]))
        for x,y in choices:
            box = [x-u,y-v,x+u,y+v]
            if min(x-u,y-v,w-x-u,h-y-v) < g:
                continue
            if any(max(a-x-u,x-u-c,b-y-v,y-v-d)<g for a,b,c,d in boxes):
                continue
            trial = {r+"."+k:(x+i,y+j) for k,(i,j) in p["pins"].items()}
            check(len(set(trial.values())) == len(trial), "duplicate pad "+r)
            tmp = {**pins, **trial}
            if any(a in tmp and b in tmp and dist(tmp[a],tmp[b])>m for a,b,m in limits):
                continue
            pos[r], shapes[r], pins = (x,y), box, tmp
            boxes.append(box)
            break
        else:
            raise ValueError("no placement: "+r)
    routes, pending = {}, []
    if not layout:
        blocked = {(x,y) for x in range(g,w-g+1) for y in range(g,h-g+1)
                   if any(a<=x<=c and b<=y<=d for a,b,c,d in data.get("keepouts",[]))}
        occupied = {xy:owners.get(k) for k,xy in pins.items()}
        for net,ids in data["nets"].items():
            tree = {pins[ids[0]]}
            routes[net] = []
            for pin in ids[1:]:
                start = pins[pin]
                queue, prev = deque([start]), {start:None}
                while queue:
                    q = x,y = queue.popleft()
                    if q in tree:
                        line = []
                        while q is not None:
                            line.append(q)
                            occupied[q] = net
                            q = prev[q]
                        routes[net].append(line)
                        tree.update(line)
                        break
                    for t in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                        if (g<=t[0]<=w-g and g<=t[1]<=h-g and t not in prev and
                                t not in blocked and occupied.get(t,net)==net):
                            prev[t] = (x,y)
                            queue.append(t)
                else:
                    pending.append(pin)
    return dict(board=[w,h], centers=pos, boxes=shapes, pads=pins, routes=routes,
                mode="layout" if layout else "grid", unrouted=None if layout else pending,
                unassigned=sorted(set(pins)-set(owners)), eda_drc="unverified")


def svg(data, out):
    w,h = out["board"]
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="900">',
         '<rect width="100%" height="100%" fill="#073937"/>']
    def rect(box,color):
        a,b,c,d = box
        s.append(f'<rect x="{a}" y="{h-d}" width="{c-a}" height="{d-b}" fill="{color}"/>')
    for box in data.get("keepouts",[]):
        rect(box,"#a43a47")
    for r,box in out["boxes"].items():
        rect(box,"#306464")
        x,y = out["centers"][r]
        s.append(f'<text x="{x}" y="{h-y+.35}" text-anchor="middle" font-size="1" fill="white">{r}</text>')
    for i,paths in enumerate(out["routes"].values()):
        for path in paths:
            coords = " ".join(f"{x},{h-y}" for x,y in path)
            s.append(f'<polyline points="{coords}" stroke="hsl({i*83%360},85%,65%)" stroke-width=".22" fill="none"/>')
    for x,y in out["pads"].values():
        s.append(f'<circle cx="{x}" cy="{h-y}" r=".32" fill="#ffd782"/>')
    return "\n".join(s+["</svg>"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--layout",action="store_true")
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"))
        result = plan(data,args.layout)
        args.output.mkdir(parents=True,exist_ok=False)
        (args.output/"plan.json").write_text(json.dumps(result,indent=2),encoding="utf8")
        (args.output/"board.svg").write_text(svg(data,result),encoding="utf8")
    except (ValueError,KeyError,TypeError,AttributeError,OSError) as e:
        parser.error(str(e))
    if result["unrouted"]:
        raise SystemExit(2)
