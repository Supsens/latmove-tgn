import json

import numpy as np
import pytest

from scripts import multisite_publication as pub


def test_tied_cutoff_and_ap_never_choose_part_of_tie():
    y = np.array([1, 0, 1, 0])
    scores = np.array([.8, .8, .2, .1])
    strict = pub.event_metrics(y, scores, .8, 'strict')
    inclusive = pub.event_metrics(y, scores, .8, 'inclusive')
    assert strict['alerts'] == 0 and strict['precision'] is None
    assert inclusive['alerts'] == 2 and inclusive['matches'] == 1 and inclusive['unmatched'] == 1
    assert inclusive['average_precision'] == pytest.approx((1 / 2 + 2 / 3) / 2)
    assert pub.event_metrics(np.ones(4), scores, .8, 'inclusive')['average_precision'] is None


def test_rejects_valid_count_but_wrong_order_statistic_cutoff():
    scores = np.r_[np.array([.9, .9]), np.zeros(998)]
    rule = dict(configured_budget_per_million=1000, validation_event_count=1000,
                target_alert_count=1, achieved_alert_count=0, threshold=.9,
                threshold_semantics='strict', achieved_validation_alerts_per_million=0.)
    pub.verify_cutoff(scores, rule)
    with pytest.raises(ValueError, match='cutoff'):
        pub.verify_cutoff(scores, dict(rule, threshold=.95))


def test_publication_replays_signed_ledgers_and_refuses_overwrite(tmp_path):
    out = tmp_path / 'release'
    pub.build(out)
    receipt = json.loads((out / 'receipt.json').read_text(encoding='utf-8'))
    for name in ('ranking.csv', 'neural_seeds.csv', 'contrasts.csv'):
        assert pub.sha(out / name) == receipt['output_sha256'][name]
    for name in ('ranking.csv', 'neural_seeds.csv'):
        assert (out / name).read_bytes() == (pub.EVALUATION / name).read_bytes()
    with pytest.raises(FileExistsError):
        pub.build(out)


def test_corrupted_ledger_is_rejected_before_decoding(tmp_path):
    ledger = tmp_path / 'test.parquet'
    ledger.write_bytes(b'wrong bytes')
    with pytest.raises(ValueError, match='hash'):
        pub.checked_file(ledger, '0' * 64)
