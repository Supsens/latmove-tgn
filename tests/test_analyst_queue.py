import importlib
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = Path("artifacts/runs/tgn-s42-b1000-64ec36fb7d")
PREPARED = Path("data/processed/lanl")
FIRST = "/api/cases/12428700"
BASE_URL = "http://127.0.0.1:8024"
ORIGIN = {"Origin": BASE_URL}


def client_for(root, db):
    try:
        factory = importlib.import_module("scripts.analyst_queue").create_analyst_router
    except ModuleNotFoundError as exc:
        if exc.name == "scripts.analyst_queue":
            pytest.fail("The analyst queue router is not implemented yet")
        raise
    app = FastAPI()
    app.include_router(factory(root, db))
    return TestClient(app, base_url=BASE_URL, client=("127.0.0.1", 53001))


def test_exact_archive_cases_and_whitelisted_features_without_ground_truth(tmp_path):
    with client_for(ROOT, tmp_path / "reviews.sqlite") as client:
        listing = client.get("/api/cases")
        assert listing.status_code == 200
        body = listing.json()
        assert [case["id"] for case in body["cases"]] == [
            "12428700", "12478350", "12820800", "13168740", "13232430", "13438830", "14662080",
        ]
        provenance = body["provenance"]
        assert provenance["run_id"] == "tgn-s42-b1000-64ec36fb7d"
        assert provenance["threshold"] == 0.9999969601631165
        assert provenance["threshold_semantics"] == "inclusive"
        assert provenance["test_event_count"] == 100_700
        assert provenance["validation_alert_target_per_million"] == 1000
        assert provenance["timestamp_kind"] == "lanl_elapsed_seconds"
        context = provenance["feature_context"]
        assert context["verified_exact_model_inputs"] is False
        assert context["prepared_feature_version"] == "causal-case-control-v2"
        assert context["run_feature_version"] == "causal-case-control-v3"
        detail = client.get(FIRST).json()
        case = detail["case"]
        assert case["source"] == "C1737" and case["destination"] == "C2106"
        assert case["score"] == 0.9999995827674866 and case["timestamp"] == 149856
        assert case["event_id"] == 12428700 and case["status"] == "open" and case["revision"] == 0
        assert case["features"]["feature_pair_count"] == 3.0
        assert case["features"]["feature_pair_recency"] == 1149.0
        assert len(case["features"]) == 11
        assert not {"label", "true_label", "is_attack", "source_user"}.intersection(case)
        assert detail["timeline"] == []
        assert client.get("/api/cases/999").status_code == 404


def test_same_origin_review_persists_append_only_timeline_and_rejects_stale_revision(tmp_path):
    db = tmp_path / "reviews.sqlite"
    with client_for(ROOT, db) as client:
        first = client.post(FIRST + "/review", headers=ORIGIN, json={
            "status": "in_review", "note": "Checking destination history", "expected_revision": 0,
        })
        assert first.status_code == 200
        assert first.json()["case"]["revision"] == 1
        assert client.post(FIRST + "/review", headers=ORIGIN, json={
            "status": "escalated", "note": "Stale tab", "expected_revision": 0,
        }).status_code == 409
    with client_for(ROOT, db) as client:
        assert client.get(FIRST).json()["case"]["status"] == "in_review"
        later = client.post(FIRST + "/review", headers=ORIGIN, json={
            "status": "benign", "note": "Reviewed against routine administration",
            "expected_revision": 1,
        }).json()
        assert later["case"]["status"] == "benign"
        assert later["case"]["revision"] == 2
        assert [(row["revision"], row["status"], row["note"]) for row in later["timeline"]] == [
            (1, "in_review", "Checking destination history"),
            (2, "benign", "Reviewed against routine administration"),
        ]


@pytest.mark.parametrize("headers", [
    {}, {"Origin": "http://example.invalid"}, {"Origin": "http://127.0.0.1:8025"},
    {"Origin": "http://example.invalid", "Host": "example.invalid"},
])
def test_untrusted_origins_cannot_write_notes(tmp_path, headers):
    db = tmp_path / "reviews.sqlite"
    with client_for(ROOT, db) as client:
        reply = client.post(FIRST + "/review", headers=headers, json={
            "status": "escalated", "note": "Untrusted", "expected_revision": 0,
        })
        assert reply.status_code == 403
        assert client.get(FIRST).json()["timeline"] == []
        assert not db.exists()


@pytest.mark.parametrize("status,note", [
    ("open", "Not an allowed review"), ("benign", "  \n  "), ("in_review", "x" * 1001),
])
def test_invalid_review_does_not_record_a_note(tmp_path, status, note):
    with client_for(ROOT, tmp_path / "reviews.sqlite") as client:
        assert client.post(FIRST + "/review", headers=ORIGIN, json={
            "status": status, "note": note, "expected_revision": 0,
        }).status_code == 422
        assert client.get(FIRST).json()["timeline"] == []


def test_missing_or_changed_artifact_fails_closed(tmp_path):
    root = tmp_path / "project"
    db = tmp_path / "reviews.sqlite"
    files = (
        ARCHIVE / "manifest.json", ARCHIVE / "validation.json", ARCHIVE / "scores.parquet",
        ARCHIVE / "alerts.parquet", ARCHIVE / "validation_scores.parquet",
        PREPARED / "subset_manifest.json", PREPARED / "test.parquet",
    )
    for relative in files:
        dest = root / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, dest)
    with client_for(root, db) as client:
        assert client.get("/api/cases").status_code == 200
        with (root / ARCHIVE / "alerts.parquet").open("ab") as changed:
            changed.write(b"changed")
        assert client.get("/api/cases").status_code == 503
        shutil.copyfile(ROOT / ARCHIVE / "alerts.parquet", root / ARCHIVE / "alerts.parquet")
        (root / PREPARED / "test.parquet").unlink()
        assert client.post(FIRST + "/review", headers=ORIGIN, json={
            "status": "benign", "note": "Should not be persisted", "expected_revision": 0,
        }).status_code == 503
        assert not db.exists()


def test_concurrent_reviews_at_same_revision_cannot_overwrite_each_other(tmp_path):
    with client_for(ROOT, tmp_path / "reviews.sqlite") as client:
        def submit(note):
            return client.post(FIRST + "/review", headers=ORIGIN, json={
                "status": "in_review", "note": note, "expected_revision": 0,
            }).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(submit, ("First tab", "Second tab"))) == [200, 409]
        assert len(client.get(FIRST).json()["timeline"]) == 1
