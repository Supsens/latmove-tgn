"""Independently replay the frozen multisite event and seed CSVs offline."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[1]
EVALUATION = ROOT / 'results_final_delivery/multisite_eval_v1'
FROZEN = ROOT / 'results_final_delivery/multisite_fit_v1'
EVAL_HASH = 'e3644ca3c1b48daaf466b1f580c36e1eb1c7819e32d169c6d2899b6c7bfa9c2a'
REGIMES = ('multi_source', 'lanl_only')
NEURAL = ('tgnn', 'no_neighbors')
SEEDS = (42, 43, 44)
ARMS = (*NEURAL, 'logistic', 'history_xgb', 'tgnn_xgb_stack', 'tree_only_stack')
ENDPOINTS = (
    ('guzu', 'project_new_synthetic_campaign', 'label'),
    ('rba', 'project_new_synthesized_single_service', 'label'),
    ('rba', 'project_new_synthesized_single_service', 'attack_ip_proxy'),
    ('unraveled_partial', 'retrospective_site_stage', 'label'),
    ('synthetic_time', 'known_publisher_temporal_test', 'label'),
)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked_file(path, expected):
    found = sha(path)
    if found != expected:
        raise ValueError(f'Unexpected file hash: {path.name}')
    return found


def checked_scores(s):
    if s.ndim != 1 or not len(s) or not np.isfinite(s).all() or np.any((s < 0) | (s > 1)):
        raise ValueError('Invalid probability vector')


def grouped_ap(y, s, positives):
    if positives in (0, len(y)):
        return None
    # Bin scores by exact value, then accumulate whole descending groups. This
    # does not rely on the evaluator's sorted-row implementation or tie order.
    _, bins = np.unique(s, return_inverse=True)
    cases = np.bincount(bins)[::-1]
    hits = np.bincount(bins, weights=y, minlength=len(cases)).astype(np.int64)[::-1]
    return float(np.dot(hits, np.cumsum(hits) / np.cumsum(cases)) / positives)


def event_metrics(y, s, cutoff, how):
    checked_scores(s)
    if y.shape != s.shape or not np.isin(y, (0, 1)).all() or not 0 <= cutoff <= 1:
        raise ValueError('Invalid labels or decision threshold')
    if how not in ('strict', 'inclusive'):
        raise ValueError('Invalid cutoff semantics')
    selected = s >= cutoff if how == 'inclusive' else s > cutoff
    n, p, alerts = len(y), int(y.sum()), int(selected.sum())
    hits = int(y[selected].sum())
    return dict(events=n, positives=p, average_precision=grouped_ap(y, s, p),
                matches=hits, misses=p-hits, unmatched=alerts-hits, alerts=alerts,
                recall=hits/p if p else None, precision=hits/alerts if alerts else None,
                queue_per_million=1e6*alerts/n, distinct_scores=len(np.unique(s)))


def verify_cutoff(s, rule):
    checked_scores(s)
    n = len(s)
    count = n // 1000  # Prespecified 1,000 alerts per million.
    edge = float(np.partition(s, n-count)[n-count]) if count else 1.0
    inclusive = int(np.count_nonzero(s >= edge))
    how = 'inclusive' if count and inclusive <= count else 'strict'
    actual = inclusive if how == 'inclusive' else int(np.count_nonzero(s > edge))
    expected = dict(configured_budget_per_million=1000, validation_event_count=n,
                    target_alert_count=count, achieved_alert_count=actual, threshold=edge,
                    threshold_semantics=how, achieved_validation_alerts_per_million=actual * 1e6 / n)
    if rule != expected:
        raise ValueError('Published cutoff differs from the locked validation order statistic')


def csv_bytes(rows):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode('utf-8')


def contrasts(ranking):
    key = {(r['cohort'], r['endpoint'], r['regime'], r['arm']): r for r in ranking}
    metrics = ('average_precision', 'matches', 'alerts', 'queue_per_million')
    out = []
    for cohort, grade, endpoint in ENDPOINTS:
        pairs = [('multi_vs_lanl_graph', 'multi_source', 'tgnn', 'lanl_only', 'tgnn')]
        for regime in REGIMES:
            pairs.extend([('stack_minus_base_tree', regime, 'tgnn_xgb_stack', regime, 'history_xgb'),
                          ('stack_minus_tree_only_calibrator', regime, 'tgnn_xgb_stack', regime, 'tree_only_stack')])
        for name, lr, la, rr, ra in pairs:
            left, right = key[cohort, endpoint, lr, la], key[cohort, endpoint, rr, ra]
            row = dict(cohort=cohort, grade=grade, endpoint=endpoint, contrast=name,
                       left_regime=lr, left_arm=la, right_regime=rr, right_arm=ra,
                       events=left['events'], positives=left['positives'])
            for field in metrics:
                a, b = left[field], right[field]
                row.update({f'left_{field}': a, f'right_{field}': b,
                            f'delta_{field}': None if a is None or b is None else a-b})
            out.append(row)
    return out


def build(out):
    if out.exists():
        raise FileExistsError(out)
    hashes = {}

    def verify(path, digest):
        hashes[str(path.relative_to(ROOT)).replace('\\', '/')] = checked_file(path, digest)

    eval_receipt = EVALUATION / 'receipt.json'
    verify(eval_receipt, EVAL_HASH)
    source = json.loads(eval_receipt.read_bytes())
    frozen_meta = FROZEN / 'freeze.json'
    verify(frozen_meta, source['freeze_sha256'])
    freeze = json.loads(frozen_meta.read_bytes())
    verify(ROOT / 'docs/superpowers/plans/2026-11-25-multisite-fit.md', source['policy_sha256'])
    if freeze['plan_sha256'] != source['policy_sha256'] or set(freeze['receipts']) != set(REGIMES):
        raise ValueError('Policy or training regimes differ')
    rules = {}
    for regime in REGIMES:
        meta_path = FROZEN / regime / 'receipt.json'
        verify(meta_path, freeze['receipts'][regime])
        meta = json.loads(meta_path.read_bytes())
        if meta['policy_sha256'] != freeze['plan_sha256'] or set(meta['rules']) != set(ARMS):
            raise ValueError('Training policy or arms differ')
        rules[regime] = meta['rules']
        v = FROZEN / regime / 'cutoff_validation.parquet'
        verify(v, meta['files'][v.name])
        validation = pl.read_parquet(v, columns=list(ARMS))
        for arm in ARMS:
            verify_cutoff(validation[arm].to_numpy(), rules[regime][arm])

    entries = [[f'{r}-{c}.parquet', r, c, g, e] for r in REGIMES for c, g, e in ENDPOINTS]
    files = {row[0] for row in entries} | {'ranking.csv', 'neural_seeds.csv'}
    if source['ledgers'] != entries or set(source['files']) != files:
        raise ValueError('Ledger set, order or endpoints differ')
    for name in sorted(files):
        verify(EVALUATION / name, source['files'][name])

    ranking, seeds, identities = [], [], {}
    for filename, regime, cohort, grade, endpoint in entries:
        f = pl.read_parquet(EVALUATION / filename)
        ids = f['event_id']
        if ids.null_count() or ids.n_unique() != len(f):
            raise ValueError('Non-unique evaluation identity')
        fields = ['event_id', endpoint] + (['timestamp'] if 'timestamp' in f else [])
        id_key = (cohort, endpoint)
        key = f.select(fields)
        if regime == REGIMES[0]:
            identities[id_key] = key
        elif not key.equals(identities[id_key]):
            raise ValueError('Regimes evaluated different identity or reference rows')
        y = f[endpoint].to_numpy()
        shared = dict(cohort=cohort, grade=grade, endpoint=endpoint, regime=regime)
        rows = []
        for arm in ARMS:
            s = f[arm].to_numpy()
            rule = rules[regime][arm]
            edge, how = rule['threshold'], rule['threshold_semantics']
            metrics = event_metrics(y, s, edge, how)
            if cohort == 'synthetic_time':
                flags = s >= edge if how == 'inclusive' else s > edge
                if not np.array_equal(flags, f[f'flag_{arm}'].to_numpy()):
                    raise ValueError('Retained decisions differ from the frozen cutoff')
            rows.append(dict(**shared, arm=arm, rank=None, **metrics))
        for row in rows:
            ap = row['average_precision']
            if ap is not None:
                row['rank'] = 1 + sum(other['average_precision'] > ap + 1e-12 for other in rows)
        ranking.extend(rows)
        for arm in NEURAL:
            for seed in SEEDS:
                s = f[f'{arm}_s{seed}'].to_numpy()
                checked_scores(s)
                seeds.append(dict(**shared, arm=arm, seed=seed, events=len(y), positives=int(y.sum()),
                                  average_precision=grouped_ap(y, s, int(y.sum()))))

    products = {'ranking.csv': csv_bytes(ranking), 'neural_seeds.csv': csv_bytes(seeds),
                'contrasts.csv': csv_bytes(contrasts(ranking))}
    for name in ('ranking.csv', 'neural_seeds.csv'):
        if products[name] != (EVALUATION / name).read_bytes():
            raise ValueError(f'Independent recomputation disagrees with frozen {name}')
    out.mkdir(parents=True, exist_ok=False)
    for name, data in products.items():
        (out / name).write_bytes(data)
    receipt = dict(schema='multisite-event-publication/v1', input_sha256=hashes,
                   verifier_sha256=sha(Path(__file__)), output_sha256={n: sha(out/n) for n in products},
                   verification={'byte_identical_frozen_csvs': ['ranking.csv', 'neural_seeds.csv'],
                                 'cutoff_rules_verified': len(REGIMES)*len(ARMS), 'endpoints': len(ENDPOINTS),
                                 'contrasts': 'Descriptive paired-population deltas (left minus right); no significance claims.'})
    (out / 'receipt.json').write_text(json.dumps(receipt, sort_keys=True, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    build(parser.parse_args().out)
