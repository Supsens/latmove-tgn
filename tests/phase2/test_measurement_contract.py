from cloud.phase2.measure_stream import quantiles


def test_measurement_empty_samples_are_unavailable_not_zero_latency():
    assert quantiles([]) == {"count": 0, "p50": None, "p95": None, "p99": None, "max": None}
    summary = quantiles([1., 2., 100.])
    assert summary["count"] == 3
    assert summary["p50"] == 2.
    assert summary["p95"] > 2.
    assert summary["max"] == 100.
