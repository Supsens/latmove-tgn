import csv
import json
import pytest

from pathlib import Path


def test_separates_first_event_partial_reordered_and_exact():
    from .audit import reconstruct
    truth = [("1","2","3"), ("4","5","6"), ("7","8"), ("9","10","11")]
    pred = [("1","2"), ("6","5","4"), ("7","8"), ("10",)]
    d = reconstruct(truth, pred, set(str(i) for i in range(1,12)))
    assert (d["hit_paths"],d["covered_edges"],d["exact_paths"]) == (4,8,1)
    assert d["entry_in_paths"] == 3
    assert d["prefix2_at_start"] == 2
    assert d["prefix2_eligible"] == 4
    assert d["all_edges_in_union"] == 2


def test_fragments_do_not_form_an_ordered_prefix_and_singletons_are_ineligible():
    from .audit import reconstruct
    out = reconstruct([("1","2"),("3",)], [("1",),("2",)], {"1","2","3"})
    assert out["all_edges_in_union"]==1 and out["prefix2_at_start"]==0
    assert out["exact_paths"]==0 and out["prefix2_eligible"]==1
    with pytest.raises(ValueError):
        reconstruct([("1","2")],[("bogus",)],{"1","2"})


def test_fractional_archived_counts_must_have_an_integer_numerator():
    from .audit import count_from_rate
    assert count_from_rate(str(2/30),30) == 2
    with pytest.raises(ValueError):
        count_from_rate("0.025",30)


def test_published_coverage_does_not_impute_unretained_paths(tmp_path):
    from .audit import build
    target = tmp_path/"new"
    build(target)
    def read(name):
        with (target/name).open(newline="") as f: return list(csv.DictReader(f))
    cells, families, paired = (read(n) for n in ("seed_cells.csv","family_comparison.csv","paired_family.csv"))
    assert (len(cells),len(families),len(paired)) == (80,16,8)
    for c in cells:
        available = int(c["seed"]) <= 44
        assert bool(c["entry_in_paths"]) == available and bool(c["prefix2_at_start"]) == available
        assert c["true_paths"]=="30"
    for f in families:
        assert f["all_seed_path_replays"]=="150" and f["direct_path_replays"]=="90"
    assert json.loads((target/"receipt.json").read_bytes())["output_sha256"].keys() == {
        "seed_cells.csv","family_comparison.csv","paired_family.csv"}
    with pytest.raises(FileExistsError):
        build(target)
