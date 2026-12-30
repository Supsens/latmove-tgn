"""The project-owned positive control must retain background and hide construction labels."""


def test_complete_future_stream_does_not_disclose_labels_or_raw_build_order():
    from scripts.blind_fixture_adapter import load

    events, _ = load()
    assert len(events) == 1255
    assert len({e["event_id"] for e in events}) == 1255
    assert all(
        set(e) == {"event_id", "timestamp", "source_host", "destination_host",
                   "authentication_type", "logon_type", "success"}
        and len(e["event_id"]) == 64 and not e["event_id"].startswith("ac-")
        and isinstance(e["success"], bool) for e in events
    )
    assert events[0]["timestamp"] == 147612
    assert events == sorted(events, key=lambda e: (e["timestamp"], e["event_id"]))
    assert (events[0]["source_host"], events[0]["destination_host"]) == ("WS-067", "DC-02")


def test_reference_preserves_order_and_reports_unsuccessful_final_attempts():
    from scripts.blind_fixture_adapter import load

    events, paths = load()
    index = {ev["event_id"]: ev for ev in events}
    assert len(paths) == 120
    assert sum(len(path["hops"]) for path in paths) == 408
    assert sum(all(hop["success"] for hop in path["hops"]) for path in paths) == 101
    example = next(path for path in paths if path["path_id"] == "dcom-p0000")
    assert [(e["start"], e["end"], e["source_host"], e["destination_host"]) for e in example["hops"]] == [
        (155552, 155552, "WS-006", "WS-012"),
        (155713, 155713, "WS-012", "WS-043"),
        (155808, 155808, "WS-043", "SRV-14"),
    ]
    for path in paths:
        for hop in path["hops"]:
            ev = index[hop["event_id"]]
            assert (ev["timestamp"], ev["source_host"], ev["destination_host"], ev["success"]) == (
                hop["start"], hop["source_host"], hop["destination_host"], hop["success"]
            )
