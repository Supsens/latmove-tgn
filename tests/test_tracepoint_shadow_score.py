"""Privacy, cohort and output contracts for the optional file-only shadow scorer."""

import hashlib
import json
import os
import shutil
import tempfile
from importlib import import_module
from pathlib import Path

import polars as pl
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cli():
    return import_module("scripts.tracepoint_shadow_score")


@pytest.fixture
def tmp_path():
    # Project root / pytest --basetemp can live under OneDrive. Exercise private outputs.
    with tempfile.TemporaryDirectory(prefix="shadow-test-") as folder:
        yield Path(folder)


def observation(n=1, **fields):
    return dict({
        "event_id": f"e-{n:016x}", "stream_id": "s-1000000000000001",
        "clock": "relative_s", "timestamp": 300 + n,
        "source_host": "h-1000000000000001", "destination_host": "h-b000000000000002",
        "authentication_type": "Kerberos", "logon_type": "Network", "success": True,
    }, **fields)


def write_inputs(tmp, rows):
    target = tmp / "events.jsonl"
    target.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return target


@pytest.mark.parametrize("rows", [
    [], [observation(timestamp=True)], [observation(timestamp=-1)],
    [observation(timestamp=2**63)], [observation(success=1)], [observation(attack=False)],
    [observation(account="alice@example.com")], [observation(source_host="machine.example")],
    [observation(authentication_type="alice@example.com")], [observation(event_id="John Smith")],
    [observation(clock="local")], [observation(1), observation(2, clock="unix_s")],
    [observation(1), observation(2, stream_id="s-2000000000000002")],
    [observation(1), observation(1)], [observation(2), observation(1)],
    [{k: v for k, v in observation().items() if k != "logon_type"}],
])
def test_invalid_streams_do_not_publish_or_echo_values(cli, tmp_path, rows, capsys):
    inp = write_inputs(tmp_path, rows)
    dest = tmp_path / "run"
    with pytest.raises(ValueError):
        cli.read_stream(inp)
    assert cli.main([str(inp), str(dest)]) != 0
    message = capsys.readouterr().err
    assert message and "model" not in message.lower() and "alice" not in message
    assert not dest.exists()
    assert set(tmp_path.iterdir()) == {inp}


def test_duplicate_json_keys_and_size_limits(cli, tmp_path):
    inp = tmp_path / "bad"
    inp.write_bytes(json.dumps(observation()).replace(
        '"success": true', '"success": false, "success": true').encode())
    with pytest.raises(ValueError, match="duplicate"):
        cli.read_stream(inp)
    with inp.open("wb") as f:
        f.truncate(cli.MAX_INPUT_BYTES + 1)
    with pytest.raises(ValueError, match="limit"):
        cli.read_stream(inp)
    inp.write_bytes(b" " * (cli.MAX_LINE_BYTES + 1))
    with pytest.raises(ValueError, match="limit"):
        cli.read_stream(inp)


def test_equal_timestamps_project_only_required_model_inputs(cli, tmp_path):
    inp = write_inputs(tmp_path, [observation(1), observation(2, timestamp=301)])
    event_ids, frame = cli.read_stream(inp)
    assert event_ids == ["e-0000000000000001", "e-0000000000000002"]
    assert set(frame.columns) == {"timestamp", "source_host", "destination_host",
                                  "authentication_type", "logon_type", "success"}
    assert frame["timestamp"].to_list() == [301, 301]


def test_no_clobber_empty_or_existing_output(cli, tmp_path):
    inp = write_inputs(tmp_path, [observation()])
    dest = tmp_path / "old"
    dest.mkdir()
    with pytest.raises((ValueError, FileExistsError)):
        cli.run(inp, dest)
    sentinel = dest / "keep"
    sentinel.write_bytes(b"user data")
    with pytest.raises((ValueError, FileExistsError)):
        cli.run(inp, dest)
    assert sentinel.read_bytes() == b"user data"


def test_bad_model_fails_without_publishing(cli, tmp_path):
    inp = write_inputs(tmp_path, [observation()])
    dest = tmp_path / "absent"
    assert cli.main([str(inp), str(dest), "--bundle", str(tmp_path / "absent-model")]) != 0
    assert set(tmp_path.iterdir()) == {inp}


@pytest.mark.parametrize("content", [b"\xff", b"\n", b"42\n", b"{\"bad\": NaN}\n"])
def test_malformed_lines_are_not_silently_skipped(cli, tmp_path, content):
    path = tmp_path / "bad"
    path.write_bytes(content)
    with pytest.raises(ValueError):
        cli.read_stream(path)


def test_refuses_network_paths_and_known_sync_destination(cli, tmp_path):
    with pytest.raises(ValueError):
        cli.read_stream(Path("//example.invalid/share/private.jsonl"))
    source = write_inputs(tmp_path, [observation()])
    synced = tmp_path / "OneDrive - Example"
    synced.mkdir()
    with pytest.raises(ValueError, match="sync"):
        cli.run(source, synced / "results")
    assert not any(synced.iterdir())


def test_output_matches_reference_frozen_cold_scores_without_identities(cli, tmp_path):
    from results_final_delivery.supervised_temporal_shadow import network

    rows = [observation(1), observation(2, timestamp=301, success=False), observation(3)]
    inp = write_inputs(tmp_path, rows)
    ref = pl.DataFrame(rows).drop("event_id", "clock", "stream_id")
    vocab = network.Vocabulary.fit(ref)
    bundle = tmp_path / "model"
    network.freeze_detector(bundle, network.TemporalNet(vocab.width, True), vocab, 0.55, "strict")
    frozen = network.load_detector(bundle)
    expected_scores, expected_flags = network.score_events(frozen, ref)
    dest = tmp_path / "new"
    assert cli.main([str(inp), str(dest), "--bundle", str(bundle)]) == 0
    results = [json.loads(s) for s in (dest / "scores.jsonl").read_text().splitlines()]
    assert [r["event_id"] for r in results] == [r["event_id"] for r in rows]
    assert [r["score"] for r in results] == pytest.approx(expected_scores)
    assert [r["flag"] for r in results] == list(expected_flags)
    assert all(set(r) == {"event_id", "score", "flag"} for r in results)
    summary = json.loads((dest / "summary.json").read_text())
    assert summary["events"] == 3
    assert summary["flags"] == sum(expected_flags)
    assert summary["model_sha256"] == frozen.metadata["model_sha256"]
    assert summary["model_metadata_sha256"] == hashlib.sha256(
        (bundle / "model.json").read_bytes()).hexdigest()
    assert summary["threshold"] == 0.55 and summary["threshold_semantics"] == "strict"
    assert summary["timestamp_groups"] == 2
    assert set(p.name for p in dest.iterdir()) == {"summary.json", "scores.jsonl"}
    assert all("h-100000" not in p.read_text() and "s-100000" not in p.read_text()
               for p in dest.iterdir())


def test_fresh_directory_publish_never_replaces_racing_empty_directory(cli, tmp_path):
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / "done").write_text("complete")
    raced = tmp_path / "raced"
    raced.mkdir()
    with pytest.raises(OSError):
        cli.publish_new(stage, raced)
    assert not any(raced.iterdir()) and (stage / "done").is_file()


def test_observed_demo_is_aggregate_only_and_requires_no_output(cli, tmp_path, capsys, monkeypatch):
    from results_final_delivery.supervised_temporal_shadow import network

    frame = pl.DataFrame([observation()]).drop("event_id", "stream_id", "clock")
    vocab = network.Vocabulary.fit(frame)
    bundle = tmp_path / "model"
    network.freeze_detector(bundle, network.TemporalNet(vocab.width, True), vocab, 0.5, "inclusive")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--demo", "--bundle", str(bundle)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["events"] == 96
    assert summary["purpose"] == "historical LANL training-slice replay; not incident validation"
    assert "event_id" not in summary and "scores" not in summary
    assert set(tmp_path.iterdir()) == {bundle}


def demo_projection(cli):
    # Read only these six model fields from the shipped historical training split.
    # No usernames, labels, event IDs or raw rows are printed or written.
    import pyarrow.parquet as pq

    archived = ROOT / "data/processed/lanl/train.parquet"
    expected_digest = "38b5833a82ebf96405b63435dadeef2c222265656d370a8ea21f2fefbd6a5f52"
    with archived.open("rb") as handle:
        assert hashlib.file_digest(handle, "sha256").hexdigest() == expected_digest
    batch = next(pq.ParquetFile(archived).iter_batches(
        batch_size=96, columns=list(cli.MODEL_COLUMNS))).to_pylist()
    host_ids, projected = {}, []
    for n, fields in enumerate(batch):
        for key in ("source_host", "destination_host"):
            fields[key] = host_ids.setdefault(fields[key], f"h-{len(host_ids):016x}")
        for key, options in (("authentication_type", cli.AUTH), ("logon_type", cli.LOGON)):
            fields[key] = fields[key] if fields[key] in options else "?"
        projected.append(observation(n, **fields))
    return projected


def test_public_demo_fixture_matches_archived_projection(cli):
    shipped = cli.PUBLIC_DEMO
    assert [json.loads(s) for s in shipped.read_text().splitlines()] == demo_projection(cli)


def test_default_checksum_rejects_threshold_only_edit(cli, tmp_path, monkeypatch):
    default = tmp_path / "default-model"
    shutil.copytree(cli.DEFAULT_BUNDLE, default)
    monkeypatch.setattr(cli, "DEFAULT_BUNDLE", default)
    meta = default / "model.json"
    contents = json.loads(meta.read_text())
    contents["threshold"] = 0.123456789
    meta.write_text(json.dumps(contents))
    assert cli.main(["--demo", "--bundle", str(default)]) != 0


@pytest.mark.skipif(os.environ.get("TRACEPOINT_ARCHIVED_SMOKE") != "1",
                    reason="optional historical replay with the released study checkpoint")
def test_released_checkpoint_on_archived_pseudonymous_observations(cli, tmp_path):
    projected = demo_projection(cli)
    source = write_inputs(tmp_path, projected)
    dest = tmp_path / "historical-smoke"
    assert cli.main([str(source), str(dest)]) == 0
    summary = json.loads((dest / "summary.json").read_text())
    assert summary["events"] == 96 and summary["timestamp_groups"] >= 1
    assert len((dest / "scores.jsonl").read_text().splitlines()) == 96
