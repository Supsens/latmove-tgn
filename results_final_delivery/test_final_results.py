"""Integration checks for the offline final evidence bundle."""

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DELIVERY = ROOT / "results_final_delivery"


def launch(path):
    return subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "results_final_delivery.rebuild_final_results",
            "--out",
            str(path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class FinalEvidence(unittest.TestCase):
    def test_rebuilds_preserves_sources_and_distinguishes_panel_and_missing_results(self):
        with tempfile.TemporaryDirectory(dir=DELIVERY, prefix=".verification-") as scratch:
            dest = Path(scratch) / "reports"
            result = launch(dest)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            manifest = json.loads((dest / "provenance.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["byte_identical_to_archive"]), 8)
            for archive in (ROOT / "results_mentor").glob("*.csv"):
                self.assertEqual((dest / "mentor" / archive.name).read_bytes(), archive.read_bytes())
            public = dest / "external_classical" / "comparison.csv"
            self.assertEqual(
                public.read_bytes(),
                (ROOT / "results_tgn_jev_study/external_public/scorecard_classical_v1/comparison.csv").read_bytes(),
            )
            archive = ROOT / "results_tgn_jev_study/xgb_tgn_fixed/comparison.csv"
            self.assertEqual(
                (dest / "fixed_xgb_tgn_rebuilt/comparison.csv").read_bytes(),
                archive.read_bytes(),
            )
            panel = {r["model"]: r for r in read_rows(dest / "kev_lanl_panel.csv")}
            self.assertEqual(len(panel), 7)
            self.assertEqual({(r["panel_events"], r["panel_positives"]) for r in panel.values()}, {("1050", "50")})
            self.assertNotIn("precision", panel["kev_tuned"])
            self.assertAlmostEqual(float(panel["kev_tuned"]["panel_average_precision"]), .30278257941237285)
            self.assertAlmostEqual(float(panel["logistic_matched_11"]["panel_average_precision"]), .7700034200614219)
            full = {r["model"]: r for r in read_rows(dest / "lanl_flow_matched_full.csv")}
            self.assertNotIn("kev_tuned", full)
            self.assertEqual(full["logistic_matched_11"]["test_events"], "250050")
            self.assertAlmostEqual(float(full["logistic_matched_11"]["test_AP"]), .03264915427241918)
            coverage = read_rows(dest / "lanl_flow_coverage.csv")
            self.assertEqual(len(coverage), 55)
            self.assertEqual(sum(r["status"] == "verified" for r in coverage), 19)
            self.assertNotIn("average_precision", coverage[0])
            original = (dest / "provenance.json").read_bytes()
            duplicate = launch(dest)
            self.assertNotEqual(duplicate.returncode, 0)
            self.assertEqual((dest / "provenance.json").read_bytes(), original)

    def test_cloud_destination_is_reserved(self):
        run = launch(DELIVERY / "cloud" / "never-created-by-offline-builder")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("reserved", run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
