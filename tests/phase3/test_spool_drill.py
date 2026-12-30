from scripts.phase3_spool_drill import synthetic_rows


def test_stream_has_64_hosts_12_bursts_unique_ids_and_1800_event_seconds():
    rows=list(synthetic_rows(18000))
    assert len({r["event_id"] for r in rows})==18000
    assert len({r[k] for r in rows for k in ("source","destination")})==64
    assert sum(r["outcome"]=="failure" for r in rows)==36
    assert rows[-1]["timestamp"]-rows[0]["timestamp"]==1799
