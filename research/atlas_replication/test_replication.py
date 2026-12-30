"""Small independent checks. Opt into checkpoint replays with ATLAS_REPLICATION_CHECK=1."""

import base64
import csv
import gzip
import json
import os
import struct
import unittest

if __package__:
    from . import generation, verify
else:
    import generation
    import verify


def edge(t, u, v):
    return generation.Row("", "", "", 147600 + t, "", u, v, "X", "Y", 1, 0, "", "")


def scores(record, seed, density, ids):
    raw = base64.b64decode(record[density]["seeds"][seed]["scores"])
    return dict(zip(ids, struct.unpack(f"<{len(ids)}f", raw), strict=True))


class Design(unittest.TestCase):
    def test_unique_draws_and_archives(self):
        self.assertEqual(
            verify.PROTOCOL, generation.hash_bytes((verify.HERE / "PROTOCOL.md").read_bytes())
        )
        seeds = set()
        for version, (original, pin) in generation.ORIGINAL.items():
            self.assertEqual(generation.generate(version, original)[1], pin)
            seeds.update(generation.seed_for(version, f"{k}/future") for k in range(1, 51))
        self.assertEqual(len(seeds), 100)
        self.assertGreater(min(seeds), 2**64)

    def test_background_splice_disclosure(self):
        # Post hoc inventory audit only. The pairing never removes these rows.
        with (verify.HERE / "results/boundary.csv").open(newline="") as handle:
            summary = list(csv.DictReader(handle))
        with (verify.HERE / "results/fits.csv").open(newline="") as handle:
            fits = list(csv.DictReader(handle))
        self.assertEqual(len(summary), 16)

        def count(version, seed):
            rows, _ = generation.generate(version, seed)
            before = {e.scenario_id for e in rows if e.timestamp < 147600}
            after = {e.scenario_id for e in rows if e.timestamp >= 147600}
            shared = before & after
            self.assertFalse(any(e.is_malicious for e in rows if e.scenario_id in shared))
            return len(shared)

        for version, totals in [("v1", (19, 18)), ("v2", (32, 21))]:
            self.assertEqual(count(version, generation.ORIGINAL[version][0]), 0)
            crossings = [
                count(version, generation.seed_for(version, f"{k}/future")) for k in range(1, 51)
            ]
            self.assertEqual((sum(crossings), sum(bool(x) for x in crossings)), totals)
            for row in summary:
                if row["fixture"] != version:
                    continue
                selected = [
                    fit
                    for fit in fits
                    if fit["fixture"] == version
                    and fit["density"] == row["density"]
                    and bool(crossings[int(fit["draw"]) - 1]) == (row["group"] == "straddling")
                ]
                self.assertEqual(len(selected), 3 * int(row["draws"]))
                column = "_hits" + row["budget"]
                delta = sum(
                    int(s["linkage_tgn" + column]) - int(s["linkage" + column]) for s in selected
                )
                self.assertAlmostEqual(delta / len(selected), float(row["delta"]))

    def test_times_host_cycles_and_passive_collisions(self):
        events = {
            7: edge(0, "A", "B"),
            8: edge(0, "A", "B"),
            9: edge(0, "B", "C"),
            11: edge(30, "B", "A"),
            14: edge(1800, "B", "C"),
            16: edge(1801, "B", "C"),
        }
        inventory = verify.Inventory(events)
        self.assertEqual(inventory.dup, 1)
        self.assertEqual(inventory.ordered, sorted([(7, 14), (8, 14)], key=verify.digest))

    def test_subpaths_and_length_limit(self):
        events = {i: edge(i, str(i), str(i + 1)) for i in range(6)}
        order = verify.Inventory(events).ordered
        self.assertEqual(
            set(order),
            {tuple(range(i, j)) for i in range(5) for j in range(i + 2, min(i + 5, 6) + 1)},
        )


class Paired(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = json.loads(
            gzip.decompress((verify.HERE / "results/ledger.json.gz").read_bytes())
        )

    def test_shared_history_and_thinning(self):
        self.assertEqual(set(self.ledger["draws"]), set(generation.ORIGINAL))
        for version, draws in self.ledger["draws"].items():
            self.assertEqual(len(draws), 50)
            frozen = self.ledger["definition"]["histories"][version]
            offset = frozen["offset"]
            for number, record in enumerate(draws, 1):
                metadata, full, sparse = generation.reproduce(version, number, offset)
                self.assertEqual(metadata["keep"], record["keep"])
                self.assertEqual(min(full), offset)
                self.assertEqual(
                    {e.path_id for e in sparse.values() if e.is_malicious},
                    set(metadata["keep"].values()),
                )
                self.assertEqual(
                    {i: e for i, e in full.items() if not e.is_malicious},
                    {i: e for i, e in sparse.items() if not e.is_malicious},
                )
                first = min(e.timestamp for i, e in full.items() if i not in sparse)
                self.assertLess(min(e.timestamp for e in sparse.values()), first)
                for seed in verify.SEEDS:
                    a = scores(record, seed, "full", full)
                    b = scores(record, seed, "sparse", sparse)
                    self.assertTrue(
                        all(a[i] == b[i] for i, e in sparse.items() if e.timestamp < first)
                    )
                    self.assertTrue(
                        any(a[i] != b[i] for i, e in sparse.items() if e.timestamp > first)
                    )

    def test_corrupt_order_is_rejected(self):
        history = self.ledger["definition"]["histories"]["v1"]
        data = self.ledger["draws"]["v1"][0]
        _, _, sparse = generation.reproduce("v1", 1, history["offset"])
        record = json.loads(json.dumps(data["sparse"]))
        record["seeds"]["42"]["orders"]["linkage_tgn"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Changed order"):
            list(verify.assess("v1", 1, "sparse", sparse, record, history))

    @unittest.skipUnless(os.environ.get("ATLAS_REPLICATION_CHECK") == "1", "optional model replay")
    def test_first_last_checkpoint_replays(self):
        if __package__:
            from . import replay
        else:
            import replay

        replay.torch.set_num_threads(1)
        replay.torch.set_num_interop_threads(1)
        archive = verify.HERE.parent / "atlas_decoder/results/ledger.json.gz"
        self.assertEqual(replay.sha(archive), replay.FROZEN)
        frozen = json.loads(gzip.decompress(archive.read_bytes()))
        with replay.threadpool_limits(limits=1):
            for version, draws in self.ledger["draws"].items():
                history = replay.History(version, frozen[version])
                self.assertEqual(history.frozen(), self.ledger["definition"]["histories"][version])
                for k in (50, 1):
                    self.assertEqual(history.draw(k), draws[k - 1])


if __name__ == "__main__":
    unittest.main()
