"""Portable tests using the retained ledgers and Python's standard library."""

import contextlib
import csv
import gzip
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import context
import report

RESULTS = Path(__file__).resolve().parent / "results"


class FamilyAudit(unittest.TestCase):
    def test_recalculate(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            target = Path(tmp)
            report.generate(RESULTS, target)
            context.generate(RESULTS, target, portable=True)
            for item in target.iterdir():
                self.assertEqual(
                    hashlib.sha256(item.read_bytes()).digest(),
                    hashlib.sha256((RESULTS / item.name).read_bytes()).digest(),
                    item.name,
                )

    def test_protocol(self):
        for version in ("v1", "v2"):
            d = json.loads(gzip.decompress((RESULTS / (version + ".json.gz")).read_bytes()))
            shared = []
            for family, keys in d["split"].items():
                rows = [d["events"][k] for k in keys]
                self.assertEqual(len(keys), len(set(keys)))
                self.assertEqual([r["time"] for r in rows], sorted(r["time"] for r in rows))
                self.assertTrue(all(r["time"] >= d["manifest"]["validation_end"] for r in rows))
                self.assertTrue(
                    all(r["pathId"].startswith(family.casefold() + "-") for r in rows if r["truth"])
                )
                shared.append(tuple(r["id"] for r in rows if not r["truth"]))
            self.assertEqual(len(set(shared)), 1)
            for c in d["cells"]:
                r = c["rule"]
                self.assertLessEqual(r["achieved_alert_count"], r["validation_event_count"] // 20)

    def test_maximal_and_masked_context(self):
        rows = {
            str(i): {"from": i, "to": i + 1, "time": i * 60, "principal": "a"} for i in range(3)
        }
        all_paths, maximal = context.candidates(rows, True)
        self.assertEqual(len(all_paths), 3)
        self.assertEqual(maximal, {("0", "1", "2")})
        rows["1"]["principal"] = "b"
        self.assertFalse(context.candidates(rows, True)[0])
        self.assertEqual(context.candidates(rows, False)[1], maximal)
        rows["1"]["time"] = 0
        self.assertNotIn(("0", "1"), context.candidates(rows, False)[0])

    def test_exact_bounded_by_alerts(self):
        with (RESULTS / "cells.csv").open(newline="") as f:
            cells = list(csv.DictReader(f))
        self.assertEqual(len(cells), 96)
        for r in cells:
            self.assertLessEqual(int(r["exact"]), int(r["allAlerted"]))
            self.assertLessEqual(int(r["adjacent"]), int(r["anyAdjacentAlerts"]))
            self.assertLessEqual(int(r["within300"]), int(r["detected"]))

    def test_anchor(self):
        data = json.loads((RESULTS / "families.json").read_bytes())
        case = next(
            c
            for f in data["fixtures"]
            for c in f["cells"]
            if (f["id"], c["family"], c["method"], c["seed"]) == ("v2", "DCOM", "tgn", 42)
        )
        ref = next(r for r in case["references"] if r["id"] == "dcom-p0005")
        self.assertEqual([e["alert"] for e in ref["edges"]], [True, False, True, True, False])
        self.assertEqual((ref["alertDelay"], ref["completionDelay"]), (0, 649))
        self.assertTrue(ref["adjacent"] and not ref["exact"])


if __name__ == "__main__":
    unittest.main()
