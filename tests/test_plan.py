import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "jlcbuju" / "examples"
sys.path.insert(0, str(ROOT))
from jlcbuju.scripts.plan import plan

ROUTER_READY = all(importlib.util.find_spec(name) for name in ("numpy", "skimage"))


def load(name):
    return json.loads((EXAMPLES / (name + ".json")).read_text(encoding="utf-8-sig"))


class TestPlan(unittest.TestCase):
    def setUp(self):
        self.d = load("demo")

    def test_route(self):
        p = plan(self.d)
        self.assertEqual(p["unrouted"], [])
        self.assertEqual(p["unassigned"], ["U1.4"])
        used = {}
        for net, paths in p["routes"].items():
            tree = {p["pads"][self.d["nets"][net][0]]}
            for line in paths:
                self.assertIn(line[0], tree)
                for x,y in line:
                    self.assertEqual(used.setdefault((x,y),net),net)
                    self.assertFalse(15<=x<=20 and 2<=y<=5)
                for (x,y),(a,b) in zip(line,line[1:]):
                    self.assertEqual(abs(a-x)+abs(b-y),1)
                tree.update(line)
            self.assertTrue(all(p["pads"][k] in tree for k in self.d["nets"][net]))

    def test_layout(self):
        self.d["parts"][2]["near"] = [4,12]
        p = plan(self.d,True)
        self.assertNotEqual(p["centers"]["U1"], (4,12))
        self.assertEqual(p["centers"]["J1"], (4,12))
        self.assertIsNone(p["unrouted"])

    def test_wall(self):
        self.d["keepouts"].append([25,0,26,24])
        self.assertIn("J2.1",plan(self.d)["unrouted"])

    def test_collision(self):
        self.d["parts"][1]["at"] = [4,12]
        with self.assertRaises(ValueError):
            plan(self.d)

    def test_bad_net(self):
        for name in ["U1.99","J2.2"]:
            self.d["nets"]["IN"][1] = name
            with self.assertRaises(ValueError):
                plan(self.d)

    def test_distance(self):
        self.d["limits"][0][2] = 0
        with self.assertRaises(ValueError):
            plan(self.d)

    def test_compare(self):
        from jlcbuju.scripts.compare import audit, unique
        a,b = load("reference"), load("fault")
        self.assertEqual(audit(a,a),[])
        self.assertEqual(len(audit(a,b)),4)
        self.assertEqual([r["issue"] for r in audit({"A.1":None},{"B.1":None})],["missing","extra"])
        with self.assertRaises(ValueError):
            unique([("A.1",None),("A.1","GND")])


class TestCases(unittest.TestCase):
    def test_locked_parts_stay(self):
        centers = plan(load("case-locked"), True)["centers"]
        self.assertEqual(centers["J1"], (4,12))
        self.assertEqual(centers["J2"], (32,12))
        self.assertNotEqual(centers["U1"], (4,12))
        self.assertNotEqual(centers["C1"], (32,12))

    def test_blocked_board_reports_pins(self):
        self.assertEqual(sorted(plan(load("case-blocked"))["unrouted"]), ["J2.1","J2.2"])

    def test_typec_board_routes(self):
        data = load("case-typec-ldo")
        p = plan(data)
        self.assertEqual(len(p["centers"]), 9)
        self.assertEqual(p["unrouted"], [])
        self.assertEqual(p["unassigned"], [])
        owner = {}
        for net, paths in p["routes"].items():
            for line in paths:
                for cell in line:
                    self.assertEqual(owner.setdefault(tuple(cell), net), net)
                    self.assertFalse(18 <= cell[0] <= 24 and 21 <= cell[1] <= 25)
        for a, b, limit in data["limits"]:
            (x,y),(u,v) = p["pads"][a], p["pads"][b]
            self.assertLessEqual(((x-u)**2+(y-v)**2)**.5, limit)

    def test_entry_demo(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "out"
            done = subprocess.run([sys.executable, str(ROOT/"jlcbuju"/"jlcbuju.py"), "demo", str(out)],
                                  capture_output=True)
            self.assertEqual(done.returncode, 0, done.stderr.decode(errors="replace"))
            report = json.loads((out/"summary.json").read_text(encoding="utf8"))
            self.assertTrue(report["passed"])
            self.assertEqual(report["eda_drc"], "unverified")
            wanted = "passed" if ROUTER_READY else "skipped"
            self.assertEqual(report["cases"]["router-mil"]["status"], wanted)
            self.assertTrue(all(c["status"] == "passed" for k,c in report["cases"].items() if k != "router-mil"))
            again = subprocess.run([sys.executable, str(ROOT/"jlcbuju"/"jlcbuju.py"), "demo", str(out)],
                                   capture_output=True)
            self.assertEqual(again.returncode, 2)


@unittest.skipUnless(ROUTER_READY, "numpy and scikit-image are optional")
class TestLivePlanner(unittest.TestCase):
    def setUp(self):
        self.board=dict(parts=[
            dict(ref="U1",xy=[50,50],box=[40,40,60,60],locked=True,pads=[["SIG",50,50,12,12,1]]),
            dict(ref="J1",xy=[250,50],box=[240,40,260,60],locked=False,pads=[["SIG",250,50,12,12,1]])],regions=[])
        self.rules=dict(size=[300,120],edge=5,gap=5,clearance=6,trace=8,grid=2,via=24,hole=12,pourNets=[])

    def test_placement(self):
        from jlcbuju.scripts.layout import place
        self.board["parts"][1]["box"]=[40,40,60,60]
        self.assertEqual(place(self.board,self.rules)[0][0],"J1")
        self.board["parts"][1]["locked"]=True
        with self.assertRaises(ValueError):
            place(self.board,self.rules)

    def test_copper(self):
        from jlcbuju.scripts.layout import route
        self.assertEqual(route(self.board,self.rules)["lines"],[["SIG",1,50,50,250,50,8]])
        # Top-only keepout: 2-layer router automatically jumps to bottom layer with 2 vias
        self.rules["keepouts"]=[[1,140,0,160,120]]
        r=route(self.board,self.rules)
        self.assertEqual(r["failed"],[])
        self.assertEqual(len(r["vias"]),2)
        self.assertTrue(any(line[1]==2 for line in r["lines"]))
        # Respect topOnly constraint
        r_top=route(self.board,{**self.rules,"topOnly":["SIG"]})
        self.assertTrue(r_top["failed"])
        self.assertEqual(r_top["vias"],[])
        # Both-layer keepout blocks routing completely
        self.rules["keepouts"][0][0]=12
        self.assertTrue(route(self.board,self.rules)["failed"])

    def test_return_via(self):
        from jlcbuju.scripts.layout import route
        self.rules.update(pourNets=["SIG"],stitch=50)
        r=route(self.board,self.rules)
        self.assertEqual(len(r["vias"]),2)

    def test_synthetic_snapshot(self):
        from jlcbuju.scripts.layout import place, route
        board, rules = load("board-mil"), load("rules")
        self.assertEqual(place(board, rules), [])
        r = route(board, rules)
        self.assertEqual(r["failed"], [])
        self.assertEqual(len(r["vias"]), 5)
        self.assertTrue(all(line[6] == 20 for line in r["lines"] if line[0] in ("VIN","VOUT")))


class TestSetupHelpers(unittest.TestCase):
    def test_cli_reply_and_session_match(self):
        from jlcbuju.scripts import setup
        self.assertEqual(setup.reply('notice\n{"ok": true, "value": []}\nwarning\n'), {"ok": True, "value": []})
        with tempfile.TemporaryDirectory() as temp:
            project = (Path(temp) / "JLCBUJU-TEST-a.eprj3").resolve()
            rows = [{"path": str(project), "sessionId": "s1"}, {"path": str(project.with_name("other.eprj3"))}, {}]
            self.assertEqual(setup.sessions_for(rows, project), rows[:1])
            self.assertEqual(setup.sessions_for({"sessions": rows}, project), rows[:1])
            self.assertEqual(setup.sessions_for(None, project), [])

    @unittest.skipUnless(ROUTER_READY, "numpy and scikit-image are optional")
    def test_layout_usage_and_errors(self):
        script = str(ROOT / "jlcbuju" / "scripts" / "layout.py")
        bad = subprocess.run([sys.executable, script, "route"], capture_output=True)
        self.assertEqual(bad.returncode, 1)
        self.assertIn(b"usage", bad.stderr)


    def test_audit_engine(self):
        from jlcbuju.scripts.audit import audit_board, format_markdown
        rep = audit_board(load("audit-demo"))
        self.assertTrue(rep["issues"]["duplicate_vias"])
        self.assertTrue(rep["issues"]["out_of_board_vias"])
        self.assertTrue(rep["issues"]["bad_angles"])
        self.assertTrue(rep["issues"]["dangling_tracks"])
        self.assertTrue(rep["issues"]["wide_track_on_pad"])
        self.assertTrue(rep["issues"]["drc_summary"])
        md = format_markdown(rep)
        self.assertIn("PCB 自动审板报告", md)
        self.assertIn("过孔重合", md)


if __name__ == "__main__":
    unittest.main()
