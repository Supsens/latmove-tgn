"""Parser and iterator fixtures. Optional read-only two-block engineering pilot."""

import gzip
import io
import itertools
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parents[1] / "src"))
from latmove_tgn.data.lanl_parser import iter_auth_events  # noqa: E402
from research.atlas_horizon import horizon as h  # noqa: E402
from research.atlas_horizon import publish, verify  # noqa: E402

PREFIX = os.environ.get("ATLAS_HORIZON_PREFIX")
TEMP_PREFIX = "tracepoint-atlas-horizon-"


def line(
    t,
    src="left",
    dst="right",
    auth=" NTLM ",
    logon=" Network ",
    result=" Success ",
    direction=" LogOn ",
    user=" alias ",
):
    fields = [str(t), user, "unused", src, dst, auth, logon, direction, result]
    return (",".join(fields) + "\n").encode()


def features(raw, offset=0):
    return h.parsed(raw)[0].with_row_index("id", offset=offset).select(list(h.FIELDS))


def fixture_stream(root, ticks, boundaries):
    base = features(b"".join(line(t) for t in ticks))
    encoder = h.Encoder({"auth": ["ntlm"], "logon": ["network"]})
    f = encoder.transform(base)
    pieces = []
    coverage = h.Coverage()
    for start, stop in zip([0, *boundaries], [*boundaries, len(f)], strict=True):
        for day, w, part in h.segments(f.slice(start, stop - start)):
            file = root / f"events-{len(pieces):05d}.parquet"
            part.drop("id").write_parquet(file)
            pieces.append(
                dict(
                    day=day,
                    window=w,
                    file=file.name,
                    sha256=h.sha(file),
                    bytes=file.stat().st_size,
                    **h.count(part),
                )
            )
            coverage.observe(part, w)
    days = [
        dict(day=d, **h.aggregate([p for p in pieces if p["day"] == d], []))
        for d in range(1 + ticks[-1] // h.DAY)
    ]
    windows = {w: h.aggregate([p for p in pieces if p["window"] == w], []) for w in h.WINDOWS}
    h.save(root / "names.json", encoder.names)
    info = dict(
        pilot=1,
        rows=len(f),
        raw_rows=len(f),
        raw_bytes=2048,
        hosts=len(encoder.names),
        first_tick=ticks[0],
        last_tick=ticks[-1],
        last_raw_tick=ticks[-1],
        tags=[],
        names_sha256=h.sha(root / "names.json"),
        pieces=pieces,
        windows=windows,
        days=days,
        counts=[d["rows"] for d in days],
        remote=[d["remote"] for d in days],
        coverage=coverage.report([]),
    )
    h.save(root / "inventory.json", info)
    h.save(root / "commit.json", {"inventory_sha256": h.sha(root / "inventory.json")})
    return f, coverage.frequencies()


class ParseTest(unittest.TestCase):
    def test_original_parser_agreement(self):
        raw = b"".join(
            [
                line(1, src=" left ", dst=" left "),
                line(1, direction="LogOff", result="ignored"),
                line(2, auth=" Kerberos ", result="Fail "),
                line(3, logon=" Batch  ", result=" Failure"),
            ]
        )
        with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as tmp:
            file = Path(tmp) / "fixture.txt"
            file.write_bytes(raw)
            expected = [
                (
                    r.event_id,
                    r.timestamp,
                    r.source_host,
                    r.destination_host,
                    r.authentication_type.lower(),
                    r.logon_type.lower(),
                    int(not r.success),
                )
                for r in iter_auth_events(file)
            ]
            self.assertEqual(features(raw).rows(), expected)
        with self.assertRaises(ValueError):
            features(line(1, result="ambiguous"))
        with self.assertRaises(ValueError):
            features(line(2) + line(1))

    def test_strict_training_vocabulary_and_new_hosts(self):
        raw = b"".join(
            [
                line(1, src="a", dst="b", auth=" Zeta "),
                line(h.FIT - 1, src="b", dst="b", auth="alpha", logon="Batch"),
                line(h.FIT, src="c", dst="a", auth="beta", logon="new logon"),
                line(h.TEST, src="d", dst="c", auth="ZETA", logon="new logon"),
            ]
        )
        with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as tmp:
            file = Path(tmp) / "fixture.txt.gz"
            file.write_bytes(gzip.compress(raw))
            cats, complete = h.vocabulary(file, 0)
        self.assertTrue(complete)
        self.assertEqual(cats, dict(auth=["alpha", "zeta"], logon=["batch", "network"]))
        frame = features(raw)
        whole = h.Encoder(cats)
        coded = whole.transform(frame)
        self.assertEqual(whole.names, ["a", "b", "c", "d"])
        self.assertEqual(coded["auth"].to_list(), [2, 1, 0, 2])
        self.assertEqual(coded["logon"].to_list(), [2, 1, 0, 0])
        self.assertEqual(coded["src"].to_list(), [0, 1, 2, 3])
        self.assertEqual(coded["dst"].to_list(), [1, 1, 0, 2])
        split = h.Encoder(cats)
        pieces = [split.transform(frame.slice(i, 1)) for i in range(len(frame))]
        self.assertTrue(h.pl.concat(pieces).equals(coded))
        with self.assertRaises(ValueError):
            split.transform(frame.with_columns(label=h.pl.lit(1)))

    def test_annotation_ambiguity_and_feature_isolation(self):
        raw = line(2) + line(2) + line(3, user=" one ") + line(4, user=" unrelated ")
        frame = h.parsed(raw)[0].with_row_index("id")
        audit = h.Audit.__new__(h.Audit)
        audit.times = [2, 3, 4]
        audit.matches = {
            (t, name, "left", "right"): []
            for t, name in [(2, "alias"), (3, "one"), (4, "unmatched")]
        }
        audit.published = 3
        audit.observe(frame)
        encoder = h.Encoder({"auth": ["ntlm"], "logon": ["network"]})
        coded = encoder.transform(frame.select(list(h.FIELDS)))
        labels = audit.finish(encoder, pilot=True)
        self.assertEqual(labels["unambiguous_ids"], [2])
        self.assertEqual(labels["ambiguous_ids"], [0, 1])
        self.assertEqual(labels["unmapped_keys"], 1)
        self.assertEqual(coded["id"].to_list(), [0, 1, 2, 3])
        changed = features(raw.replace(b"alias", b"other").replace(b" one ", b" two "))
        self.assertTrue(encoder.transform(changed).equals(coded))


class ReaderTest(unittest.TestCase):
    def test_ties_across_files_and_oversized_seconds(self):
        with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as tmp:
            ticks = [1, 1, 2, 2, 2, 2, 2, 2, 2, 3, 4, 4, h.DAY, h.DAY, h.DAY + 1]
            expected, hist = fixture_stream(Path(tmp), ticks, [1, 3, 6, 8, 12, 13])
            stream = h.Stream(tmp)
            verify.timeline(stream.info, stream.info["pieces"], hist)
            for limit in [1, 2, 3, 4, 6, 7, 50]:
                parts = [p for d in range(2) for p in stream.chunks(d, limit=limit)]
                self.assertTrue(h.pl.concat(parts).equals(expected))
                self.assertTrue(all(len(p) <= limit or p["tick"].n_unique() == 1 for p in parts))
                self.assertTrue(
                    all(a["tick"][-1] < b["tick"][0] for a, b in itertools.pairwise(parts))
                )
            with self.assertRaises(ValueError):
                list(stream.chunks(0, limit=0))
            with self.assertRaises(ValueError):
                list(stream.chunks(2))

    def test_window_and_tail_boundaries(self):
        with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as tmp:
            ticks = [1, h.FIT - 1, h.FIT, h.TEST - 1, h.TEST, h.TAIL - 1, h.TAIL, 58 * h.DAY]
            _, hist = fixture_stream(Path(tmp), ticks, [])
            stream = h.Stream(tmp)
            verify.timeline(stream.info, stream.info["pieces"], hist)
            self.assertEqual([stream.info["windows"][w]["remote"] for w in h.WINDOWS], [2] * 4)
            self.assertEqual(stream.info["counts"][-1], 1)
            self.assertEqual(next(stream.chunks(58))["id"].item(), 7)
            self.assertEqual(list(stream.chunks(45)), [])
            stream.info["windows"]["tail"]["rows"] -= 1
            with self.assertRaises(ValueError):
                verify.timeline(stream.info, stream.info["pieces"], hist)

    def test_hashes_and_pilot_refusal(self):
        with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as tmp:
            path = Path(tmp)
            fixture_stream(path, [1, 2, 2, 3], [])
            with self.assertRaises(ValueError):
                publish.publish(path, path / "public")
            self.assertFalse((path / "public").exists())
            part = path / "events-00000.parquet"
            part.write_bytes(part.read_bytes() + b"!")
            with self.assertRaises(ValueError):
                list(h.Stream(path).chunks(0))
            (path / "names.json").write_bytes(b"[]")
            with self.assertRaises(ValueError):
                h.Stream(path)

    def test_known_topology(self):
        reference = h.Reference()
        frame = reference.frame.filter(h.pl.col("id").is_in(reference.tagged))
        mapping = {}
        tags = [
            dict(
                id=i,
                tick=t,
                src=mapping.setdefault(s, len(mapping)),
                dst=mapping.setdefault(d, len(mapping)),
            )
            for i, t, s, d in frame.select("id", "tick", "src", "dst").iter_rows()
        ]
        expected = verify.read(HERE / "design.json")["tag_topology"]
        self.assertEqual(verify.tag_topology(tags), expected)
        tags[0]["tick"] += 1
        self.assertNotEqual(verify.tag_topology(tags), expected)

    @unittest.skipUnless(PREFIX, "Set ATLAS_HORIZON_PREFIX to repeat two read-only pilot blocks")
    def test_two_block_replay(self):
        with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as tmp:
            scratch = Path(tmp) / "pilot"
            with redirect_stdout(io.StringIO()):
                h.extract(Path(PREFIX), scratch, pilot=2)
            stream = h.Stream(scratch)
            info = stream.info
            public = publish.project(info)
            self.assertFalse({"auth", "logon", "user", "names", "pieces"}.intersection(public))
            verify.timeline(public, info["pieces"], verify.read(scratch / "frequencies.json.gz"))
            self.assertEqual((info["rows"], info["windows"]["fit"]["remote"]), (432196, 359793))
            self.assertEqual(info["reference_checked"], 432)
            self.assertFalse(info["vocab_complete"])
            self.assertEqual(info["windows"]["calibration"]["rows"], 0)
            batches = list(stream.chunks(0))
            self.assertEqual(len(batches), 7)
            self.assertEqual(sum(len(b) for b in batches), 432196)
            self.assertTrue(all(dict(b.schema) == h.FIELDS for b in batches))
            self.assertTrue(
                all(a["tick"][-1] < b["tick"][0] for a, b in itertools.pairwise(batches))
            )


if __name__ == "__main__":
    unittest.main()
