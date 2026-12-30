"""Standard-library regression and falsification tests, without raw telemetry."""

import json
import os
import sys
import unittest
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from research.atlas_stream import verify as v


class StreamTests(unittest.TestCase):
    def test_positive_ties_across_windows(self):
        # A has a positive and an unmatched row tied at .9. B adds two positives,
        # one tied at .9 and one behind an unmatched row at .8.
        tags = {"1": (1, 1), "2": (2, 2), "3": (2, 3)}
        scores = {(42, "sampled"): {"1": 0.9, "2": 0.9, "3": 0.7}}
        counts = {
            (42, "sampled", 1): {"1": (0, 2), "2": (0, 2), "3": (2, 0)},
            (42, "sampled", 2): {"1": (0, 1), "2": (0, 1), "3": (2, 1)},
        }
        queues = {
            (42, "sampled", 1): dict(rows=2, tags=1, hits=1, alerts=2),
            (42, "sampled", 2): dict(rows=3, tags=2, hits=1, alerts=2),
        }
        results, ranks = v.metrics(42, "sampled", [1, 2], tags, queues, scores, counts)
        self.assertEqual(ranks, {"1": (1, 3), "2": (1, 3), "3": (5, 5)})
        self.assertAlmostEqual(results["ap"], (2 * 2 / 3 + 3 / 5) / 3)
        alone, _ = v.metrics(42, "sampled", [2], tags, queues, scores, counts)
        self.assertAlmostEqual(alone["ap"], (1 + 2 / 3) / 2)

    def test_rebuild_all(self):
        result = v.verify()
        self.assertEqual(len(result["tags"]), 450)
        self.assertEqual(len(result["deletions"]), 72)
        for q in result["pooled"]:
            tags = [t for t in result["tags"] if t["seed"] == q["seed"] and t["arm"] == q["arm"]]
            self.assertEqual(sum(t["hit"] for t in tags), q["hits"])
            self.assertAlmostEqual(
                q["ap"],
                sum(
                    sum(other["score"] >= t["score"] for other in tags) / t["last_rank"]
                    for t in tags
                )
                / len(tags),
            )
        for row in result["deletions"]:
            expected = 50 - sum(v.PREFIX[a][3] for a in row["omit"])
            self.assertEqual(row["tags"], expected)

    def test_invalid_counts_and_manifest(self):
        with TemporaryDirectory(dir=v.HERE) as temp:
            folder = Path(temp)
            for filename in (*v.FILES, "receipt.json"):
                copyfile(v.HERE / filename, folder / filename)
            path = folder / "counts.csv"
            lines = path.read_text().splitlines()
            lines[1] = lines[1].rsplit(",", 1)[0] + ",-1"
            path.write_text("\n".join(lines))
            with self.assertRaisesRegex(ValueError, "Changed evidence"):
                v.verify(folder)
            manifest = folder / "receipt.json"
            changed = json.loads(manifest.read_bytes())
            changed["counts.csv"] = v.digest(path)
            manifest.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "Rank bounds"):
                v.verify(folder)

    def test_context_and_paired_changes(self):
        result = v.verify()
        _, bounds = v.read_queues(v.HERE)
        tags, context = v.read_context(v.HERE, bounds)
        for side, n in (("source", 39), ("destination", 50)):
            changed = sum(
                context[uid, "sampled"][side] != context[uid, "full"][side] for uid in tags
            )
            self.assertEqual(changed, n)
        expected = {
            42: (37, 48, 20, 3, 15),
            43: (38, 47, 25, 1, 16),
            44: (40, 49, 20, 3, 15),
        }
        for seed, counts in expected.items():
            before, after, full = [
                {r["id"]: r for r in result["tags"] if r["seed"] == seed and r["arm"] == arm}
                for arm in v.ARMS
            ]
            for uid in tags:
                self.assertNotEqual(before[uid]["score"], after[uid]["score"])
                self.assertEqual(after[uid]["score"], full[uid]["score"])
                self.assertLessEqual(after[uid]["last_rank"], full[uid]["last_rank"])
            lost = [i for i in tags if before[i]["hit"] and not after[i]["hit"]]
            self.assertEqual(
                (
                    sum(before[i]["score"] > after[i]["score"] for i in tags),
                    sum(before[i]["last_rank"] < after[i]["last_rank"] for i in tags),
                    len(lost),
                    sum(after[i]["hit"] and not before[i]["hit"] for i in tags),
                    sum(not context[i, "sampled"]["destination"] for i in lost),
                ),
                counts,
            )

    def test_sensitivity(self):
        result = v.verify()
        for table, key in (("shifts", "start"), ("deletions", "omit")):
            cases = {}
            for q in result[table]:
                cases.setdefault((q["seed"], str(q[key])), {})[q["arm"]] = q["ap"]
            self.assertEqual(len(cases), 21 if table == "shifts" else 24)
            for ap in cases.values():
                self.assertGreater(ap["sampled"], ap["history"])
                self.assertGreater(ap["history"], ap["full"])

    @unittest.skipUnless(os.environ.get("ATLAS_STREAM_REPEAT") == "1", "opt-in CPU replay")
    def test_scoring_repeat(self):
        from research.atlas_stream.replay import run

        with TemporaryDirectory(dir=v.HERE) as temp:
            folder = Path(temp)
            run(folder)
            self.assertEqual(v.verify(folder, inputs=True), v.verify(v.HERE, inputs=True))
            self.assertEqual(
                (folder / "receipt.json").read_bytes(), (v.HERE / "receipt.json").read_bytes()
            )


if __name__ == "__main__":
    unittest.main()
