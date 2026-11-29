import csv
from pathlib import Path

import pytest
from scripts import phase3_handoff as h
from scripts import phase3_sources as sources


def test_add_missing_never_overwrites_existing_or_adds_before_conflict(tmp_path):
    src=tmp_path/"built"; dst=tmp_path/"current"
    src.mkdir();dst.mkdir()
    (src/"a.csv").write_bytes(b"a");(src/"z.csv").write_bytes(b"truth")
    (dst/"z.csv").write_bytes(b"user notes")
    with pytest.raises(ValueError,match="differ"):
        h.publish_missing(src,dst)
    assert not (dst/"a.csv").exists()
    assert (dst/"z.csv").read_bytes()==b"user notes"


def test_allow_new_result_folder_and_verify_hash_drift(tmp_path):
    src=tmp_path/"built"; src.mkdir(); (src/"table.csv").write_bytes(b"a,b\n1,2\n")
    h.seal_results(src); dst=tmp_path/"published"; h.publish_missing(src,dst)
    h.verify_results(dst)
    (dst/"table.csv").write_bytes(b"changed")
    with pytest.raises(ValueError):
        h.verify_results(dst)


def test_register_excludes_non_auth_sources(tmp_path):
    sources.publish(tmp_path)
    with (tmp_path/"source_eligibility.csv").open(encoding="utf-8") as f:
        rows={r["source"]:r for r in csv.DictReader(f)}
    assert "not admitted" in rows["MuSAR / MSAS"]["permitted_role"]
    assert "not performed" in rows["Prospective field pilot"]["permitted_role"]


def test_main_launcher_recovers_one_missing_companion_but_refuses_changed_data(tmp_path):
    src=tmp_path/"pristine";dst=tmp_path/"out";src.mkdir()
    (src/"a.csv").write_bytes(b"a"); (src/"b.csv").write_bytes(b"b")
    h.seal_results(src);h.publish_missing(src,dst)
    (dst/"a.csv").unlink()
    def fake_build(out): h.publish_missing(src,out)
    h.ensure(dst,builder=fake_build,pin=h.digest(src/h.SEAL))
    assert (dst/"a.csv").read_bytes()==b"a"
    (dst/"b.csv").write_bytes(b"my edits")
    with pytest.raises(ValueError,match="changed"):
        h.ensure(dst,builder=fake_build,pin=h.digest(src/h.SEAL))
    assert (dst/"b.csv").read_bytes()==b"my edits"
