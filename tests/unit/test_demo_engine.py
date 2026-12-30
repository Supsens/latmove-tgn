from latmove_tgn.demo.engine import ALERT_THRESHOLD, LiveDemoEngine


def test_demo_detects_planted_lateral_path() -> None:
    engine = LiveDemoEngine()
    before = engine.snapshot()
    assert before["metrics"]["attack_events"] == 0
    assert before["metrics"]["fp"] == 0

    engine.launch_attack()
    hops = [engine.tick() for _ in range(3)]
    assert all(event is not None and event.is_attack and event.is_alert for event in hops)
    assert all(event.score >= ALERT_THRESHOLD for event in hops if event)

    snapshot = engine.snapshot()
    assert snapshot["detected"] is True
    assert snapshot["metrics"]["tp"] == 3
    assert snapshot["metrics"]["fn"] == 0
    assert snapshot["metrics"]["recall"] == 1.0
    assert snapshot["path"]["nodes"] == ["WS-07", "JUMP-01", "DC-01", "FILES-01"]


def test_demo_benign_ticks_stay_below_threshold() -> None:
    engine = LiveDemoEngine()
    events = [engine.tick() for _ in range(20)]
    assert events
    assert all(event is not None and not event.is_attack for event in events)
    assert all(event is not None and event.score < ALERT_THRESHOLD for event in events)
