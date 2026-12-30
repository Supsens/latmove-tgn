import numpy as np
import polars as pl

from research.guide_org_v1 import features as f


def row(
    incident,
    second,
    *,
    org="a",
    alert="A",
    device="d",
    category="A",
    grade="TruePositive",
    et="Machine",
    sid="NA",
):
    return dict(
        OrgId=org,
        IncidentId=incident,
        AlertId=alert,
        Timestamp=f"2024-01-01T00:00:{second:02d}.000Z",
        Category=category,
        DetectorId="1",
        EntityType=et,
        DeviceId=device,
        AccountSid=sid,
        IncidentGrade=grade,
    )


def test_neighbors_are_prior_local_and_label_free():
    rows = [
        row("i0", 0),
        row("i1", 5),
        row("i2", 5, device="q"),
        row("i3", 8, device="q"),
        row("i4", 9, org="b"),
        row("i5", 50, device="x"),
        row("i0", 55, category="LateralMovement"),
    ]
    df = pl.DataFrame(rows)
    obs = df.drop("IncidentGrade")
    a = f.build(obs)
    b = f.build(obs.reverse())
    np.testing.assert_array_equal(a.x, b.x)
    np.testing.assert_array_equal(a.h, b.h)
    ix = dict(zip(a.meta.incident, range(len(a.meta)), strict=True))
    assert a.mask[ix["i1"]].tolist() == [True, False]
    np.testing.assert_array_equal(a.h[ix["i1"], 0], a.x[ix["i0"]])
    assert not a.mask[ix["i4"]].any() and not a.meta.loc[ix["i0"], "lateral"]
    assert not a.mask[ix["i2"]].any() and a.mask[ix["i3"], 0]
    assert not a.mask[ix["i0"]].any()


def test_equal_second_cannot_create_a_link_and_later_attached_alerts_ignored():
    original = [row("a", 1), row("b", 1), row("c", 2)]
    obs = f.build(pl.DataFrame(original).drop("IncidentGrade"))
    assert obs.mask[:, 0].tolist() == [False, False, True]
    more = f.build(
        pl.DataFrame([*original, row("a", 30, category="LateralMovement")]).drop("IncidentGrade")
    )
    np.testing.assert_array_equal(obs.x, more.x)
    np.testing.assert_array_equal(obs.h, more.h)


def test_targets_require_single_recognized_grade_and_not_used_for_history():
    df = pl.DataFrame(
        [
            row("yes", 1),
            row("no", 2, grade="FalsePositive"),
            row("unknown", 3, grade=""),
            row("bad", 4, grade="TruePositive"),
            row("bad", 5, grade="FalsePositive"),
            row("other", 6, grade="Different"),
        ]
    )
    a = f.build(df.drop("IncidentGrade"))
    labels = f.targets(df.select("OrgId", "IncidentId", "IncidentGrade"), a.meta)
    assert dict(zip(a.meta.incident, labels, strict=True)) == {
        "yes": 1,
        "no": 0,
        "unknown": -1,
        "bad": -1,
        "other": -1,
    }
    assert a.mask[-1, 0]


def test_missing_sentinel_inferred_only_from_train_and_no_cross_org_ids():
    tr = next(str(i) for i in range(10000) if f.split_for(str(i)) == "train")
    te = next(str(i) for i in range(10000) if f.split_for(str(i)) == "test")
    rows = [
        row("a", 1, org=tr, device="999", et="File"),
        row("b", 2, org=tr, device="d"),
        row("c", 3, org=te, device="999"),
        row("d", 4, org=te, device="999"),
        row("e", 5, org=te, device="d"),
        row("f", 6, org=te, device="d"),
    ]
    a = f.build(pl.DataFrame(rows).drop("IncidentGrade"))
    ix = dict(zip(a.meta.incident, range(len(a.meta)), strict=True))
    assert not a.mask[ix["d"]].any() and not a.mask[ix["e"]].any() and a.mask[ix["f"], 0]


def test_two_relations_last_four_decay_and_cutoff_in_seconds():
    rows = [row(str(i), i, category=str(i)) for i in range(6)]
    rows += [
        row("0", 0, et="User", device="NA", sid="s"),
        row("5", 5, et="User", device="NA", sid="s"),
    ]
    rows += [dict(row("late", 5), Timestamp="2024-01-03T00:00:05Z")]
    a = f.build(pl.DataFrame(rows).drop("IncidentGrade"))
    assert a.mask[5].all() and not a.mask[6].any()
    np.testing.assert_equal(a.h[5, 1], a.x[0])
    w = np.exp((np.arange(1, 5) - 5) / 21600)
    np.testing.assert_allclose(a.h[5, 0], (w / w.sum()) @ a.x[1:5], rtol=1e-6)


def test_alert_tie_uses_first_string_id_and_never_accepts_grade_as_input():
    import pytest

    frame = pl.DataFrame(
        [row("i", 1, alert="2", category="LateralMovement"), row("i", 1, alert="10")]
    )
    assert not f.build(frame.drop("IncidentGrade")).meta.lateral.any()
    with pytest.raises(ValueError, match="never labels"):
        f.build(frame)
