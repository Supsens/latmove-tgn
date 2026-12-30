import json

import numpy as np
import polars as pl
import pytest
import torch


def frame(rows):
    columns = ("timestamp", "source_host", "destination_host", "authentication_type", "logon_type", "success")
    return pl.DataFrame(rows, schema=list(columns), orient="row")


def events():
    return frame([(10, "x", "b", "Kerberos", "network", False),
                  (10, "b", "y", "NTLM", "network", True),
                  (11, "b", "z", "ntlm", "network", True),
                  (12, "w", "x", "?", "other", True)])


def test_past_incidence_only_direction_and_tied_groups():
    from results_final_delivery.supervised_temporal_shadow.network import Vocabulary, encode
    f = events()
    enc = encode(f, Vocabulary.fit(f[:2]))
    assert (enc.index[:2] == -1).all()
    np.testing.assert_array_equal(np.sort(enc.index[2, 0][enc.index[2, 0] >= 0]), [0, 1])
    assert (enc.index[2, 1] == -1).all()
    roles = {int(i): int(r) for i, r in zip(enc.index[2, 0], enc.role[2, 0]) if i >= 0}
    assert roles == {0: -1, 1: 1}
    assert enc.current[3, 0] == 1  # unseen authentication category


def test_checkpoint_and_cold_warmup_match_single_replay_without_labels(tmp_path):
    from results_final_delivery.supervised_temporal_shadow.network import (
        Vocabulary, TemporalNet, freeze_detector, load_detector, score_events)
    f = events()
    v = Vocabulary.fit(f[:2])
    torch.manual_seed(42)
    net = TemporalNet(v.width, True)
    freeze_detector(tmp_path, net, v, 0.4, "strict")
    detector = load_detector(tmp_path)
    full, flags = score_events(detector, f.with_columns(pl.lit(999).alias("label")))
    partial, _ = score_events(detector, f[2:], warmup=f[:2])
    np.testing.assert_allclose(partial, full[2:], rtol=1e-6)
    np.testing.assert_array_equal(flags, full > .4)
    reverse = pl.concat([f[:2].reverse(), f[2:]])
    reordered, _ = score_events(detector, reverse)
    np.testing.assert_allclose(reordered[[1, 0, 2, 3]], full, rtol=1e-6)
    renamed = f.with_columns(pl.col("source_host").str.to_uppercase(), pl.col("destination_host").str.to_uppercase())
    np.testing.assert_array_equal(score_events(detector, renamed)[0], full)
    with pytest.raises(ValueError):
        score_events(detector, f.reverse())
    with pytest.raises(ValueError):
        score_events(detector, f[1:], warmup=f[:1])
    metadata = json.loads((tmp_path / "model.json").read_text())
    assert metadata["model_sha256"]
    with (tmp_path / "weights.npz").open("ab") as out:
        out.write(b"changed")
    with pytest.raises(ValueError):
        load_detector(tmp_path)


def test_capped_history_independent_of_tie_permutation_and_graph_ablation():
    from results_final_delivery.supervised_temporal_shadow.network import (
        Vocabulary, TemporalNet, encode, predict)
    f = frame([(1, "a", str(i), str(i), "one", True) for i in range(6)]
              + [(2, "a", "z", "5", "one", True)])
    v = Vocabulary.fit(f)
    a, b = encode(f, v), encode(pl.concat([f[:6].reverse(), f[6:]]), v)
    assert (a.index[-1, 0] >= 0).sum() == 4
    torch.manual_seed(42)
    graph, ctrl = TemporalNet(v.width, True), TemporalNet(v.width, False)
    np.testing.assert_allclose(predict(graph, a, [6]), predict(graph, b, [6]), atol=1e-7)
    alone = encode(f[6:], v)
    np.testing.assert_allclose(predict(ctrl, a, [6]), predict(ctrl, alone, [0]), atol=1e-7)
    assert abs(float(predict(graph, a, [6])[0] - predict(graph, alone, [0])[0])) > 1e-6
