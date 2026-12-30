import hashlib
import json
import zipfile

import pytest

from scripts.package_mentor_review import pack, published_tables


def test_only_receipted_tables_enter_shareable_archive(tmp_path):
    data = b"arm,ap\na,0.123\n"
    result = tmp_path / "results"
    result.mkdir()
    (result / "result.csv").write_bytes(data)
    (result / "README.md").write_text("Scope", encoding="utf-8")
    (result / "private-log.txt").write_text("Not a deliverable", encoding="utf-8")
    (result / "figures").mkdir()
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
    (result / "figures" / "group.svg").write_bytes(svg)
    manifest = {
        "tables": {"result.csv": {"sha256": hashlib.sha256(data).hexdigest()}},
        "figures": {"figures/group.svg": hashlib.sha256(svg).hexdigest()},
    }
    (result / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")
    files = published_tables(result)
    output = tmp_path / "review.zip"
    pack(output, files)
    with zipfile.ZipFile(output) as z:
        assert set(z.namelist()) == {
            "results/result.csv",
            "results/README.md",
            "results/provenance.json",
            "results/figures/group.svg",
        }
        assert z.read("results/result.csv") == data
    first = output.read_bytes()
    pack(output, files)
    assert output.read_bytes() == first
    (result / "result.csv").write_bytes(data + b"x")
    with pytest.raises(ValueError):
        published_tables(result)


@pytest.mark.parametrize(
    "key", ["../private.csv", "C:/private.csv", "a\\b.csv", "aux.log", "/etc/private.csv"]
)
def test_reject_nonpublic_manifest_paths(tmp_path, key):
    (tmp_path / "provenance.json").write_text(json.dumps({"tables": {key: {"sha256": ""}}}))
    with pytest.raises(ValueError):
        published_tables(tmp_path)
