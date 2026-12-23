"""读取「已保存」的工程文件（不是内存里的状态）。

eda.sys_FileManager.getProjectFile() 返回 .epro2（zip），里面的 .epru 是逐行记录：
    {"type":"LINE","ticket":..,"id":".."}||{...属性...}|
每个文档以 DOCHEAD 行开头（docType = PCB / SCH_PAGE / FOOTPRINT / SYMBOL…，带 uuid 和 updateTime）。
用途：
  * 核对落盘：内存里改了但没存进文件的东西，重开工程就没了（见 references/api-gotchas.md）；
  * 统计接口拿不到的东西：泪滴（TEARDROP）、禁布区规则（REGION.prohibitType）等。
"""
import base64
import collections
import io
import json
import zipfile

from edabridge import run

JS = r'''
const f = await eda.sys_FileManager.getProjectFile();
if (!f) return null;
const buf = new Uint8Array(await f.arrayBuffer());
let s = ''; const CH = 0x8000;
for (let i = 0; i < buf.length; i += CH) s += String.fromCharCode.apply(null, buf.subarray(i, i + CH));
return [f.name, btoa(s)];
'''


def download(save_to=None, tries=3):
    """getProjectFile 偶尔失败：等几秒、重新打开当前文档再试。"""
    import time
    r, err = None, None
    for i in range(tries):
        try:
            r = run(JS, timeout=300)
            break
        except Exception as e:
            err = e
            if i == tries - 1:
                raise RuntimeError("读已保存工程文件失败 %d 次：%s（可在界面切到原理图页再切回 PCB 后重试）" % (tries, e))
            time.sleep(3 + 3 * i)
            run("const d = await eda.dmt_SelectControl.getCurrentDocumentInfo(); if (d && d.uuid) { await eda.dmt_EditorControl.openDocument(d.uuid); } return true;", timeout=60)
    if not r:
        raise RuntimeError("getProjectFile 没有返回文件")
    data = base64.b64decode(r[1])
    if save_to:
        with open(save_to, "wb") as f:
            f.write(data)
    return r[0], data


def documents(data):
    """→ {uuid: {"head": DOCHEAD属性, "records": [(type, head, body), ...]}}"""
    z = zipfile.ZipFile(io.BytesIO(data))
    name = next(n for n in z.namelist() if n.endswith(".epru"))
    docs, cur = {}, None
    for line in z.read(name).decode("utf-8").split("\n"):
        if "||" not in line:
            continue
        h, b = line.split("||", 1)
        try:
            head = json.loads(h)
            body = json.loads(b.rstrip().rstrip("|")) if b.strip().rstrip("|") else {}
        except Exception:
            continue
        if head.get("type") == "DOCHEAD":
            cur = body.get("uuid")
            docs[cur] = {"head": body, "records": []}
            continue
        if cur:
            docs[cur]["records"].append((head.get("type"), head, body))
    return docs


def pcb_doc(docs, uuid=None):
    for u, d in docs.items():
        if d["head"].get("docType") == "PCB" and (uuid is None or u == uuid):
            return u, d
    return None, None


def teardrop_report(doc, live_dump):
    """泪滴统计：TEARDROP 记录数；接了导线却没有泪滴的过孔；引用已不存在导线的悬空泪滴。"""
    tds = [b for t, h, b in doc["records"] if t == "TEARDROP"]
    refs = collections.Counter(r for b in tds for r in b.get("refs", []))
    tids = {t[0] for t in live_dump["tracks"]}
    dangling = sum(1 for b in tds if not any(r in tids for r in b.get("refs", [])))
    miss = []
    for v in live_dump["vias"]:
        vid, net, x, y = v[0], v[1], v[2], v[3]
        has_track = any(t[1] == net and ((abs(t[3] - x) < 0.8 and abs(t[4] - y) < 0.8) or (abs(t[5] - x) < 0.8 and abs(t[6] - y) < 0.8))
                        for t in live_dump["tracks"])
        if has_track and refs.get(vid, 0) == 0:
            miss.append((vid, net, round(x * 0.0254, 2), round(y * 0.0254, 2)))
    return {"teardrops": len(tds), "dangling": dangling, "vias_without_teardrop": miss}
