from research.guide_org_v1 import launch


def test_offline_rerun_publishes_paper_and_does_not_download(tmp_path, monkeypatch):
    (tmp_path / "input.parquet").touch()
    calls = []
    monkeypatch.setattr(launch.run, "main", lambda: calls.append("fit"))
    monkeypatch.setattr(launch, "publish", lambda p: calls.append(p))
    monkeypatch.setattr(
        launch.sys, "argv", ["run", "--cache", str(tmp_path), "--out", str(tmp_path / "result")]
    )
    launch.main()
    assert calls == ["fit", (tmp_path / "result").resolve()]
