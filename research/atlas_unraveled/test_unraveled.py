"""Tests use synthetic records and the deidentified ledger. Opt in to a cached replay."""

import contextlib
import hashlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from research.atlas_unraveled import fetch, normalize, score, verify  # noqa: E402
from research.atlas_unraveled.retention import replay as retained  # noqa: E402
from research.atlas_unraveled.retention import verify as check_retained  # noqa: E402

CAPTURE = "192.0.2.11"
TAGS = ["Normal", "Lateral Movement", "Benign", "APT"]
CACHE = os.environ.get("ATLAS_UNRAVELED_CACHE")


def windows(*, form="trailing", address="192.0.2.9", name="workstation", stage=TAGS[1]):
    head = [
        "Audit Success",
        "6/25/2021 3:36:16 PM",
        "Microsoft-Windows-Security-Auditing",
        "4624",
        "Logon",
    ]
    labels = [TAGS[0], stage, *TAGS[2:]]
    first = "An account was successfully logged on."
    if form in ("inline", "both"):
        first += "," + ",".join(labels)
    text = "\n".join(
        [
            first,
            " Workstation Name: " + name,
            " Source Network Address: " + address,
            " Authentication Package: NTLM",
            " Logon Type: 3",
        ]
    )
    return head + [text] + (labels if form in ("trailing", "both") else [])


def parse_win(row, missing=None):
    return normalize.parse(row, "windows", CAPTURE, missing)


class ParseTest(unittest.TestCase):
    def test_both_representations_are_one_record(self):
        parsed = [parse_win(windows(form=f)) for f in ("trailing", "inline", "both")]
        self.assertEqual([v[1] for v in parsed], ["trailing", "inline", "both"])
        self.assertTrue(all(v[0] == "eligible" and v[3] == parsed[0][3] for v in parsed))
        self.assertEqual(parsed[0][3]["scope"], "explicit_distinct")
        self.assertEqual(parsed[0][3]["label"], 1)
        row = windows(form="both")
        row[5] += "," + ",".join(TAGS)
        self.assertEqual(parse_win(row)[3], parsed[0][3])

    def test_missing_and_conflicting_stages(self):
        self.assertEqual(parse_win(windows(form="none"))[0], "stage_missing")
        self.assertEqual(parse_win(windows(stage="unknown"))[0], "stage_missing")
        row = windows(form="both")
        row[-3] = "Other"
        self.assertEqual(parse_win(row)[0], "stage_conflict")
        row = windows(form="inline")
        row[5] += ",Normal,Other,Benign,APT"
        self.assertEqual(parse_win(row)[0], "stage_conflict")
        row = windows()
        row[3] = "4634"
        self.assertEqual(parse_win(row)[0], "not_candidate")

    def test_endpoint_evidence(self):
        row = windows(address="-")
        row[3] = "4625"
        item = parse_win(row)[3]
        self.assertEqual(item["scope"], "unresolved")
        self.assertFalse(item["from_address"] or item["success"])
        missing = []
        self.assertEqual(parse_win(windows(address="-", name="-"), missing)[0], "no_endpoint")
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["label"], 1)
        self.assertNotIn("source_host", missing[0])
        for address in ("::1", "::ffff:127.0.0.1", CAPTURE):
            self.assertEqual(parse_win(windows(address=address))[3]["scope"], "local")

    def test_ssh(self):
        msg = (
            "Jun 25 15:36:16 test sshd[127]: Accepted password for nobody "
            "from 127.0.0.1 port 3003 ssh2"
        )
        local = normalize.parse([msg, *TAGS], "auth", CAPTURE)[3]
        self.assertTrue(local["success"])
        self.assertEqual(local["scope"], "local")
        msg = msg.replace("Accepted", "Failed").replace("127.0.0.1", "192.0.2.9")
        remote = normalize.parse([msg, *TAGS], "auth", CAPTURE)[3]
        self.assertFalse(remote["success"])
        self.assertEqual(remote["scope"], "explicit_distinct")
        self.assertEqual(normalize.parse([msg], "auth", CAPTURE)[0], "stage_missing")

    def test_overlap_and_stage_disagreement(self):
        first = parse_win(windows(stage="A"))[3]
        other = parse_win(windows(stage="B"))[3]
        self.assertEqual((first["label"], other["label"]), (0, 0))
        kept, drops = normalize.consolidate([[first, first], [first]])
        self.assertEqual((len(kept), drops["duplicate_rows"]), (2, 1))
        kept, drops = normalize.consolidate([[first, first], [other]])
        self.assertEqual(kept, [first])
        self.assertEqual((drops["conflict_keys"], drops["conflict_rows"]), (1, 2))

    def test_blob_checks(self):
        body = b"abc"
        pins = dict(
            byte_count=3, git_blob=hashlib.sha1(b"blob 3\0abc").hexdigest(), sha256=fetch.sha(body)
        )
        self.assertEqual(fetch.verified(body, pins), body)
        for data, meta in ((b"ab", pins), (b"abd", pins), (body, dict(pins, sha256="0"))):
            with self.assertRaises(ValueError):
                fetch.verified(data, meta)


class ScoreTest(unittest.TestCase):
    def test_cold_start_and_tied_seconds(self):
        base = parse_win(windows())[3]
        events = [dict(base, timestamp=t, label=1 - i % 2) for i, t in enumerate((4, 4, 5))]
        clocks = {"Windows-09": events, "Windows-10": [dict(base, timestamp=7)]}
        vocab = score.net.Vocabulary(("ntlm",), ("network",))
        torch = score.torch

        class Probe(torch.nn.Module):
            def forward(self, current, messages, mask):
                self.width = current.shape[-1]
                if self.width > vocab.width and (
                    current[:, -4:].any() or messages[..., -6:-2].any()
                ):
                    raise AssertionError("Spurious flow inputs")
                if (messages[..., -1][mask] <= 0).any():
                    raise AssertionError("Nonpositive age on occupied slots")
                return mask.sum((1, 2)).float()

        probe = Probe()
        for extra in (0, 4):
            scored = score.score_clocks(clocks, vocab, {"probe": probe}, flow_columns=extra)
            self.assertEqual(probe.width, vocab.width + extra)
            self.assertEqual(
                scored["probe"].to_list(), [0.5, 0.5, torch.sigmoid(torch.tensor(4.0)).item(), 0.5]
            )
            rules = {
                "a": dict(threshold=0.5, threshold_semantics="inclusive"),
                "b": dict(threshold=0.5, threshold_semantics="strict"),
            }
            table = score.compare_fits(
                clocks, vocab, {"a": probe, "b": probe}, rules, flow_columns=extra
            )
            self.assertEqual([r["alerts"] for r in table if r["scope"] == "all"], [4, 1])
        frame = score.pl.DataFrame(events).select(*score.net.FIELDS, "label")
        with self.assertRaises(ValueError):
            score.predict(frame, vocab, {"probe": probe})

    def test_metrics_and_threshold_ties(self):
        report = verify.metrics([(1, 1.0), (1, 0.75), (0, 0.75), (0, 0.75)], 0.75)
        self.assertEqual((report["ap"], report["auc"], report["alerts"]), (0.75, 0.75, 4))
        tied = verify.metrics([(1, 0.5), (0, 0.5), (0, 0.5)], 0.75)
        self.assertEqual((tied["best_first"], tied["best_last"], tied["hits"]), (1, 3, 0))
        for observations in ([], [(0, 0.0)], [(1, 0.0)]):
            stats = verify.metrics(observations, 0.5)
            self.assertIsNone(stats["ap"])
            self.assertIsNone(stats["auc"])

    def test_ledger(self):
        self.assertEqual(verify.verify(), (138, 3448))
        self.assertEqual(check_retained.verify(), (150, 150))
        ledger = verify.read(HERE / "results", "scores.csv.gz")
        for row in ledger:
            if any(float(row[key]) >= cutoff for key, cutoff in verify.RULES.items()):
                self.assertEqual(
                    (row["scope"], row["success"], row["label"]), ("unresolved", "True", "0")
                )

    def test_retention_and_earlier_seconds(self):
        base = parse_win(windows())[3]
        events = [dict(base, timestamp=t) for t in (4, 4, 5, 6)]
        frame = score.pl.DataFrame(events).select(score.net.FIELDS)
        clock = retained.h.Clock(frame, 0, score.net.Vocabulary(("ntlm",), ("network",)))
        limited = clock.encode(score.np.array([False, True, False, True]))
        self.assertTrue((limited.index[:2] == -1).all())
        self.assertTrue((limited.index[2:, :, 0] == 1).all())
        self.assertTrue((limited.index[2:, :, 1:] == -1).all())
        tags = score.np.zeros(655, dtype=bool)
        plans = dict(retained.schedules(9, 1, tags))
        self.assertEqual([r["tagged"].sum() for r in plans.values()], [7, 66])
        self.assertTrue((plans[1]["tagged"] <= plans[10]["uniform"]).all())
        tags[0] = True
        with self.assertRaises(ValueError):
            list(retained.schedules(9, 1, tags))

    @unittest.skipUnless(CACHE, "Set ATLAS_UNRAVELED_CACHE for offline source replay")
    def test_retention_replay(self):
        with tempfile.TemporaryDirectory(prefix="tracepoint-atlas-unraveled-") as temp:
            out = Path(temp)
            with contextlib.redirect_stdout(io.StringIO()):
                retained.replay(Path(CACHE), out)
            self.assertEqual(check_retained.verify(out), (150, 150))
            for path in (HERE / "retention" / "results").iterdir():
                self.assertEqual(
                    verify.sha((out / path.name).read_bytes()),
                    verify.sha(path.read_bytes()),
                    path.name,
                )

    @unittest.skipUnless(CACHE, "Set ATLAS_UNRAVELED_CACHE for offline source replay")
    def test_replay(self):
        with tempfile.TemporaryDirectory(prefix="tracepoint-atlas-unraveled-") as temp:
            out = Path(temp)
            with contextlib.redirect_stdout(io.StringIO()):
                score.run(Path(CACHE), out)
            self.assertEqual(verify.verify(out), (138, 3448))
            for path in (HERE / "results").iterdir():
                self.assertEqual(
                    verify.sha((out / path.name).read_bytes()),
                    verify.sha(path.read_bytes()),
                    path.name,
                )


if __name__ == "__main__":
    score.torch.set_num_threads(2)
    unittest.main()
