"""The batch connector only submits explicit, anonymized fields to the local listener."""

import json

import pytest

from scripts.tracepoint_import import InputError, records


def test_explicit_event_ids_allow_replaying_same_file_without_new_alerts(tmp_path):
    path = tmp_path / "events.jsonl"
    evt = {"event_id": "edr-01", "timestamp": 1750000010, "source": "A", "destination": "B",
           "account": "user-pseudo", "protocol": "Kerberos", "outcome": "success"}
    path.write_text("\n" + json.dumps(evt) + "\n", encoding="utf-8-sig")
    assert list(records(path)) == [(2, evt)]
    assert list(records(path)) == [(2, evt)]


@pytest.mark.parametrize("extra", [{"password": "never-submit"}, {"event_id": ""},
                                   {"timestamp": "yesterday"}, {"outcome": "maybe"}])
def test_bad_rows_identified_without_echoing_submitted_values(tmp_path, extra):
    path = tmp_path / "events.jsonl"
    evt = {"event_id": "id", "timestamp": 1750000010, "source": "A", "destination": "B",
           "account": "user-pseudo", "protocol": "NTLM", "outcome": "success", **extra}
    path.write_text("\n" + json.dumps(evt), encoding="utf-8")
    with pytest.raises(InputError, match="line 2") as exc:
        list(records(path))
    assert "never-submit" not in str(exc.value)


def test_batch_groups_keep_original_equal_timestamps_and_preflight_order(tmp_path):
    from scripts.tracepoint_import import groups, run

    path = tmp_path / "multi.jsonl"
    def put(times):
        path.write_text("\n".join(json.dumps({"event_id": f"id-{i}", "timestamp": t,
                        "source": "ws", "destination": "app", "account": "p", "protocol": "NTLM",
                        "outcome": "success"}) for i, t in enumerate(times)), encoding="utf-8")

    put([12, 12, 13])
    batches = list(groups(path))
    assert [[e["timestamp"] for _, e in group] for group in batches] == [[12, 12], [13]]
    put([12, 13, 12])
    with pytest.raises(InputError, match="line 3"):
        run(path, 1, validate_only=True)
    put([12] * 513)
    with pytest.raises(InputError, match="512"):
        run(path, 1, validate_only=True)
