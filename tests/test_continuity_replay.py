"""Check offline numeric inference against the original frozen research heads."""
import csv
import io
import json
from zipfile import ZipFile

import numpy as np
import polars as pl
import pytest
import torch

from latmove_tgn.phase3 import candidates as c
from scripts import continuity_lanl as lanl
from scripts import continuity_model as cm
from scripts import continuity_replay as replay
from scripts import multisite_training as fit


@pytest.fixture(scope="module")
def models():
    torch.set_num_threads(2)
    bundle,vocab,_ = fit.restore(fit.OUT/"multi_source")
    return replay.FrozenModel(),bundle,vocab,cm.load_heads()


def measured_rows(name):
    if name == "synthetic":
        with (replay.ROOT/"data/scenarios/authchain-v2/authchain.csv").open(encoding="utf8") as stream:
            return [{**{k:r[k] for k in cm.FIELDS},"timestamp":int(r["timestamp"]),"success":r["success"]=="1"}
                    for r in csv.DictReader(stream) if int(r["timestamp"])>=147600]
    with ZipFile(lanl.ARCHIVE) as source:
        raw=source.read("dataset/test.parquet")
    assert lanl.digest(raw)==lanl.TEST_SHA
    return pl.read_parquet(io.BytesIO(raw),columns=list(cm.FIELDS)).filter(
        pl.col("timestamp")//c.SHIFT==lanl.START//c.SHIFT).with_columns(pl.col("event_id").cast(pl.String)).to_dicts()


@pytest.mark.parametrize("name,site",[("synthetic","authchain-v2"),("lanl","lanl")])
def test_all_scores_and_ranked_representatives_against_native(models,name,site):
    offline,bundle,vocab,heads = models
    rows=measured_rows(name)
    check_event_parity = []
    def compare(frame):
        native=fit.scored(bundle,vocab,frame)
        other=offline.event_scores(frame)
        for arm in ("history_xgb","tgnn"):
            np.testing.assert_array_equal(other[arm],native[arm])
        check_event_parity.append(len(frame))
        return other
    edges,paths,matrices,_=cm.prepare_with_scorer(rows,site,c.Policy(max_hops=2),compare)
    assert check_event_parity==[len(rows)]
    native=cm.score_heads(heads,matrices)
    shift=[edges[0].observed_at//c.SHIFT*c.SHIFT]
    for arm in cm.ARM_NAMES:
        actual=offline.trees[arm].predict(matrices[arm])
        np.testing.assert_array_equal(actual,native[arm])
        a=c.rank_candidates(edges,paths,actual,shift,50)
        b=c.rank_candidates(edges,paths,native[arm],shift,50)
        assert a==b


def test_replay_ties_boundaries_missing_accounts_and_input_validation(tmp_path,models):
    rows=[json.loads(line) for line in replay.EXAMPLE.read_bytes().splitlines()]
    def write(rows):
        path=tmp_path/"events.jsonl"
        path.write_text("\n".join(json.dumps(r) for r in rows))
        return path
    original=replay.replay(write(rows))
    assert original==replay.replay(write(list(reversed(rows))))
    assert original["shifts"][1]["candidates"]==0
    assert set(original["shifts"][0]["arms"])==set(cm.ARM_NAMES)
    for changes in ({"label":1},{"source_user":3},{"site":"other"},{"success":"false"},{"timestamp":True}):
        with pytest.raises(ValueError):
            replay.read_input(write([{**rows[0],**changes}]),"local")
    with pytest.raises(ValueError,match="Repeated event_id"):
        replay.read_input(write([rows[0],rows[0]]),"local")
    with pytest.raises(ValueError,match="predecessor"):
        replay.check_work([rows[0],dict(rows[0],source_host="relay-3",destination_host="host-x")]*1500)
