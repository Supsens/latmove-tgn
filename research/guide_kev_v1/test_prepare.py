import numpy as np
import polars as pl
import pytest

from research.guide_kev_v1 import prepare
from research.guide_org_v1.features import build


def test_feature_equivalence_aliases_and_later_evidence():
    a = dict(
        OrgId="private_org",
        IncidentId="private_a",
        AlertId="x",
        Category="Malware",
        EntityType="Machine",
        DetectorId="755",
        DeviceId="private_device",
        AccountSid="",
        Timestamp="2024-01-01T12:00:00Z",
    )
    data = pl.DataFrame(
        [
            a,
            dict(a, IncidentId="private_b", DeviceId="private_other"),
            dict(a, AlertId="z", Category="LateralMovement", Timestamp="2024-01-01T13:00:00Z"),
        ]
    )
    meta, states, records = prepare.make(data)
    assert len(states) == 1 and meta["signature"].to_list() == [0, 0]
    text = states["state"][0]
    assert (
        "Malware" in text
        and "755" in text
        and "private" not in text
        and "LateralMovement" not in text
    )
    assert records[0]["detector:755"] == 1 and records[0]["rows"] == pytest.approx(np.log(2))
    assert meta["decision_time"].to_list() == build(data).meta.decision_time.tolist()
    with pytest.raises(ValueError):
        prepare.make(data.with_columns(pl.lit("TruePositive").alias("IncidentGrade")))
