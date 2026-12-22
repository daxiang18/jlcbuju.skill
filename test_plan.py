import json
from pathlib import Path
import unittest
from jlcbuju.scripts.plan import plan


class TestPlan(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(Path("jlcbuju/examples/demo.json").read_text(encoding="utf-8-sig"))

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
        a,b = [json.loads(Path("jlcbuju/examples/"+n+".json").read_text()) for n in ("reference","fault")]
        self.assertEqual(audit(a,a),[])
        self.assertEqual(len(audit(a,b)),4)
        self.assertEqual([r["issue"] for r in audit({"A.1":None},{"B.1":None})],["missing","extra"])
        with self.assertRaises(ValueError):
            unique([("A.1",None),("A.1","GND")])
