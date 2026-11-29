import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/rebuild_research_paper.py"


def test_zip_contains_allowed_aggregate_members_only_and_is_deterministic(tmp_path):
    from scripts.rebuild_research_paper import pack

    source = tmp_path / "source"
    shutil.copytree(ROOT / "paper/final/source", source)
    (source / "evidence/private-events.csv").write_text("private event dump")
    (source / "unreleased-notes.tex").write_text("author notes")
    first, second = tmp_path / "first.zip", tmp_path / "second.zip"
    pack(source, first)
    pack(source, second)
    assert first.read_bytes() == second.read_bytes()
    with zipfile.ZipFile(first) as archive:
        names = archive.namelist()
        assert len(names) == len(set(names))
        assert {"main.tex", "verify_evidence.py", "canonical-contrasts.pdf"} <= set(names)
        assert "evidence/private-events.csv" not in names and "unreleased-notes.tex" not in names
        members = json.loads(archive.read("evidence-index.json"))["members"]
        assert sorted(n for n in names if n.startswith("evidence/")) == sorted(
            "evidence/" + item["name"] for item in members)
        for item in members:
            assert hashlib.sha256(archive.read("evidence/" + item["name"])).hexdigest() == item["sha256"]
    index = source / "evidence-index.json"
    payload = json.loads(index.read_bytes())
    payload["members"][0]["name"] = "private-events.csv"
    index.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="allowlist"):
        pack(source, tmp_path / "bad.zip")
    assert not (tmp_path / "bad.zip").exists()


def test_overwrite_refusal_is_actionable_and_preserves_contents(tmp_path):
    reserved = tmp_path / "owned"
    reserved.mkdir()
    keep = reserved / "Tracepoint-Research-Paper.pdf"
    keep.write_bytes(b"not yours")
    call = subprocess.run([sys.executable, str(SCRIPT), "--out", str(reserved)], capture_output=True, text=True)
    assert call.returncode != 0 and "already exists" in call.stderr
    assert keep.read_bytes() == b"not yours" and list(reserved.iterdir()) == [keep]


def test_missing_tex_is_reported_before_creating_output(tmp_path):
    out = tmp_path / "missing-tools"
    call = subprocess.run([sys.executable, str(SCRIPT), "--out", str(out)],
                          capture_output=True, text=True, env={**os.environ, "PATH": ""})
    assert call.returncode != 0 and "pdflatex" in call.stderr and "MiKTeX" in call.stderr
    assert not out.exists()


@pytest.mark.parametrize("late_log", [
    r"Overfull \hbox (0.012pt too wide)", r"Overfull \vbox (2pt too high)",
    "LaTeX Warning: Citation 'a' on page 1 undefined.", "Rerun to get cross-references right.",
])
def test_unacceptable_final_tex_log(late_log):
    from scripts.rebuild_research_paper import check_log

    with pytest.raises(ValueError, match="final LaTeX"):
        check_log(late_log)
    check_log(r"Underfull \hbox (badness 1000) in paragraph")


def test_rejects_short_and_unresolved_pdfs(tmp_path):
    fitz = pytest.importorskip("pymupdf")
    from scripts.rebuild_research_paper import inspect_pdf

    for pages, text, reason in ((14, "Final text.", "15"), (15, "See [?] for data.", "unresolved")):
        test_pdf = tmp_path / f"test-{pages}.pdf"
        with fitz.open() as doc:
            for _ in range(pages):
                doc.new_page().insert_text((50, 50), text)
            doc.save(test_pdf)
        with pytest.raises(ValueError, match=reason):
            inspect_pdf(test_pdf)


def test_qa_detects_words_entirely_outside_the_cropbox(tmp_path):
    fitz = pytest.importorskip("pymupdf")
    from scripts.rebuild_research_paper import inspect_pdf

    path = tmp_path / "clipped.pdf"
    with fitz.open() as doc:
        for _ in range(15):
            page = doc.new_page()
            page.insert_text((50, 50), "Visible sentence.")
            page.insert_text((305, 300), "Hidden.")
            page.set_cropbox(fitz.Rect(0, 0, 300, 500))
        doc.save(path)
    with pytest.raises(ValueError, match="outside page"):
        inspect_pdf(path)
