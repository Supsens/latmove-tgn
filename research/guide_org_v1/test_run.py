import numpy as np
import polars as pl
import pytest

from research.guide_org_v1 import run
from research.guide_org_v1.features import split_for


def test_blind_scores_precede_first_access_to_test_grades(tmp_path, monkeypatch):
    sites = {
        s: next(str(i) for i in range(500) if split_for(str(i)) == s)
        for s in ("train", "validation", "test")
    }
    rows = []
    for org in sites.values():
        for i, g in enumerate(["TruePositive", "FalsePositive", ""]):
            rows.append(
                dict(
                    OrgId=org,
                    IncidentId=str(i),
                    AlertId=str(i),
                    Timestamp=f"2024-01-01T00:00:0{i}Z",
                    EntityType="Machine",
                    DeviceId="h",
                    AccountSid="",
                    DetectorId="0",
                    Category="Other",
                    IncidentGrade=g,
                )
            )
    src = tmp_path / "test.parquet"
    pl.DataFrame(rows).write_parquet(src)
    work = tmp_path / "work"
    out = tmp_path / "out"
    calls = []
    original = run.read_grades

    def guarded(source, orgs):
        if sites["test"] in orgs:
            assert (work / "predictions.parquet").is_file()
            assert (work / "prediction-lock.json").is_file()
            calls.append("test")
        else:
            calls.append("development")
        return original(source, orgs)

    def fake(x, h, mask, tr, va, te, yt, yv, *, seed, out_dir):
        assert len(tr) == len(va) == 2 and len(te) == 3 and list(yt) == [1, 0]
        calls.append("predict")
        return {arm: np.array([0.8, 0.3, 0.5]) for arm in run.ARMS}, {}

    monkeypatch.setattr(run, "fit_predict", fake)
    monkeypatch.setattr(run, "read_grades", guarded)
    run.execute(src, {"row_count": 9}, work, out, report=False)
    assert calls == ["development", "predict", "test"]
    assert pl.read_csv(out / "comparison.csv")["incidents"].to_list() == [2] * 5
    assert pl.read_parquet(work / "predictions.parquet").height == 3
    with pytest.raises(FileExistsError):
        run.execute(src, {"row_count": 9}, work, out, report=False)


def test_detect_changed_prediction_ledger(tmp_path):
    lock = {"predictions_sha256": "000"}
    ledger = tmp_path / "predictions.parquet"
    ledger.write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash"):
        run.verify_ledger(ledger, lock)
