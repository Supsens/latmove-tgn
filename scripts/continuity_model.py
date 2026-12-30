"""Shared label-free two-hop authentication features and frozen scoring."""
from itertools import groupby
from pathlib import Path

import numpy as np
import polars as pl

from latmove_tgn.phase3 import candidates as c
from scripts import continuity_features as original

ARM_NAMES = ("history", "graph", "agreement", "continuity")
MODEL_DIR = original.ROOT / "artifacts/continuity-edition"
FIELDS = (*original.CHANNELS, "source_user")
WINDOW = 1800
MISSING = {"", "?", "-", "unknown", "none", "null", "n/a"}
BASE = ("log_gap", "first_rarity", "second_rarity", "first_history", "second_history")
GRAPH = (*BASE, "first_graph", "second_graph")
AGREEMENT = (*GRAPH, "account_observed", "account_equal", "auth_observed", "auth_equal",
             "logon_observed", "logon_equal")
FEATURE_NAMES = dict(history=BASE, graph=GRAPH, agreement=AGREEMENT,
                     continuity=(*AGREEMENT, "prior_arrival_at_start", "prior_departure_at_start",
                                 "prior_arrival_at_relay", "prior_departure_at_relay",
                                 "first_at_latest_account_arrival_time"))


def token(raw):
    value = str(raw).strip().casefold() if raw is not None else ""
    return None if value in MISSING else value


def account(raw):
    """Normalize domain-qualified identities without merging distinct domains."""
    value = token(raw)
    if value is None:
        return None
    if "\\" in value:
        domain, user = value.split("\\", 1)
    elif "@" in value:
        user, domain = value.rsplit("@", 1)
    else:
        return value
    return f"{user}@{domain}" if token(user) and token(domain) else None


def prior_context(edges, users):
    """Most recent successful remote arrival/departure, strictly before each group."""
    arrivals, departures = {}, {}
    result = np.full((len(edges), 2), -1, dtype=np.int64)
    for _, group in groupby(range(len(edges)), key=lambda i: edges[i].observed_at):
        indices = list(group)
        for i in indices:
            key = (users[i], edges[i].source)
            result[i] = arrivals.get(key, -1), departures.get(key, -1)
        for i in indices:
            e = edges[i]
            if users[i] and e.eligible:
                arrivals[users[i], e.target] = e.observed_at
                departures[users[i], e.source] = e.observed_at
    return result


def aligned_matrices(edges, paths, ordered_rows, rarity, history, graph):
    """Rows, edges and upstream scores must share chronological order and site."""
    if len(edges) != len(ordered_rows) or any(a.observed_at > b.observed_at for a, b in zip(edges, edges[1:])):
        raise ValueError("Expected chronologically aligned telemetry")
    base, augmented = original.features(edges, paths, rarity, history, graph)
    a, b = np.asarray([p.indices for p in paths], dtype=int).reshape(-1, 2).T
    users = [account(row.get("source_user")) for row in ordered_rows]
    columns = []
    for values in (users, [token(r.get("authentication_type")) for r in ordered_rows],
                   [token(r.get("logon_type")) for r in ordered_rows]):
        encoded = np.asarray(values, dtype=object)
        observed = (encoded[a] != None) & (encoded[b] != None)  # noqa: E711
        columns.extend([observed, observed & (encoded[a] == encoded[b])])
    agreement = np.column_stack([augmented, *columns]).astype(np.float32)
    times = np.array([e.observed_at for e in edges], dtype=np.int64)
    prior = prior_context(edges, users)
    recent = (prior >= 0) & ((times[:, None] - prior) <= WINDOW)
    latest = columns[1] & recent[b, 0] & (prior[b, 0] == times[a])
    full = np.column_stack((agreement, recent[a], recent[b], latest)).astype(np.float32)
    return dict(history=base, graph=augmented, agreement=agreement, continuity=full)


def prepare_with_scorer(rows, site, policy, event_scorer):
    telemetry = []
    for row in rows:
        item = {field: row.get(field) for field in FIELDS}
        item.update(event_id=original.atomic_id(site, str(row["event_id"])), timestamp=int(row["timestamp"]),
                    success={"true": True, "false": False, "1": True, "0": False}[str(row["success"]).lower()])
        telemetry.append(item)
    telemetry.sort(key=lambda r: (r["timestamp"], r["event_id"]))
    edges = [c.Edge(site, r["event_id"], r["source_host"], r["destination_host"], r["timestamp"], r["timestamp"],
                    "auth_success" if r["success"] else "auth_failure") for r in telemetry]
    preds = event_scorer(pl.DataFrame(telemetry).select(original.CHANNELS))
    paths = c.propose(edges, policy).paths
    matrices = aligned_matrices(edges, paths, telemetry, c.rarity_scores(edges), preds["history_xgb"], preds["tgnn"])
    keys = [tuple(edges[i].event_id for i in p.indices) for p in paths]
    return edges, paths, matrices, keys


def prepare(rows, site, policy, models, vocab):
    from scripts.multisite_training import scored
    return prepare_with_scorer(rows, site, policy, lambda frame: scored(models, vocab, frame))


def load_heads(model_dir=None):
    from xgboost import XGBClassifier
    heads = {}
    for arm in ARM_NAMES:
        head = XGBClassifier()
        head.load_model(Path(model_dir or MODEL_DIR) / f"{arm}.ubj")
        head.set_params(n_jobs=1)
        heads[arm] = head
    return heads


def score_heads(heads, matrices):
    return {arm: head.predict_proba(matrices[arm])[:, 1] if len(matrices[arm]) else np.empty(0, dtype=np.float32)
            for arm, head in heads.items()}

