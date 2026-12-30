"""Exercise the optional publication audit with generated data only."""

import hashlib
import json
import xml.etree.ElementTree as ET

import numpy as np
import polars as pl
import pytest

from research.guide_kev_v1 import prepare
from research.guide_kev_v1.evaluation import NEW_ARMS, evaluate_followup
from research.guide_org_v1.features import split_for
from research.guide_org_v1.run import ARMS


def put(path, obj):
    path.write_text(json.dumps(obj), encoding="utf-8")


def get(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def published(tmp_path, monkeypatch):
    source = tmp_path / "synthetic.parquet"
    out, work, archived, prior = (tmp_path / n for n in ("out", "work", "archived", "prior"))
    for directory in (work, archived, prior):
        directory.mkdir()
    site = next(str(i) for i in range(100) if split_for(str(i)) == "test")
    pl.DataFrame(
        {
            "OrgId": [site] * 8,
            "IncidentId": list("abcdefcf"),
            "IncidentGrade": [
                "TruePositive",
                "FalsePositive",
                "TruePositive",
                "BenignPositive",
                "",
                "TruePositive",
                "  TruePositive ",
                "BenignPositive",
            ],
        }
    ).write_parquet(source)
    monkeypatch.setattr(prepare, "SOURCE", source)
    monkeypatch.setattr(prepare, "SOURCE_HASH", sha(source))
    monkeypatch.setattr(prepare, "BASELINE", prior)
    ledger = pl.DataFrame(
        {
            "org": [site] * 6,
            "incident": list("abcdef"),
            "decision_time": list(range(6)),
            "lateral": [False] * 6,
        }
    )
    baseline_file = archived / "predictions.parquet"
    ledger.with_columns(pl.lit(0.5).alias(a) for a in ARMS).write_parquet(baseline_file)
    old = dict(
        input_sha256=sha(source), predictions_sha256=sha(baseline_file), observations_scored=6
    )
    put(archived / "prediction-lock.json", old)
    put(prior / "receipt.json", {**old, "work_directory": str(archived)})
    new_file = work / "predictions.parquet"
    ledger.with_columns(
        pl.Series(a, [0.8, 0.9, 0.2, 0.8, 1, 1]) if a == "kev_lanl_head" else pl.lit(0.5).alias(a)
        for a in NEW_ARMS
    ).reverse().write_parquet(new_file)
    lock_file = work / "prediction-lock.json"
    lock = dict(
        input_sha256=sha(source),
        predictions_sha256=sha(new_file),
        observations_scored=6,
        baseline_predictions_sha256=sha(baseline_file),
        primary_arm="kev_lanl_head",
    )
    put(lock_file, lock)
    evaluate_followup(source, prior, new_file, lock_file, out)
    put(
        out / "receipt.json",
        {"lock": lock, "fit_directory": str(work), "fit": {"primary_arm": "kev_lanl_head"}},
    )
    return out, work, archived


def test_step_curve_credits_whole_tie_group_and_uses_right_endpoint_precision():
    from research.guide_kev_v1.audit import step_curve

    # First (negative-only) group adds zero area; the middle two scores tie.
    y = np.array([0, 0, 1, 1])
    s = np.array([0.9, 0.8, 0.8, 0.2])
    r, p, ap = step_curve(y, s)
    np.testing.assert_array_equal(r, [0, 0, 0.5, 1])
    np.testing.assert_allclose(p, [1, 0, 1 / 3, 1 / 2])
    assert ap == pytest.approx(5 / 12)
    assert step_curve(y[::-1], s[::-1])[-1] == ap


def test_real_publication_format_reproduces_each_arm_and_accessible_svg(published):
    from research.guide_kev_v1.audit import audit_published

    out, _, _ = published
    audit = audit_published(out)
    assert get(out / "ap-audit.json") == audit
    assert audit["incidents"] == 4 and audit["positives"] == 2 and audit["observations"] == 6
    assert set(audit["arms"]) == {*NEW_ARMS, *ARMS}
    assert audit["arms"]["kev_lanl_head"]["recomputed_ap"] == pytest.approx(5 / 12)
    assert audit["max_abs_difference"] <= 1e-12
    svg = ET.parse(out / "precision-recall.svg").getroot()
    ns = "{http://www.w3.org/2000/svg}"
    assert svg.attrib["role"] == "img"
    assert {"title", "desc"} <= {
        item.tag.removeprefix(ns)
        for item in svg
        if item.get("id") in svg.attrib["aria-labelledby"].split()
    }
    words = " ".join(svg.itertext()).lower()
    assert all(
        t in words for t in ("lanl", "exact", "archived", "prevalence", "precision", "recall")
    )


@pytest.mark.parametrize("corrupt", ["baseline lock", "followup bytes", "source pin"])
def test_integrity_precedes_any_grade_access(published, monkeypatch, corrupt):
    from research.guide_kev_v1.audit import audit_published

    out, work, archived = published
    if corrupt == "baseline lock":
        path = archived / "prediction-lock.json"
        put(path, {**get(path), "predictions_sha256": "0" * 64})
    elif corrupt == "followup bytes":
        (work / "predictions.parquet").write_bytes(b"not a parquet")
    else:
        monkeypatch.setattr(prepare, "SOURCE_HASH", "0" * 64)
    # The grade reader's I/O is the side effect that must not occur.
    def forbid_read(*args, **kwargs):
        pytest.fail("Attempted grade access before the integrity checks succeeded")

    monkeypatch.setattr(pl, "scan_parquet", forbid_read)
    with pytest.raises(ValueError, match=r"(?i)hash|fingerprint"):
        audit_published(out)
    assert not (out / "ap-audit.json").exists()


@pytest.mark.parametrize(
    "fault",
    [
        "new key",
        "dropped observed",
        "duplicate",
        "extra table arm",
        "missing table arm",
        "published AP",
    ],
)
def test_reject_partial_extra_rows_and_incorrect_published_metrics(published, fault):
    from research.guide_kev_v1.audit import audit_published

    out, work, _ = published
    if fault in ("new key", "dropped observed", "duplicate"):
        path = work / "predictions.parquet"
        frame = pl.read_parquet(path)
        if fault == "new key":
            frame = frame.with_columns(incident=pl.col("incident").replace("f", "rogue"))
        elif fault == "dropped observed":
            frame = frame.filter(pl.col("incident") != "e")
        else:
            frame = frame.with_columns(incident=pl.col("incident").replace("f", "a"))
        frame.write_parquet(path)
        lock_file = work / "prediction-lock.json"
        lock = {**get(lock_file), "predictions_sha256": sha(path)}
        put(lock_file, lock)
        put(out / "receipt.json", {**get(out / "receipt.json"), "lock": lock})
        put(
            out / "evaluation.json",
            {**get(out / "evaluation.json"), "predictions_sha256": sha(path)},
        )
    else:
        path = out / "comparison.csv"
        frame = pl.read_csv(path)
        if fault == "extra table arm":
            frame = pl.concat([frame, frame.head(1).with_columns(arm=pl.lit("bonus"))])
        elif fault == "missing table arm":
            frame = frame.slice(1)
        else:
            frame = frame.with_columns(ap=pl.col("ap") + 0.001)
        frame.write_csv(path)
    with pytest.raises(ValueError):
        audit_published(out)
    assert not (out / "ap-audit.json").exists()
    assert not (out / "precision-recall.svg").exists()
