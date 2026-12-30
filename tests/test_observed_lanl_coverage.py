import gzip
import io

import polars as pl
import pytest

from scripts import observed_lanl_coverage as audit


def row(t, source, dest, orientation="LogOn", outcome="Success"):
    return f"{t},u,u,{source},{dest},NTLM,Network,{orientation},{outcome}\n".encode()


def test_order_direction_no_cycles_ties_and_original_ordinals():
    data = b"".join(
        [
            row(1, "D", "B", "LogOff"),
            row(2, "A", "B"),
            row(3, "C", "B"),
            row(4, "B", "B"),
            row(5, "A", "B", outcome="Fail"),
            row(6, "A", "B"),
            row(6, "B", "C"),
        ]
    )
    assert b"".join(audit.blocks(io.BytesIO(data), 7)) == data
    logs = audit.decoded(data, 17)
    count, candidates = audit.predecessors(logs, logs.row(-1, named=True))
    assert count == 2
    assert candidates["event_id"].to_list() == [17]
    assert logs["event_id"][-1] == 22
    audit.reconcile(logs.head(1), logs)
    with pytest.raises(ValueError, match="do not reconcile"):
        audit.reconcile(logs.head(1).with_columns(pl.lit("wrong").alias("source_host")), logs)


def test_interval_bracketing_and_inclusive_end(tmp_path, monkeypatch):
    raw = tmp_path / "tiny.gz"
    with gzip.open(raw, "wb") as file:
        file.write(b"".join(row(t, "A", "B") for t in range(1, 7)))
    # Tiny records may all occupy the same chunk. Force realistic chunk boundaries.
    block_reader = audit.blocks
    monkeypatch.setattr(audit, "blocks", lambda handle: block_reader(handle, 30))
    parts = audit.extract(raw, {3: 4}, tmp_path / "parsed")
    assert pl.read_parquet(parts[3])["event_id"].to_list() == [2, 3]
    with pytest.raises(ValueError, match="bracket"):
        audit.extract(raw, {3: 99}, tmp_path / "incomplete")
