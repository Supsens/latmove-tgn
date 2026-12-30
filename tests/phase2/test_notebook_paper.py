"""Paper packaging must preserve declared report provenance without inventing a merge."""

import ast
import base64
import hashlib
import io
import json
from zipfile import ZipFile

import pytest

from scripts import prepare_notebook_paper as paper


def paper_inputs(root, with_merge):
    manuscript = root / "paper/phase2"
    manuscript.mkdir(parents=True)
    for name in ("main.tex", "references.bib", "canonical-results.tex", "notebook-results.tex"):
        (manuscript / name).write_text("staged source\n", encoding="utf-8")
    receipts = root / "docs/phase2/evidence/notebook-20261115/stream-30min"
    receipts.mkdir(parents=True)
    (receipts / "receipt.json").write_text(json.dumps({
        "status": "passed", "events": 18000, "full_30_minute_target": True,
    }), encoding="utf-8")
    for name in ("artifact-manifest.json", "transfer-receipt.json"):
        (receipts / name).write_text("{}", encoding="utf-8")
    for name in ("research-protocol.md", "runtime-amendment-2026-11-15.md"):
        (root / "docs/phase2" / name).write_text("frozen protocol\n", encoding="utf-8")
    report = root / "report"
    report.mkdir()
    names = ["summary.md", "operating-points.csv", "result-audit.json",
             "hybrid-minus-mean.json", "selection-audit.json", "flow-comparison.tex"]
    if with_merge:
        names.append("merge-receipt.json")
    for name in names:
        (report / name).write_text("verified report content\n", encoding="utf-8")
    manifest = {name: hashlib.sha256((report / name).read_bytes()).hexdigest() for name in names}
    (report / "report-manifest.json").write_text(json.dumps({"files": manifest}), encoding="utf-8")
    return report


def input_archive(task):
    notebook = json.loads((task / "paper_build.ipynb").read_text(encoding="utf-8"))
    cell = next(cell for cell in notebook["cells"] if cell["id"] == "inputs")
    tree = ast.parse("".join(cell["source"]))
    assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                      and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "payload")
    return ZipFile(io.BytesIO(base64.b64decode(ast.literal_eval(assignment.value.args[0]))))


@pytest.mark.parametrize("with_merge", [False, True])
def test_read_only_and_merged_reports_preserve_their_actual_provenance(tmp_path, monkeypatch, with_merge):
    report = paper_inputs(tmp_path, with_merge)
    monkeypatch.setattr(paper, "ROOT", tmp_path)
    task = tmp_path / "task"
    paper.prepare(task, "owner/paper", report)
    with input_archive(task) as archive:
        assert ("evidence/flow-report/merge-receipt.json" in archive.namelist()) is with_merge
        assert archive.read("flow-comparison.tex") == (report / "flow-comparison.tex").read_bytes()
        assert archive.read("evidence/flow-report/report-manifest.json") == (report / "report-manifest.json").read_bytes()
        manifest = json.loads(archive.read("input-manifest.json"))
        for name, checksum in manifest.items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == checksum


@pytest.mark.parametrize("name", ["flow-comparison.tex", "merge-receipt.json"])
def test_declared_report_tampering_is_rejected_before_task_publication(tmp_path, monkeypatch, name):
    report = paper_inputs(tmp_path, with_merge=True)
    monkeypatch.setattr(paper, "ROOT", tmp_path)
    (report / name).write_text("altered bytes", encoding="utf-8")
    task = tmp_path / "task"
    with pytest.raises(ValueError, match="byte verification failed"):
        paper.prepare(task, "owner/paper", report)
    assert not task.exists()


def test_undeclared_merge_receipt_is_not_added_to_a_read_only_report(tmp_path, monkeypatch):
    report = paper_inputs(tmp_path, with_merge=False)
    monkeypatch.setattr(paper, "ROOT", tmp_path)
    (report / "merge-receipt.json").write_text("stale merge provenance", encoding="utf-8")
    task = tmp_path / "task"
    paper.prepare(task, "owner/paper", report)
    with input_archive(task) as archive:
        assert "evidence/flow-report/merge-receipt.json" not in archive.namelist()
