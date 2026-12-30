"""Regression, falsification and sensitivity checks against the saved release."""

import csv
import json
import unittest
from itertools import permutations, product
from pathlib import Path
from statistics import mean

import verify
from evidence import hashed
from ties import limits

RESULTS = Path(__file__).resolve().parent / "results"


def rows(name):
    with (RESULTS / name).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


class AtlasTests(unittest.TestCase):
    def test_release(self):
        verify.verify(RESULTS)

    def test_ties_against_exhaustive_orders(self):
        # Unequal multiplicities, conflicting representatives, a route seen in
        # both tiers and an incomplete last tier. Every legal order is enumerated.
        labels = "AABCCADDEFF"
        data = [dict(source_host=r, relay_host="X", destination_host="Y") for r in labels]
        truth = {0, 2, 3, 5, 8, 9}
        scores = [2] * 5 + [1] * 6
        expected = [[] for _ in range(6)]
        for top, tail in product(permutations(range(5)), permutations(range(5, 11))):
            seen, hits = set(), 0
            for i in (*top, *tail):
                if labels[i] not in seen:
                    seen.add(labels[i])
                    hits += i in truth
                    expected[len(seen) - 1].append(hits)
        for k, counts in enumerate(expected, 1):
            result = limits(data, range(len(labels)), scores, truth, k)
            self.assertEqual((result["minimum"], result["maximum"]), (min(counts), max(counts)))
            self.assertAlmostEqual(result["mean"], mean(counts))

    def test_corruption(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            hashed(b"changed", "0" * 64)
        atlas = json.loads((RESULTS / "atlas.json").read_bytes())
        events = atlas["captures"][0]["blocks"][0]["events"]
        event = next(e for e in events if e["step"] == 1)
        event["tx"] = "swapped"
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            verify.receipts(events)

    def test_no_future_or_receipt_effect(self):
        events = json.loads((RESULTS / "atlas.json").read_bytes())["captures"][0]["blocks"][0][
            "events"
        ]
        model = json.loads((RESULTS / "local-model.json").read_bytes())
        timing = {(int(r["equal"]), int(r["bin"])): float(r["score"]) for r in rows("timing.csv")}
        before = list(verify.propose(events[:64], model, timing))
        after = [dict(e, tx="unavailable", request="", operation="", step=-1) for e in events]
        for e in after[64:]:
            e["principal"] = "different"
        self.assertTrue(before)
        self.assertEqual(before, [r for r in verify.propose(after, model, timing) if r[0][1] < 64])

    def test_partition_and_policy(self):
        for row in rows("blocks.csv"):
            n = {key: int(value) for key, value in row.items() if value.isdigit()}
            self.assertEqual(n["same"] + n["changed"], n["hits"])
            self.assertEqual(
                n["k"], n["hits"] + n["mixedWorkflows"] + n["oneSingle"] + n["twoSingles"]
            )
            self.assertLessEqual(n["hits"], min(n["represented"], n["ceiling"]))
            self.assertLessEqual(n["represented"], n["generated"])
            if n["cap"]:
                self.assertEqual(n["routes"], n["k"])
            else:
                self.assertEqual(n["generated"], n["represented"])

    def test_tie_and_aggregate_results_agree(self):
        tables = rows("curves.csv")
        if (RESULTS / "transfer.csv").exists():
            tables += [dict(r, capture="rpc-" + r["shard"]) for r in rows("transfer.csv")]
        lookup = {
            (r["capture"], r["arm"]): int(r["hits"])
            for r in tables
            if r["cap"] == "1" and r["k"] == "5"
        }
        for r in rows("ties.csv"):
            hits = lookup.pop((r["capture"], r["arm"]))
            self.assertEqual(hits, int(r["hits"]))
            self.assertTrue(int(r["minimum"]) <= hits <= int(r["maximum"]))
        self.assertFalse(lookup)


if __name__ == "__main__":
    unittest.main()
