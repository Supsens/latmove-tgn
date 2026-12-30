"""Small synthetic contracts for parsing, temporal visibility, ranking and export."""

import io
import json
import math
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import linkage
from inference import (
    HERE,
    MAX_INPUT,
    MAX_ROWS,
    Invalid,
    Network,
    decision,
    load_model,
    parse,
    read_file,
    replay,
)
from review import local, main, report, review

MODEL = load_model()
FIXTURES = HERE / "fixtures"
ROUTINE = (FIXTURES / "routine.jsonl").read_bytes()
BOUNDARIES = (FIXTURES / "boundaries.jsonl").read_bytes()
BACKUPS = (FIXTURES / "backups.jsonl").read_bytes()


def auth(t=1, src="a", dst="b", **changes):
    row = dict(
        kind="auth",
        time=t,
        source=src,
        destination=dst,
        auth="Kerberos",
        logon="Network",
        success=True,
    )
    return row | changes


def flow(t=0, **changes):
    return dict(kind="flow", end=t, source="a", destination="b", protocol="6", bytes=5) | changes


def data(*items):
    return "\n".join(json.dumps(r) for r in items).encode()


class FileTests(unittest.TestCase):
    def test_blanks_utf8_json_shape(self):
        for raw in [
            b"",
            b"\n\t ",
            b"\xff",
            b"null",
            b"[]",
            b"0",
            b"{}",
            b"{",
            b"[" * 5000,
            b'{"kind":"auth","kind":"auth"}',
            data(flow()),
        ]:
            with self.subTest(length=len(raw)), self.assertRaises(Invalid):
                parse(raw)

    def test_size_bounds(self):
        one = data(auth())
        self.assertEqual(len(parse(one.ljust(MAX_INPUT))), 1)
        with self.assertRaises(Invalid):
            parse(one.ljust(MAX_INPUT + 1))
        self.assertEqual(len(parse((one + b"\n") * MAX_ROWS)), MAX_ROWS)
        with self.assertRaises(Invalid):
            parse((one + b"\n") * (MAX_ROWS + 1))

    def test_field_validation(self):
        records = [auth(t=t) for t in (None, True, 1.1, -1, 2**53, math.nan, math.inf, "1")]
        records.extend(auth(success=v) for v in (0, 1, "false", None))
        records.extend(auth(src=v) for v in (None, 1, "", " ", "\x7f", "\t", "a" * 81, "é"))
        records.extend(flow(bytes=b) for b in (True, 1.5, -1, 10**12 + 1))
        records.extend([auth(label=True), auth(principal="id"), flow(protocol=""), flow(t=-1)])
        for item in records:
            with self.subTest(record=item), self.assertRaises(Invalid):
                parse(data(auth(), item))

    def test_maximum_values_bom_blank_rows_and_order(self):
        raw = (
            b"\xef\xbb\xbf\r\n"
            + data(auth(2**53 - 1, src="a" * 80))
            + b"\r\n \n"
            + data(flow(bytes=10**12))
        )
        records = parse(raw)
        self.assertEqual([r["id"] for r in records], ["local-0002", "local-0001"])

    def test_nonfiles_and_network_syntax(self):
        with self.assertRaises(Invalid):
            read_file(FIXTURES, MAX_INPUT)
        for path in ("//remote/input", "https://example.invalid/input", r"\\host\path"):
            with self.subTest(path=path), self.assertRaises(Invalid):
                local(path)

    def test_no_sensitive_values_or_markup(self):
        hostile = '<img src="private">[x](test)|'
        bad = auth(src=hostile, dst="__proto__", auth=hostile, logon="constructor")
        result = review(data(bad, bad))
        body = json.dumps(result) + report(result)
        for term in ("<img", "private", "__proto__", "constructor", "[x]"):
            self.assertNotIn(term, body)
        self.assertEqual(result["summary"]["unknownTypes"], 2)
        self.assertEqual(result["events"]["local-0001"]["source"], "H0001")
        self.assertEqual(result["events"]["local-0002"]["logon"], "unknown-0001")

    def test_exclusive_output_and_invalid_options(self):
        stream = io.StringIO()
        with (
            TemporaryDirectory(dir=HERE) as parent,
            redirect_stderr(stream),
            redirect_stdout(stream),
        ):
            target = Path(parent) / "new"
            options = [str(FIXTURES / "routine.jsonl"), "--out", str(target)]
            for extra in (
                ["--paths", "81"],
                ["--reads", "0"],
                ["--paths", "1", "--reads", "1"],
                ["--model", "secret-error"],
                ["--private"],
            ):
                self.assertEqual(main(options + extra), 2)
                self.assertFalse(target.exists())
            self.assertNotIn("secret-error", stream.getvalue())
            self.assertNotIn("--private", stream.getvalue())
            self.assertEqual(main([*options, "--reads", "12"]), 0)
            before = {p.name: p.read_bytes() for p in target.iterdir()}
            self.assertEqual(set(before), {"review.json", "review.md"})
            result = json.loads(before["review.json"])
            self.assertEqual(result["queue"]["reads"], 11)
            self.assertEqual(before["review.md"].decode(), report(result))
            self.assertEqual(main(options), 2)
            self.assertEqual(before, {p.name: p.read_bytes() for p in target.iterdir()})


class ScoringTests(unittest.TestCase):
    def test_direction_inclusive_lower_exclusive_upper(self):
        events = replay(parse(BOUNDARIES), MODEL)
        row = events["local-0006"]
        self.assertEqual(row["recentFlows"], ["local-0003", "local-0005"])
        self.assertEqual((row["count"], row["bytes"], row["tcp"], row["udp"]), (2, 13, 0.5, 0))
        self.assertEqual(row["history"], [[], []])
        self.assertEqual(row["score"], events["local-0007"]["score"])

    def test_flow_summary_is_capped_but_aggregate_is_complete(self):
        raw = data(*(flow(i, protocol="17") for i in range(10)), auth(10))
        summary = review(raw)["events"]["local-0011"]["flows"]
        self.assertEqual((summary["count"], summary["bytes"], summary["udp"]), (10, 50, 1))
        self.assertEqual(len(summary["recentFlows"]), 8)

    def test_tied_group_sort_and_rolling_history(self):
        row = replay(parse(BOUNDARIES), MODEL)["local-0011"]
        self.assertEqual(
            [m["id"] for m in row["history"][0]],
            ["local-0007", "local-0008", "local-0009", "local-0010"],
        )
        self.assertEqual([m["role"] for m in row["history"][0]], [-1, 0, -1, 1])
        self.assertEqual([m["id"] for m in row["history"][1]], ["local-0010"])

    def test_self_loop_does_not_duplicate_history_slots(self):
        events = replay(parse(data(auth(0, "b", "b"), auth(1, "b", "b"))), MODEL)
        self.assertEqual(events["local-0002"]["history"], [[dict(id="local-0001", role=0)]] * 2)

    def test_prefix_invariance_and_strict_prior_check(self):
        rows = parse(ROUTINE)
        full = replay(rows, MODEL)
        prefix = replay([e for e in rows if e["t"] <= 190], MODEL)
        self.assertEqual(prefix, {k: e for k, e in full.items() if e["time"] <= 190})
        with self.assertRaises(Invalid):
            Network(MODEL).scores(full["local-0001"], [[dict(id="local-0009", role=1)], []], full)

    def test_exact_cutoff_and_neighbors(self):
        t = MODEL["threshold"]
        for inclusive in (False, True):
            m = dict(threshold=t, inclusive=inclusive)
            self.assertFalse(decision(m, math.nextafter(t, 0)))
            self.assertEqual(decision(m, t), inclusive)
            self.assertTrue(decision(m, math.nextafter(t, 1)))

    def test_continuous_overlay_and_validation(self):
        # Schema exercise only. The test uses sampled weights with strict ties.
        extra = {k: MODEL[k] for k in ("weights", "sha", "threshold", "sampleHash")}
        extra["inclusive"] = False
        with TemporaryDirectory(dir=HERE) as parent:
            path = Path(parent) / "test.json"
            with self.assertRaises(Invalid):
                load_model("continuous", path)
            path.write_text(json.dumps(extra), encoding="utf-8")
            continuous = load_model("continuous", path)
            self.assertFalse(decision(continuous, extra["threshold"]))
            for bad in (
                dict(weights={}),
                dict(sampleHash=""),
                dict(inclusive=1),
                dict(threshold=math.nan),
                dict(sha="unexpected"),
            ):
                path.write_text(json.dumps(extra | bad), encoding="utf-8")
                with self.assertRaises(Invalid):
                    load_model("continuous", path)

    def test_false_positive_example_and_mask_flip(self):
        result = review(BACKUPS)
        self.assertEqual(result["summary"]["alerts"], 3)
        self.assertEqual(result["queue"]["candidates"], 0)
        self.assertIn("decision flips", report(result))


class RankingTests(unittest.TestCase):
    def test_paths_scope_and_cost(self):
        result = review(ROUTINE, paths=80)
        self.assertEqual(result["summary"]["alerts"], 0)
        self.assertEqual(result["queue"]["candidates"], 28)
        top = result["queue"]["items"][0]
        self.assertEqual(top["steps"], ["local-0001", "local-0005", "local-0008", "local-0010"])
        self.assertEqual(review(ROUTINE, reads=3)["queue"]["items"], [])
        self.assertEqual(review(ROUTINE, reads=4)["queue"]["items"], [top])
        short = review(ROUTINE, short=True, paths=80)
        wanted = [
            p["steps"]
            for p in result["queue"]["items"]
            if len(p["steps"]) <= 3 and all(result["events"][i]["success"] for i in p["steps"])
        ]
        self.assertEqual([p["steps"] for p in short["queue"]["items"]], wanted)

    def test_no_same_second_cycles_or_self_but_1800_allowed(self):
        raw = data(
            auth(10),
            auth(10, "b", "c"),
            auth(1810, "b", "c"),
            auth(1811, "b", "d"),
            auth(1821, "c", "a"),
            auth(1811, "c", "c"),
        )
        paths = review(raw)["queue"]["items"]
        self.assertEqual(
            sorted(p["steps"] for p in paths),
            [["local-0001", "local-0003"], ["local-0003", "local-0005"]],
        )

    def test_duplicates_keep_input_order_on_ties(self):
        raw = data(auth(), auth(), auth(3, "b", "c"))
        paths = review(raw)["queue"]["items"]
        self.assertEqual([p["steps"][0] for p in paths], ["local-0001", "local-0002"])
        self.assertEqual(paths[0]["margin"], paths[1]["margin"])

    def test_rank_is_independent_of_scores_alerts_and_extra_fields(self):
        events = replay(parse(ROUTINE), MODEL)
        original = linkage.queue(events, MODEL)["items"]
        for e in events.values():
            e.update(alert=True, score=1.0, principal="unused", tagged=True)
        new = linkage.queue(events, MODEL)["items"]
        self.assertEqual([dict(x, alerts=len(x["steps"])) for x in original], new)

    def test_capacity_guards_suppress_any_partial_ranking(self):
        for name in ("MAX_JOINS", "MAX_WORK", "MAX_PATHS"):
            with self.subTest(limit=name), patch.object(linkage, name, 1):
                result = review(ROUTINE, short=True)
                self.assertIsNone(result["queue"]["candidates"])
                self.assertEqual(result["queue"]["status"], "capacity_exceeded")
                self.assertEqual(result["queue"]["items"], [])
                self.assertEqual(len(result["events"]), 12)
                self.assertIn("unavailable", report(result))

    def test_dense_input_uses_real_join_limit(self):
        raw = data(*([auth()] * 225), *([auth(2, "b", "c")] * 225))
        result = review(raw)
        self.assertEqual(len(result["events"]), 450)
        self.assertEqual(result["queue"]["status"], "capacity_exceeded")


if __name__ == "__main__":
    unittest.main()
