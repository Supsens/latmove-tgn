"""Loopback-only review workflow for a fixed, archived LANL TGN alert set."""

from __future__ import annotations

import hashlib
import io
import json
import math
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

import polars as pl
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

RUN_ID = "tgn-s42-b1000-64ec36fb7d"
_RUN = Path("artifacts/runs") / RUN_ID
_DATA = Path("data/processed/lanl")
_DATASET_HASH = "f087dcfa1e9a7a61f7378028e04f179186e9d9f574817353578632ace36c2d21"
_RUN_HASHES = {
    "manifest.json": "eddfec75951bbd66c8a92fab245fbf0fe739fb42b86bca461cf5d47fc88f6c66",
    "validation.json": "b0b841c7a3cfb7d245966946b392324eca1ee3b903e81bc216cbbd820df8a8e2",
    "scores.parquet": "c83711f88e4bd45f9c4c8e90f1ee0c33bc34b49f0a658499e873279c73ab5262",
    "alerts.parquet": "6e15d575fef09893a792c3891018d39583f1bb3c466cdaace506348849f87050",
    "validation_scores.parquet": "c9deead8cbe3bb8e5ee0c5a2d589ec10b53fbfbb4c36c237a3aab585565c848d",
}
_DATA_HASHES = {
    "subset_manifest.json": "77adc780f93e21ff31a44f028f7ccd78496b843abd7608f6baa62d8be63ad62d",
    "test.parquet": "195569129a161d4b4e0ff7f331faff139595f0c79a988e202de5ff15f92a3e58",
}
_ID_COLUMNS = ("event_id", "timestamp", "source", "destination")
_FEATURES = (
    "feature_pair_count", "feature_source_recency", "feature_destination_recency",
    "feature_source_fan_out", "feature_destination_fan_in", "feature_source_failure_rate",
    "feature_authentication_type_id", "feature_logon_type_id", "feature_self_loop",
    "feature_current_failure", "feature_pair_recency",
)
_TIMESTAMP_KIND = "lanl_elapsed_seconds"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS analyst_reviews (
    id INTEGER PRIMARY KEY,
    run_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    status TEXT NOT NULL CHECK (status IN ('in_review', 'benign', 'escalated')),
    note TEXT NOT NULL CHECK (length(note) BETWEEN 1 AND 1000),
    timestamp TEXT NOT NULL,
    UNIQUE (run_id, case_id, revision)
)
"""


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["in_review", "benign", "escalated"]
    note: Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1,
                                          max_length=1000)]
    expected_revision: int = Field(strict=True, ge=0, le=2**31 - 1)


def _verified_bytes(root: Path, relative: Path, digest: str) -> bytes:
    path = (root / relative).resolve(strict=True)
    path.relative_to(root)
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError(f"Archive fingerprint mismatch: {relative}")
    return content


def _eligible_scores(frame: pl.DataFrame) -> bool:
    return bool(frame.select(
        (pl.col("anomaly_score").is_finite() & pl.col("anomaly_score").is_between(0, 1))
        .fill_null(False).all()
    ).item())


def _archive(root: Path) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    root = root.resolve(strict=True)
    run = {name: _verified_bytes(root, _RUN / name, h) for name, h in _RUN_HASHES.items()}
    data = {name: _verified_bytes(root, _DATA / name, h) for name, h in _DATA_HASHES.items()}
    manifest = json.loads(run["manifest.json"])
    receipt = json.loads(run["validation.json"])
    prepared = json.loads(data["subset_manifest.json"])
    identity = {
        "run_id": RUN_ID, "model_name": "tgn", "seed": 42, "dataset_name": "lanl",
        "dataset_hash": _DATASET_HASH, "configured_alert_budget_per_million": 1_000,
    }
    if (
        any(manifest[key] != value for key, value in identity.items())
        or receipt["passed"] is not True
        or any(receipt["artifact_hashes"][n] != h for n, h in _RUN_HASHES.items()
               if n != "validation.json")
        or prepared["dataset_hash"] != _DATASET_HASH
        or prepared["event_id_hashes"] != manifest["split_event_id_hashes"]
        or prepared["split_counts"] != manifest["split_event_counts"]
        or tuple(prepared["feature_columns"]) != _FEATURES
        or prepared["parquet_hashes"]["test"] != _DATA_HASHES["test.parquet"]
    ):
        raise ValueError("Archived run or prepared data identity mismatch")

    target = manifest["target_validation_alert_count"]
    threshold = manifest["threshold"]
    semantics = manifest["threshold_semantics"]
    validation = pl.read_parquet(io.BytesIO(run["validation_scores.parquet"]))
    if (validation.height != manifest["validation_event_count"]
            or validation["event_id"].n_unique() != validation.height
            or not _eligible_scores(validation)
            or target != validation.height * 1_000 // 1_000_000
            or not 0 < target <= validation.height):
        raise ValueError("Invalid archived validation scores")
    cutoff = validation["anomaly_score"].sort(descending=True)[target - 1]
    inclusive_count = validation.filter(pl.col("anomaly_score") >= cutoff).height
    archived_operator = "inclusive" if inclusive_count <= target else "strict"
    if (threshold != cutoff or semantics != archived_operator
            or manifest["achieved_validation_alert_count"] != validation.filter(
                pl.col("anomaly_score") >= cutoff if semantics == "inclusive"
                else pl.col("anomaly_score") > cutoff
            ).height):
        raise ValueError("Archived validation threshold does not regenerate")

    common = (*_ID_COLUMNS, "anomaly_score", "threshold", "threshold_semantics",
              "configured_alert_budget_per_million", "run_id", "model_name", "model_version")
    scores = pl.read_parquet(io.BytesIO(run["scores.parquet"]), columns=[*common, "is_alert"])
    alerts = pl.read_parquet(io.BytesIO(run["alerts.parquet"]), columns=list(common))
    test = pl.read_parquet(io.BytesIO(data["test.parquet"]), columns=[
        "event_id", "timestamp", "source_host", "destination_host", *_FEATURES,
    ]).rename({"source_host": "source", "destination_host": "destination"})
    predicate = (pl.col("anomaly_score") >= threshold if semantics == "inclusive"
                 else pl.col("anomaly_score") > threshold)
    if (scores.height != manifest["event_count"]
            or scores.height != manifest["split_event_counts"]["test"]
            or scores["event_id"].n_unique() != scores.height
            or not _eligible_scores(scores)
            or not scores.select((
                (pl.col("run_id") == RUN_ID) & (pl.col("model_name") == "tgn")
                & (pl.col("model_version") == manifest["git_revision"])
                & (pl.col("threshold") == threshold) & (pl.col("threshold_semantics") == semantics)
                & (pl.col("configured_alert_budget_per_million") == 1_000)
                & (pl.col("is_alert") == predicate)
            ).fill_null(False).all()).item()
            or not test.select(_ID_COLUMNS).equals(scores.select(_ID_COLUMNS))
            or alerts.height != manifest["alert_count"]
            or not alerts.sort("event_id").equals(
                scores.filter(predicate).select(common).sort("event_id")
            )):
        raise ValueError("Archived test scores, events or alert membership do not match")

    cases = {}
    for row in alerts.join(test.select("event_id", *_FEATURES), on="event_id", validate="1:1").sort(
        ["timestamp", "event_id"]
    ).iter_rows(named=True):
        features = {name: float(row[name]) for name in _FEATURES}
        if not all(math.isfinite(value) for value in features.values()):
            raise ValueError("Archived causal inputs contain invalid numeric values")
        case_id = str(row["event_id"])
        cases[case_id] = {
            "id": case_id, "event_id": row["event_id"], "timestamp": row["timestamp"],
            "source": row["source"], "destination": row["destination"],
            "score": row["anomaly_score"], "threshold": threshold,
            "threshold_semantics": semantics, "timestamp_kind": _TIMESTAMP_KIND,
            "features": features,
        }
    provenance = {
        "run_id": RUN_ID, "model": "tgn", "dataset": "LANL", "dataset_hash": _DATASET_HASH,
        "seed": 42, "threshold": threshold, "threshold_semantics": semantics,
        "validation_alert_target_per_million": 1_000, "validation_event_count": validation.height,
        "alert_count": len(cases), "test_event_count": scores.height,
        "timestamp_kind": _TIMESTAMP_KIND, "scope": "Archived enriched LANL test alerts",
        "sources": [(_RUN / n).as_posix() for n in _RUN_HASHES]
        + [(_DATA / n).as_posix() for n in _DATA_HASHES],
        "feature_context": {
            "source": (_DATA / "test.parquet").as_posix(),
            "prepared_feature_version": prepared["feature_version"],
            "run_feature_version": manifest["feature_version"],
            "verified_exact_model_inputs": False,
            "description": "Archived prepared context joined by event identity. The score files "
                           "do not store exact input vectors; the feature versions differ.",
        },
    }
    return cases, provenance


def _loopback_origin(request: Request) -> None:
    origins = request.headers.getlist("origin")
    hosts = request.headers.getlist("host")
    scheme = request.scope["scheme"]
    if len(origins) == len(hosts) == 1 and scheme in {"http", "https"}:
        try:
            origin = urlsplit(origins[0])
            host = urlsplit("//" + hosts[0])
            default_port = 80 if scheme == "http" else 443
            if (
                request.client is not None and ip_address(request.client.host).is_loopback
                and origin.scheme == scheme
                and origin.hostname == host.hostname in {"localhost", "127.0.0.1", "::1"}
                and (origin.port or default_port) == (host.port or default_port)
                and not (origin.username or origin.password or origin.path
                         or origin.query or origin.fragment or "@" in origin.netloc)
                and not (host.path or host.query or host.fragment or "@" in host.netloc)
            ):
                return
        except ValueError:
            pass
    raise HTTPException(status_code=403, detail="Review requires a same-origin loopback request")


def _rows(db: sqlite3.Connection, case_id: str | None = None) -> list[dict[str, Any]]:
    sql = ("SELECT id, case_id, revision, status, note, timestamp FROM analyst_reviews "
           "WHERE run_id = ?")
    args = [RUN_ID]
    if case_id is not None:
        sql += " AND case_id = ?"
        args.append(case_id)
    return [dict(row) for row in db.execute(sql + " ORDER BY revision", args)]


def _read_reviews(db: Path, case_id: str | None = None) -> list[dict[str, Any]]:
    if not db.exists():
        return []
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as store:
        store.row_factory = sqlite3.Row
        if not store.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'analyst_reviews'"
        ).fetchone():
            return []
        return _rows(store, case_id)


def _case_view(case: dict[str, Any], latest: dict[str, Any], *, detail: bool) -> dict[str, Any]:
    return {
        **{key: value for key, value in case.items() if detail or key != "features"},
        "status": latest.get("status", "open"), "revision": latest.get("revision", 0),
    }


def create_analyst_router(root: Path, db: Path) -> APIRouter:
    """Serve pinned evidence and local reviews. The caller chooses a separate journal path."""
    router = APIRouter(prefix="/api/cases")
    db = db.resolve()

    def evidence() -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
        try:
            return _archive(root)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError,
                pl.exceptions.PolarsError) as exc:
            raise HTTPException(
                status_code=503, detail="Archived alert evidence unavailable"
            ) from exc

    def known_case(cases: dict[str, dict[str, Any]], case_id: str) -> dict[str, Any]:
        if case_id not in cases:
            raise HTTPException(status_code=404, detail="Unknown archived case")
        return cases[case_id]

    def history(case_id: str | None = None) -> list[dict[str, Any]]:
        try:
            return _read_reviews(db, case_id)
        except (OSError, sqlite3.Error) as exc:
            raise HTTPException(status_code=503, detail="Local review journal unavailable") from exc

    def detail(case: dict[str, Any], timeline: list[dict[str, Any]], provenance: dict[str, Any]):
        latest = timeline[-1] if timeline else {}
        return {"case": _case_view(case, latest, detail=True), "timeline": timeline,
                "provenance": provenance}

    @router.get("")
    def list_cases(response: Response):
        response.headers["Cache-Control"] = "no-store"
        cases, provenance = evidence()
        latest = {entry["case_id"]: entry for entry in history()}
        return {"cases": [_case_view(case, latest.get(case_id, {}), detail=False)
                          for case_id, case in cases.items()], "provenance": provenance}

    @router.get("/{case_id}")
    def get_case(case_id: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        cases, provenance = evidence()
        return detail(known_case(cases, case_id), history(case_id), provenance)

    @router.post("/{case_id}/review")
    def review_case(case_id: str, update: ReviewRequest, request: Request, response: Response):
        _loopback_origin(request)
        response.headers["Cache-Control"] = "no-store"
        cases, provenance = evidence()
        case = known_case(cases, case_id)
        try:
            db.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(db, timeout=5)) as store, store:
                store.row_factory = sqlite3.Row
                store.execute("BEGIN IMMEDIATE")
                store.execute(_SCHEMA)
                prior = _rows(store, case_id)
                revision = prior[-1]["revision"] if prior else 0
                if update.expected_revision != revision:
                    raise HTTPException(
                        status_code=409, detail="Case changed; reload before reviewing"
                    )
                store.execute(
                    "INSERT INTO analyst_reviews "
                    "(run_id, case_id, revision, status, note, timestamp) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (RUN_ID, case_id, revision + 1, update.status, update.note,
                     datetime.now(UTC).isoformat()),
                )
                timeline = _rows(store, case_id)
        except (OSError, sqlite3.Error) as exc:
            raise HTTPException(status_code=503, detail="Local review journal unavailable") from exc
        return detail(case, timeline, provenance)

    return router
