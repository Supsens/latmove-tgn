import gzip
from pathlib import Path

import pytest

from latmove_tgn.data.lanl_parser import (
    iter_auth_events,
    read_redteam_key_report,
    read_redteam_keys,
)

FIXTURES = Path("data/fixtures")


def test_auth_parser_uses_documented_columns() -> None:
    rows = list(iter_auth_events(FIXTURES / "auth_small.txt"))
    assert len(rows) == 6
    assert rows[0].event_id == 0
    assert rows[0].timestamp == 10
    assert rows[0].source_user == "U1@DOM1"
    assert rows[0].source_host == "C1"
    assert rows[0].destination_host == "C2"
    assert rows[0].authentication_type == "Kerberos"
    assert rows[0].logon_type == "Network"
    assert rows[0].success is True


def test_auth_parser_reads_gzip_without_expansion(tmp_path: Path) -> None:
    compressed = tmp_path / "auth.txt.gz"
    with gzip.open(compressed, "wt", newline="") as handle:
        handle.write((FIXTURES / "auth_small.txt").read_text(encoding="utf-8"))
    assert len(list(iter_auth_events(compressed))) == 6


def test_auth_parser_rejects_wrong_field_count(tmp_path: Path) -> None:
    malformed = tmp_path / "bad.txt"
    malformed.write_text("10,U1,C1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="exactly 9 fields"):
        list(iter_auth_events(malformed))


def test_auth_parser_ignores_non_logon_orientation(tmp_path: Path) -> None:
    logoff = tmp_path / "logoff.txt"
    logoff.write_text(
        "10,U1@D,U1@D,C1,C2,Kerberos,Network,LogOff,Success\n",
        encoding="utf-8",
    )
    assert list(iter_auth_events(logoff)) == []


def test_auth_parser_accepts_official_fail_result_token(tmp_path: Path) -> None:
    failed = tmp_path / "failed.txt"
    failed.write_text(
        "10,U1@D,U1@D,C1,C2,Kerberos,Network,LogOn,Fail\n",
        encoding="utf-8",
    )

    events = list(iter_auth_events(failed))

    assert len(events) == 1
    assert events[0].success is False


def test_redteam_key_has_all_four_fields() -> None:
    keys = read_redteam_keys(FIXTURES / "redteam_small.txt")
    assert (20, "U2@DOM1", "C2", "C3") in keys


def test_exact_duplicate_redteam_rows_are_deduplicated_and_reported(
    tmp_path: Path,
) -> None:
    redteam = tmp_path / "redteam.txt"
    redteam.write_text(
        "20,U2@DOM1,C2,C3\n20,U2@DOM1,C2,C3\n",
        encoding="utf-8",
    )

    report = read_redteam_key_report(redteam)

    assert report.keys == frozenset({(20, "U2@DOM1", "C2", "C3")})
    assert report.raw_row_count == 2
    assert report.unique_key_count == 1
    assert report.duplicate_row_count == 1
