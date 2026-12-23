"""不连嘉立创的测试：几何、规则换算、布局、丝印、找路、审板、连接层。"""
import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "jlcbuju"
DEMO = SKILL / "examples" / "demo-board"
sys.path.insert(0, str(SKILL / "scripts"))

import boardcfg  # noqa: E402
import compare  # noqa: E402
import connect  # noqa: E402
import drc  # noqa: E402
import dump_pcb  # noqa: E402
import edabridge  # noqa: E402
import geom  # noqa: E402
import init_board  # noqa: E402
import persist_check  # noqa: E402
import place  # noqa: E402
import projfile  # noqa: E402
import quality  # noqa: E402
import setup_pcb  # noqa: E402
import silk  # noqa: E402


def read(name):
    return json.loads((DEMO / name).read_text(encoding="utf-8"))


def quiet(func, *args, **kw):
    with redirect_stdout(io.StringIO()) as out:
        result = func(*args, **kw)
    return result, out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.cfg = boardcfg.load(str(DEMO / "board.json"))
        geom.configure(self.cfg)
        geom.COPPER.clear()
        geom.COPPER.update({1, 2})

    def items(self, dump):
        path = self.work / "d.json"
        path.write_text(json.dumps(dump), encoding="utf-8")
        return geom.load_items(str(path))[0]


class TestEntry(Base):
    def test_demo_passes(self):
        out = self.work / "demo"
        run = lambda: subprocess.run([sys.executable, str(SKILL / "jlcbuju.py"), "demo", str(out)], capture_output=True)
        done = run()
        self.assertEqual(done.returncode, 0, done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace"))
        report = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        self.assertTrue(report["passed"])
        self.assertEqual(len(report["steps"]), 6)
        self.assertEqual(run().returncode, 2)          # 不覆盖已有目录


class TestGeometry(Base):
    def test_finished_board_is_clean(self):
        items = self.items(read("dump_final.json"))
        self.assertEqual(geom.drc(items), [])
        self.assertEqual(geom.connectivity(items), {})

    def test_short_open_and_edge(self):
        d = read("dump_final.json")
        d["tracks"].append(["x", "SWIO", 1, 0, 500, 1900, 500, 8, False])
        kinds = {geom.describe(v[4]).split("[")[0] for v in geom.drc(self.items(d))}
        self.assertIn("板边", kinds)
        self.assertIn("track", kinds)
        d = read("dump_final.json")
        d["tracks"] = [t for t in d["tracks"] if t[1] != "PC5"]
        self.assertEqual(list(geom.connectivity(self.items(d))), ["PC5"])

    def test_keepout_blocks_tracks(self):
        self.cfg["keepouts"] = [{"layer": 1, "rect": [34, 10, 40, 24], "rules": [5]}]
        self.assertTrue(any(v[4] == "keepout" for v in geom.drc(self.items(read("dump_final.json")))))

    def test_free_pads_are_seen(self):
        d = read("dump_final.json")
        d["free_pads"] = [["", 1400, 700, "GND", ["RECT", 60, 60], 0, 1, None, "p1"]]
        self.assertTrue(any("独立焊盘" in geom.describe(v[3]) + geom.describe(v[4]) for v in geom.drc(self.items(d))))

    def test_two_grounds(self):
        self.cfg["pours"] = [{"net": "GND", "layer": 1, "name": "a"}, {"net": "ISO_GND", "layer": 1, "name": "b"}, {"net": "3V3", "layer": 2, "name": "c"}]
        self.assertEqual(boardcfg.ground_nets(self.cfg), ["GND", "ISO_GND"])
        self.cfg["pours"] = []
        self.assertEqual(boardcfg.ground_nets(self.cfg), ["GND"])

    def test_origin_elsewhere(self):
        self.cfg["board"].update(width=80, height=60, radius=0, origin=[0, -60])
        self.assertEqual(boardcfg.bounds(self.cfg), (0, -60, 80, 0))
        self.assertTrue(boardcfg.board_poly(self.cfg).contains(geom.Point(40, -30)))
        self.assertFalse(boardcfg.board_poly(self.cfg).contains(geom.Point(40, 30)))

    def test_corners(self):
        seg = lambda *p: ("N", 1, p[:2], p[2:], 0.2)
        acute, right = quality.corners([seg(0, 0, 5, 0), seg(5, 0, 5, 5)])
        self.assertEqual((len(acute), len(right)), (0, 1))
        acute, right = quality.corners([seg(0, 0, 5, 0), seg(5, 0, 2, 3)])
        self.assertEqual((len(acute), len(right)), (1, 0))
        self.assertEqual(quality.corners([seg(0, 0, 5, 0), seg(5, 0, 8, 3)]), ([], []))
        self.assertEqual(len(quality.non45([seg(0, 0, 5, 1), seg(0, 0, 5, 5)])), 1)

    def test_pad_unit_fix(self):
        d = {"comps": [{"pads": [["1", 0, 0, "A", ["ELLIPSE", 1.524, 60], 0, 12, None], ["2", 0, 0, "A", ["RECT", 8, 60], 0, 1, None]]}], "free_pads": []}
        shapes = [p[4] for p in dump_pcb.fix_pads(d)["comps"][0]["pads"]]
        self.assertAlmostEqual(shapes[0][1], 60, places=3)
        self.assertEqual(shapes[1], ["RECT", 8, 60])


class TestPlaceAndRoute(Base):
    def placed(self):
        return place.transform(read("dump_start.json"), read("place_pos.json"))

    def test_place_check(self):
        self.assertTrue(place.check(read("dump_start.json"), self.cfg))
        self.assertEqual(place.check(self.placed(), self.cfg), [])

    def test_transform_matches_real_board(self):
        a = {c["d"]: c for c in self.placed()["comps"]}
        for c in read("dump_final.json")["comps"]:
            for p, q in zip(a[c["d"]]["pads"], c["pads"]):
                self.assertAlmostEqual(p[1], q[1], delta=0.2)
                self.assertAlmostEqual(p[2], q[2], delta=0.2)

    def test_suggest_decaps_faces_pin(self):
        d = self.placed()
        for cap, (x, y, r) in place.suggest_decaps(d, self.cfg).items():
            self.assertIn(cap, ("C1", "C2", "C3"))
            self.assertIn(r, (0, 90, 180, 270))

    def test_maze_finds_clean_path(self):
        from hplib import HP
        from maze import route
        (self.work / "pcb_dump.json").write_text(json.dumps(self.placed()), encoding="utf-8")
        (self.work / "board.json").write_text((DEMO / "board.json").read_text(encoding="utf-8"), encoding="utf-8")
        h, _ = quiet(HP, work=str(self.work))
        found, _ = quiet(route, h, "LED", h.P("U2", 20), h.P("R4", 1), start_dir=(1, 0), stub=0.9)
        self.assertIsNotNone(found)
        bad, _ = quiet(h.check, "t")
        self.assertEqual(bad, [])
        self.assertEqual(quality.corners([(l[0], l[1], tuple(l[2:4]), tuple(l[4:6]), l[6]) for l in h.lines]), ([], []))


class TestSilk(Base):
    def rows(self, pads, **hl):
        comp = {"pads": [[str(n), x / 0.0254, y / 0.0254, net, ["ELLIPSE", 60, 60], 0, 12, None] for n, x, y, net in pads]}
        return [(r[0], r[3]) for r in silk.header_rows(self.cfg, comp, hl)]

    def test_any_numbering(self):
        odd_even = [(1, 0, 5.08, "A"), (2, 2.54, 5.08, "B"), (3, 0, 2.54, "C"), (4, 2.54, 2.54, "D"), (5, 0, 0, "E"), (6, 2.54, 0, "F")]
        by_column = [(1, 0, 5.08, "A"), (2, 0, 2.54, "C"), (3, 0, 0, "E"), (4, 2.54, 5.08, "B"), (5, 2.54, 2.54, "D"), (6, 2.54, 0, "F")]
        want = [("A B", 0), ("C D", 0), ("E F", 0)]
        self.assertEqual(self.rows(odd_even), want)
        self.assertEqual(self.rows(by_column), want)

    def test_single_row_and_rename(self):
        pads = [(1, 0, 0, "+3V3"), (2, 2.54, 0, "SWIO"), (3, 5.08, 0, "GND")]
        self.assertEqual(self.rows(pads, side="bottom", rename={"+3V3": "3V3"}), [("3V3", 90), ("SWIO", 90), ("GND", 90)])

    def test_plan_has_no_conflict(self):
        path = self.work / "d.json"
        path.write_text(json.dumps(read("dump_final.json")), encoding="utf-8")
        plan = silk.plan(self.cfg, str(path), allow_kill=False)
        self.assertEqual(plan["fail"], [])
        self.assertEqual(len(plan["designators"]), 15)


def rule_config(unit):
    k = 0.0254 if unit == "mm" else 1
    return {"name": "t", "config": {
        "Spacing": {"Safe Spacing": {"safe": {"unit": unit, "isSetDefault": True, "tables": {"1": {"content": [[4 * k]]}}}}},
        "Physics": {"Track": {"base": {"unit": unit, "isSetDefault": True, "editName": "base", "form": {"data": {"1": {"minValue": 5 * k, "defaultValue": 10 * k}}}}},
                    "Via Size": {"viaSize": {"unit": unit, "form": {"viaOuterdiameterMin": 20 * k, "viaInnerdiameterMin": 10 * k, "viaOuterdiameterDefault": 20 * k, "viaInnerdiameterDefault": 10 * k}}}}}}


class TestRules(Base):
    def test_units_round_trip(self):
        for unit in ("mm", "mil"):
            with self.subTest(unit=unit):
                with mock.patch.object(init_board, "run", return_value=rule_config(unit)):
                    r = init_board.read_rules()
                self.assertEqual((r["track_clearance_mil"], r["track_min_mil"], r["track_default_mil"], r["via"]["outer_min_mil"]), (4, 5, 10, 20))
                sent = []

                def fake(code, timeout=0):
                    if "getCurrentRuleConfiguration" in code:
                        return rule_config(unit)
                    if "overwriteCurrentRuleConfiguration" in code:
                        sent.append(json.loads(code[code.index("= ") + 2:code.index("; return")]))
                        return True
                    return []
                with mock.patch.object(setup_pcb, "run", side_effect=fake):
                    quiet(setup_pcb.rules, self.cfg, str(self.work), True)
                k = 0.0254 if unit == "mm" else 1
                track = sent[0]["Physics"]["Track"]
                self.assertAlmostEqual(track["base"]["form"]["data"]["1"]["minValue"], 8 * k, places=5)
                self.assertAlmostEqual(track["PWR"]["form"]["data"]["1"]["defaultValue"], 20 * k, places=5)
                self.assertAlmostEqual(sent[0]["Spacing"]["Safe Spacing"]["safe"]["tables"]["1"]["content"][0][0], 6 * k, places=5)

    def test_draft_guesses(self):
        cfg, info = init_board.guess(read("dump_final.json"), {"width": 50, "height": 36, "radius": 2, "outline_width": 0.254},
                                     {"track_clearance_mil": 6, "via": {"outer_min_mil": 24, "inner_min_mil": 12}}, [])
        self.assertEqual(cfg["power_nets"], ["3V3", "GND", "VBUS"])
        self.assertEqual({(x["cap"], x["ref"]) for x in cfg["decaps"]}, {("C1", "U1"), ("C2", "U1"), ("C3", "U2")})
        self.assertEqual(info["器件"], 19)


class TestReports(Base):
    def test_drc_summary(self):
        self.assertEqual(sum(drc.summarize([])[0].values()), 0)
        nested = [{"name": "Connection Error", "list": [{"name": "GND", "list": [{"objs": ["a"]}, {"objs": ["b"]}]}]}]
        count, nets = drc.summarize(nested)
        self.assertEqual((count["Connection Error"], nets["Connection Error"]["GND"]), (2, 2))

    def test_teardrop_report(self):
        live = {"tracks": [["t1", "A", 1, 0, 0, 100, 0, 8, False]], "vias": [["v1", "A", 100, 0, 12, 24], ["v2", "A", 0, 0, 12, 24]]}
        r = projfile.teardrop_report({"records": [("TEARDROP", {}, {"refs": ["t1", "v1"]}), ("TEARDROP", {}, {"refs": ["gone"]})]}, live)
        self.assertEqual((r["teardrops"], r["dangling"], [v[0] for v in r["vias_without_teardrop"]]), (2, 1, ["v2"]))

    def test_reopen_ignores_rounding_only(self):
        c = lambda **k: {"id": "1", "d": "C2", "x": 980.31496063, "y": 383.85826772, "r": 270, "lock": True, "layer": 1, **k}
        self.assertEqual(persist_check.comp_changes([c()], [c(x=980.315, y=383.8583, r=-90.00000000000001)]), [])
        changed = persist_check.comp_changes([c()], [c(x=990, lock=False)])[0]
        self.assertIn("位置", changed)
        self.assertIn("锁定", changed)
        self.assertEqual(len(persist_check.comp_changes([c()], [])), 1)

    def test_compare(self):
        a = {"J5.A8": None, "J5.B5": "CC2", "U9.3": "SENSE"}
        self.assertEqual(compare.audit(a, a), [])
        self.assertEqual([r["issue"] for r in compare.audit(a, {"J5.A8": "CC2", "J5.B5": "CC2", "X1.1": "GND"})], ["wrong_net", "missing", "extra"])
        with self.assertRaises(ValueError):
            compare.unique([("A.1", None), ("A.1", "GND")])


class TestBridge(Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(edabridge.configure, self.temp.name + "/none")

    def connect(self, **conn):
        (self.work / "connection.json").write_text(json.dumps(conn), encoding="utf-8")
        edabridge.configure(self.work)

    def test_cli_reply_with_notice_lines(self):
        done = mock.Mock(stdout="notice\n{\"ok\":true,\"value\":[1]}\nwarning: png\n".encode(), stderr=b"")
        with mock.patch.object(edabridge, "find_cli", return_value="x"), mock.patch.object(edabridge.subprocess, "run", return_value=done):
            self.assertEqual(edabridge.cli("session", "list"), [1])
        done.stdout = b'{"ok":false,"error":{"code":"E1","message":"no"}}'
        with mock.patch.object(edabridge, "find_cli", return_value="x"), mock.patch.object(edabridge.subprocess, "run", return_value=done):
            with self.assertRaisesRegex(RuntimeError, "E1: no"):
                edabridge.cli("session", "list")

    def test_project_lock(self):
        self.connect(channel="cli", session="s", project={"uuid": "good", "name": "目标板"})
        with mock.patch.object(edabridge, "_raw", return_value={"uuid": "other", "name": "别的板"}):
            with self.assertRaisesRegex(SystemExit, "别的板.*目标板"):
                edabridge.run("return 1")
        with mock.patch.object(edabridge, "_raw", return_value={"uuid": "good", "name": "目标板"}) as raw:
            edabridge.run("return 1")
            edabridge.run("return 2")
        self.assertEqual(raw.call_count, 3)            # 只核对一次

    def pick(self, windows, **want):
        args = mock.Mock(session=None, window=None, work=str(self.work), **{"name": None, **want})
        args.name = want.get("name")
        with mock.patch.object(connect, "windows", return_value=windows):
            quiet(connect.use, args)
        return json.loads((self.work / "connection.json").read_text(encoding="utf-8"))

    def test_choose_window(self):
        w = lambda uuid, name, **k: {"title": "", "project": {"uuid": uuid, "name": name}, **k}
        a = w("1", "电源板", channel="cli", session="s1")
        b = w("2", "电源板 V2", channel="cli", session="s2")
        web = w("1", "电源板", channel="bridge", url="http://127.0.0.1:49620", windowId="w1")
        idle = {"title": "开始页", "project": None, "channel": "cli", "session": "s0"}
        self.assertEqual(self.pick([idle, a])["session"], "s1")
        self.assertEqual(self.pick([a, b], name="电源板")["session"], "s1")      # 完全同名优先
        self.assertEqual(self.pick([web, a])["channel"], "cli")                  # 同一工程优先命令行
        for ws in ([a, b], [idle], []):
            with self.assertRaises(SystemExit):
                self.pick(ws)


if __name__ == "__main__":
    unittest.main()
